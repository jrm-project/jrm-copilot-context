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
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen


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
REQUIRED_SECTIONS = {
    "docs/index.md": (
        "jrm copilot bootstrap",
        "authority and use",
        "technical documentation",
        "when private repository access is unavailable",
    ),
    "docs/COPILOT_CONTEXT.md": (
        "purpose",
        "start-of-session checks",
        "evidence-first rule",
        "design and documentation lifecycle",
        "definition of done",
    ),
    "docs/JRM_AS_BUILT.md": (
        "reconciled status",
        "public documentation site",
        "purpose and operating principle",
        "application source inventory",
        "research/ai stack",
        "secrets and credential boundaries",
    ),
    "docs/JRM_FUNCTIONAL_DESIGN.md": (
        "reconciled design context",
        "role of this document",
        "jrm operations console (jrm-ops)",
        "temporary production-only workflow",
    ),
    "docs/JRM_ADMIN_GUIDE.md": (
        "reconciliation and operational safety",
        "access and navigation",
        "operational safeguards",
        "documentation maintenance rule",
        "operations and public-context status",
    ),
}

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
        self.headings = []
        self.text = []
        self.robots = []
        self.scripts = []
        self._heading_tag = None
        self._heading_text = []

    def handle_starttag(self, tag, attributes):
        values = dict(attributes)
        if tag == "a" and "href" in values:
            self.links.append(values["href"])
        if "id" in values:
            self.anchors.add(values["id"])
        if tag == "a" and "name" in values:
            self.anchors.add(values["name"])
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading_tag = tag
            self._heading_text = []
        if tag == "meta" and values.get("name", "").lower() in {
            "robots",
            "bingbot",
            "googlebot",
            "msnbot",
        }:
            self.robots.append(values.get("content", ""))
        if tag == "script" and "src" in values:
            self.scripts.append(values["src"])

    def handle_endtag(self, tag):
        if tag == self._heading_tag:
            self.headings.append(normalize_heading("".join(self._heading_text)))
            self._heading_tag = None
            self._heading_text = []

    def handle_data(self, data):
        if data.strip():
            self.text.append(data.strip())
        if self._heading_tag:
            self._heading_text.append(data)


