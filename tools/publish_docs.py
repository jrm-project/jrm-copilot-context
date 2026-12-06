#!/usr/bin/env python3
"""Validate and describe the explicitly approved public documentation."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SITE_URL = "https://jrm-project.github.io/jrm-copilot-context/"
PUBLIC_REPOSITORY = "jrm-project/jrm-copilot-context"

DOCUMENTS = {
    "docs/index.md": ("Copilot bootstrap", ""),
    "docs/COPILOT_CONTEXT.md": ("Copilot operating context", "COPILOT_CONTEXT/"),
    "docs/JRM_AS_BUILT.md": ("JRM As-Built", "JRM_AS_BUILT/"),
    "docs/JRM_FUNCTIONAL_DESIGN.md": ("Functional Design", "JRM_FUNCTIONAL_DESIGN/"),
    "docs/JRM_ADMIN_GUIDE.md": ("Administrator Guide", "JRM_ADMIN_GUIDE/"),
}
ASSETS = {"docs/styles.css"}
APPROVED_FILES = set(DOCUMENTS) | ASSETS
TEXT_SUFFIXES = {".css", ".html", ".js", ".json", ".txt"}
OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")

SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN (?:[A-Z ]*PRIVATE KEY|CERTIFICATE)-----")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_token", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("gitlab_token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    (
        "credential_assignment",
        re.compile(
            r"(?i)(?:^|[\s\"'`])(?:password|passwd|secret(?:_key)?|api[_-]?key|"
            r"access[_-]?token|client_secret|private_key)\s*[:=]\s*"
            r"[\"']?[^\s\"'<>]{8,}"
        ),
    ),
    (
        "credential_url",
        re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s/:@]+:[^\s/@]+@"),
    ),
)


class LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.anchors = set()

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == "a" and "href" in values:
            self.links.append(values["href"])
        if "id" in values:
            self.anchors.add(values["id"])
        if tag == "a" and "name" in values:
            self.anchors.add(values["name"])


def _git(*arguments):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *arguments],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if result.returncode:
        raise ValueError("git_" + arguments[0].replace("-", "_") + "_failed")
    return result.stdout


def secret_category(data):
    text = data.decode("utf-8", errors="replace")
    for category, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return category
    return None


def source_paths():
    actual = set()
    for path in DOCS.rglob("*"):
        relative = path.relative_to(ROOT).as_posix()
        if path.is_symlink():
            raise ValueError("symlink_not_allowed:" + relative)
        if path.is_file():
            actual.add(relative)
    unexpected = actual - APPROVED_FILES
    missing = APPROVED_FILES - actual
    if unexpected:
        raise ValueError("unapproved_files:" + ",".join(sorted(unexpected)))
    if missing:
        raise ValueError("missing_approved_files:" + ",".join(sorted(missing)))
    for relative in sorted(APPROVED_FILES):
        path = ROOT / Path(relative)
        data = path.read_bytes()
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("invalid_utf8:" + relative) from exc
        category = secret_category(data)
        if category:
            raise ValueError("potential_secret:" + relative + ":" + category)
    return actual


def checked_commit(requested=None):
    commit = requested or _git("rev-parse", "HEAD").decode("ascii").strip()
    if not OBJECT_ID.fullmatch(commit):
        raise ValueError("invalid_public_commit")
    head = _git("rev-parse", "HEAD").decode("ascii").strip()
    if commit != head:
        raise ValueError("public_commit_mismatch")
    if _git("diff", "--quiet", commit, "--", "docs").strip():
        raise ValueError("uncommitted_document_changes")
    return commit


def git_blob(commit, relative):
    return _git("show", "{}:{}".format(commit, relative))


def raw_markdown_url(commit, relative):
    return "https://raw.githubusercontent.com/{}/{}/{}".format(
        PUBLIC_REPOSITORY, commit, relative
    )


def _html_path(site_dir, route):
    return site_dir / Path(route) / "index.html" if route else site_dir / "index.html"


def check_site(site_dir):
    if not site_dir.is_dir():
        raise ValueError("site_directory_missing")
    for relative, (_, route) in DOCUMENTS.items():
        if not _html_path(site_dir, route).is_file():
            raise ValueError("rendered_document_missing:" + relative)

    html_files = sorted(site_dir.rglob("*.html"))
    parsed_pages = {}
    for page in html_files:
        data = page.read_bytes()
        category = secret_category(data)
        relative = page.relative_to(site_dir).as_posix()
        if category:
            raise ValueError("potential_secret_in_site:" + relative + ":" + category)
        parser = LinkCollector()
        parser.feed(data.decode("utf-8"))
        parsed_pages[page] = parser
        for match in re.finditer(
            r"<script\b[^>]*\bsrc\s*=\s*['\"]([^'\"]+)['\"]",
            data.decode("utf-8"),
            re.IGNORECASE,
        ):
            source = match.group(1)
            parsed = urlsplit(source)
            if parsed.scheme or parsed.netloc or source.startswith("//"):
                raise ValueError("external_javascript:" + relative)

    for page, parser in parsed_pages.items():
        for link in parser.links:
            parsed = urlsplit(link)
            if parsed.scheme or parsed.netloc or link.startswith("//"):
                continue
            target_text = unquote(parsed.path)
            site_prefix = urlsplit(SITE_URL).path.rstrip("/")
            if site_prefix and target_text.startswith(site_prefix + "/"):
                target_text = target_text[len(site_prefix) :]
            if target_text.startswith("/"):
                target = site_dir / target_text.lstrip("/")
            elif target_text:
                target = page.parent / target_text
            else:
                target = page
            target = target.resolve()
            try:
                target.relative_to(site_dir.resolve())
            except ValueError as exc:
                raise ValueError("link_escapes_site:" + page.name) from exc
            if target.is_dir():
                target = target / "index.html"
            if not target.is_file():
                raise ValueError("broken_internal_link:" + page.name + ":" + link)
            if parsed.fragment:
                fragment = unquote(parsed.fragment)
                target_parser = parsed_pages.get(target)
                if target_parser and fragment not in target_parser.anchors:
                    raise ValueError("broken_internal_anchor:" + page.name + ":" + link)

    for path in site_dir.rglob("*"):
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            category = secret_category(path.read_bytes())
            if category:
                raise ValueError(
                    "potential_secret_in_site:"
                    + path.relative_to(site_dir).as_posix()
                    + ":"
                    + category
                )


def write_manifest(site_dir, requested_commit=None):
    commit = checked_commit(requested_commit)
    source_paths()
    check_site(site_dir)
    documents = []
    for relative, (title, route) in DOCUMENTS.items():
        content = git_blob(commit, relative)
        documents.append(
            {
                "title": title,
                "path": relative,
                "html_url": SITE_URL + route,
                "markdown_url": raw_markdown_url(commit, relative),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    value = {
        "schema_version": 1,
        "published_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "public_repository": PUBLIC_REPOSITORY,
        "public_commit": commit,
        "public_commit_url": "https://github.com/{}/commit/{}".format(
            PUBLIC_REPOSITORY, commit
        ),
        "source_revision": None,
        "source_revision_note": (
            "No private source revision is asserted; the public Markdown "
            "does not establish an exact private source commit."
        ),
        "hash_algorithm": "sha256",
        "documents": documents,
    }
    output = site_dir / "manifest.json"
    temporary = output.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary.replace(output)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check")
    check_parser.add_argument("--site-dir", type=Path)
    manifest_parser = subparsers.add_parser("manifest")
    manifest_parser.add_argument("--site-dir", type=Path, default=ROOT / "site")
    manifest_parser.add_argument("--public-commit")
    args = parser.parse_args(argv)
    try:
        source_paths()
        if args.command == "check":
            if args.site_dir:
                check_site(args.site_dir.resolve())
            print("Publication source and security checks passed.")
        else:
            output = write_manifest(args.site_dir.resolve(), args.public_commit)
            print("Generated " + str(output))
    except (OSError, UnicodeError, ValueError) as exc:
        print("Publication validation failed: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