def normalize_heading(text):
    text = text.replace("\u00b6", "")
    text = re.sub(r"[`*_~]", "", text)
    text = re.sub(r"^\d+(?:\.\d+)*\.?\s+", "", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def markdown_headings(data):
    headings = set()
    fence = None
    for line in data.decode("utf-8").splitlines():
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            current_fence = marker.group(1)
            if fence is None:
                fence = current_fence[0]
            elif current_fence[0] == fence:
                fence = None
            continue
        if fence is not None:
            continue
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            headings.add(normalize_heading(heading.group(1)))
    return headings


def missing_sections(required, actual):
    actual = {normalize_heading(heading) for heading in actual}
    return sorted(
        section
        for section in required
        if not any(
            heading == section or heading.startswith(section + ":")
            for heading in actual
        )
    )


def fetch_url(url):
    request = Request(url, headers={"User-Agent": "JRM-Copilot-Docs-Validator/1.0"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.status, response.headers, response.read(), response.geturl()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read(), exc.geturl()
    except URLError as exc:
        raise ValueError("http_request_failed:" + url + ":" + str(exc.reason)) from exc


def _checked_fetch(url, expected_type):
    status, headers, content, final_url = fetch_url(url)
    if status != 200:
        raise ValueError("http_status:" + str(status) + ":" + url)
    final = urlsplit(final_url)
    requested = urlsplit(url)
    if (
        final.scheme.lower() != requested.scheme.lower()
        or final.netloc.lower() != requested.netloc.lower()
    ):
        raise ValueError("unexpected_redirect:" + url + ":" + final_url)
    content_type = headers.get("Content-Type", "").lower()
    if expected_type and not content_type.startswith(expected_type):
        raise ValueError("unexpected_content_type:" + url + ":" + content_type)
    return headers, content, final_url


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
        if not data.strip():
            raise ValueError("empty_approved_file:" + relative)
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("invalid_utf8:" + relative) from exc
        category = secret_category(data)
        if category:
            raise ValueError("potential_secret:" + relative + ":" + category)
        if relative in REQUIRED_SECTIONS:
            missing = missing_sections(
                REQUIRED_SECTIONS[relative], markdown_headings(data)
            )
            if missing:
                raise ValueError(
                    "required_source_section_missing:"
                    + relative
                    + ":"
                    + ",".join(missing)
                )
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
        for source in parser.scripts:
            parsed = urlsplit(source)
            if parsed.scheme or parsed.netloc or source.startswith("//"):
                raise ValueError("external_javascript:" + relative)

    for relative, (_, route) in DOCUMENTS.items():
        page = _html_path(site_dir, route)
        parser = parsed_pages[page]
        if len(" ".join(parser.text)) < 200:
            raise ValueError("rendered_document_empty:" + relative)
        missing = missing_sections(REQUIRED_SECTIONS[relative], parser.headings)
        if missing:
            raise ValueError(
                "required_rendered_section_missing:"
                + relative
                + ":"
                + ",".join(missing)
            )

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


def verify_published(expected_commit):
    if not OBJECT_ID.fullmatch(expected_commit):
        raise ValueError("invalid_expected_public_commit")

    results = []
    pages = {}
    for relative, (title, route) in DOCUMENTS.items():
        url = SITE_URL + route
        headers, content, final_url = _checked_fetch(url, "text/html")
        if "noindex" in headers.get("X-Robots-Tag", "").lower():
            raise ValueError("http_header_noindex:" + url)
        category = secret_category(content)
        if category:
            raise ValueError("potential_secret_in_published_html:" + relative + ":" + category)
        parser = LinkCollector()
        parser.feed(content.decode("utf-8", errors="replace"))
        if any("noindex" in rule.lower() for rule in parser.robots):
            raise ValueError("html_meta_noindex:" + url)
        if len(" ".join(parser.text)) < 200:
            raise ValueError("published_document_empty:" + url)
        missing = missing_sections(REQUIRED_SECTIONS[relative], parser.headings)
        if missing:
            raise ValueError(
                "published_section_missing:"
                + relative
                + ":"
                + ",".join(missing)
            )
        for source in parser.scripts:
            parsed = urlsplit(source)
            if parsed.scheme or parsed.netloc or source.startswith("//"):
                raise ValueError("published_external_javascript:" + url)
        pages[final_url] = parser
        pages[url] = parser
        results.append("HTTP 200 and required sections: " + title)

    manifest_url = SITE_URL + "manifest.json"
    _, manifest_content, _ = _checked_fetch(manifest_url, "application/json")
    category = secret_category(manifest_content)
    if category:
        raise ValueError("potential_secret_in_published_manifest:" + category)
    try:
        manifest = json.loads(manifest_content.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid_published_manifest:" + manifest_url) from exc
    if not isinstance(manifest, dict):
        raise ValueError("published_manifest_not_object")
    if manifest.get("schema_version") != 1:
        raise ValueError("unsupported_manifest_schema")
    if manifest.get("public_commit") != expected_commit:
        raise ValueError(
            "published_commit_mismatch:" + str(manifest.get("public_commit"))
        )
    expected_commit_url = (
        "https://github.com/{}/commit/{}".format(PUBLIC_REPOSITORY, expected_commit)
    )
    if manifest.get("public_commit_url") != expected_commit_url:
        raise ValueError("manifest_commit_url_mismatch")
    try:
        published_at = datetime.fromisoformat(
            manifest["published_at"].replace("Z", "+00:00")
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid_manifest_publication_timestamp") from exc
    if published_at.tzinfo is None:
        raise ValueError("manifest_publication_timestamp_missing_timezone")

    manifest_documents = manifest.get("documents")
    if not isinstance(manifest_documents, list):
        raise ValueError("manifest_documents_not_list")
    by_path = {}
    for document in manifest_documents:
        if not isinstance(document, dict):
            raise ValueError("invalid_or_duplicate_manifest_document")
        path = document.get("path")
        if not isinstance(path, str) or path in by_path:
            raise ValueError("invalid_or_duplicate_manifest_document")
        by_path[path] = document
    if set(by_path) != set(DOCUMENTS):
        raise ValueError("manifest_document_set_mismatch")

    for relative, (title, route) in DOCUMENTS.items():
        document = by_path[relative]
        if document.get("title") != title:
            raise ValueError("manifest_title_mismatch:" + relative)
        if document.get("html_url") != SITE_URL + route:
            raise ValueError("manifest_html_url_mismatch:" + relative)
        expected_raw_url = raw_markdown_url(expected_commit, relative)
        if document.get("markdown_url") != expected_raw_url:
            raise ValueError("manifest_raw_url_not_commit_pinned:" + relative)
        expected_hash = document.get("sha256", "")
        if not isinstance(expected_hash, str) or not re.fullmatch(
            r"[0-9a-f]{64}", expected_hash
        ):
            raise ValueError("invalid_manifest_sha256:" + relative)
        _, markdown, _ = _checked_fetch(expected_raw_url, "text/plain")
        if hashlib.sha256(markdown).hexdigest() != expected_hash:
            raise ValueError("published_markdown_hash_mismatch:" + relative)
        if secret_category(markdown):
            raise ValueError("potential_secret_in_published_markdown:" + relative)
        missing = missing_sections(
            REQUIRED_SECTIONS[relative], markdown_headings(markdown)
        )
        if missing:
            raise ValueError(
                "published_markdown_section_missing:"
                + relative
                + ":"
                + ",".join(missing)
            )
        results.append("Raw Markdown hash and commit verified: " + relative)

    base = urlsplit(SITE_URL)
    base_path = base.path.rstrip("/")
    checked_links = set()
    requested_pages = {SITE_URL + route for _, route in DOCUMENTS.values()}
    for page_url, parser in list(pages.items()):
        if page_url not in requested_pages:
            continue
        for link in parser.links:
            target_url = urljoin(page_url, link)
            target = urlsplit(target_url)
            if target.scheme not in {"http", "https"} or not target.netloc:
                continue
            same_origin = (
                target.scheme.lower() == base.scheme.lower()
                and target.netloc.lower() == base.netloc.lower()
            )
            if not same_origin:
                continue
            if not (
                target.path.rstrip("/") == base_path
                or target.path.startswith(base_path + "/")
            ):
                raise ValueError("internal_link_escapes_site:" + page_url + ":" + link)
            clean_url = urlunsplit(
                (target.scheme, target.netloc, target.path, target.query, "")
            )
            if clean_url not in checked_links:
                headers, content, final_url = _checked_fetch(clean_url, None)
                checked_links.add(clean_url)
                if clean_url not in pages:
                    content_type = headers.get("Content-Type", "").lower()
                    if content_type.startswith("text/html"):
                        parser = LinkCollector()
                        parser.feed(content.decode("utf-8", errors="replace"))
                        pages[final_url] = parser
                        pages[clean_url] = parser
            if target.fragment:
                target_parser = pages.get(clean_url)
                fragment = unquote(target.fragment)
                if not target_parser or fragment not in target_parser.anchors:
                    raise ValueError("published_internal_anchor_missing:" + link)

    robots_url = SITE_URL + "robots.txt"
    status, _, robots_content, _ = fetch_url(robots_url)
    if status == 200:
        relevant_agents = {
            "*",
            "bingbot",
            "msnbot",
            "gptbot",
            "chatgpt-user",
            "claudebot",
        }
        groups = []
        active_agents = set()
        active_rules = []

        def finish_group():
            if active_agents:
                groups.append((set(active_agents), list(active_rules)))

        for line in robots_content.decode("utf-8", errors="replace").splitlines():
            directive, separator, value = line.partition(":")
            if not line.strip():
                finish_group()
                active_agents.clear()
                active_rules.clear()
                continue
            if not separator:
                continue
            directive = directive.strip().lower()
            value = value.strip().lower()
            if directive == "user-agent":
                if active_rules:
                    finish_group()
                    active_agents.clear()
                    active_rules.clear()
                active_agents.add(value)
            elif directive in {"allow", "disallow"}:
                active_rules.append((directive, value))
        finish_group()
        disallowed = any(
            agents & relevant_agents
            and ("disallow", "/") in rules
            and ("allow", "/") not in rules
            for agents, rules in groups
        )
        if disallowed:
            raise ValueError("robots_disallows_site:" + robots_url)
        results.append("robots.txt does not disallow the site")
    elif status == 404:
        results.append("robots.txt absent; no explicit crawler restriction")
    else:
        raise ValueError("robots_http_status:" + str(status) + ":" + robots_url)

    results.append(
        "Published commit verified: " + expected_commit + " (manifest and pinned Markdown)"
    )
    results.append("HTTP 200 internal links checked: " + str(len(checked_links)))
    return results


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
            "No single private source revision is asserted for the full "
            "curated set. Section-level provenance may appear in document "
            "text, but the public build cannot independently verify private "
            "Git objects."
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
    verify_parser = subparsers.add_parser("verify-published")
    verify_parser.add_argument("--expected-commit", required=True)
    args = parser.parse_args(argv)
    try:
        source_paths()
        if args.command == "check":
            if args.site_dir:
                check_site(args.site_dir.resolve())
            print("Publication source and security checks passed.")
        elif args.command == "manifest":
            output = write_manifest(args.site_dir.resolve(), args.public_commit)
            print("Generated " + str(output))
        else:
            for result in verify_published(args.expected_commit):
                print("OK " + result)
    except (OSError, UnicodeError, ValueError) as exc:
        print("Publication validation failed: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
