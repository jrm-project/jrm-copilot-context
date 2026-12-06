import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import publish_docs
from tools.publish_docs import (
    APPROVED_FILES,
    DOCUMENTS,
    REQUIRED_SECTIONS,
    SITE_URL,
    raw_markdown_url,
    secret_category,
)


def write_source_fixture(root):
    for relative in APPROVED_FILES:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if relative in REQUIRED_SECTIONS:
            headings = REQUIRED_SECTIONS[relative]
            body = "".join(
                "## {}\n\nA required fixture section with enough content.\n\n".format(
                    heading
                )
                for heading in headings
            )
            target.write_text(body, encoding="utf-8")
        else:
            target.write_text("Approved fixture.\n", encoding="utf-8")


def published_fixture(commit):
    responses = {}
    documents = []
    routes = {}
    for relative, (title, route) in DOCUMENTS.items():
        markdown = (
            "# {}\n\n".format(title)
            + "".join(
                "## {}\n\nFixture text for this required section.\n\n".format(
                    section
                )
                for section in REQUIRED_SECTIONS[relative]
            )
        ).encode("utf-8")
        markdown_url = raw_markdown_url(commit, relative)
        html_url = SITE_URL + route
        documents.append(
            {
                "title": title,
                "path": relative,
                "html_url": html_url,
                "markdown_url": markdown_url,
                "sha256": hashlib.sha256(markdown).hexdigest(),
            }
        )
        routes[html_url] = (title, route, relative)
        responses[markdown_url] = (
            200,
            {"Content-Type": "text/plain; charset=utf-8"},
            markdown,
            markdown_url,
        )

    nav = "".join(
        '<a href="{}">{} page</a>'.format(url, title)
        for url, (title, _, _) in routes.items()
    )
    for url, (title, _, relative) in routes.items():
        headings = "".join(
            "<h2>{}</h2><p>{}</p>".format(section, "useful text " * 30)
            for section in REQUIRED_SECTIONS[relative]
        )
        html = (
            "<!doctype html><html><head><title>{}</title></head>"
            "<body><main><h1>{}</h1>{}{}</main></body></html>"
        ).format(title, title, headings, nav).encode("utf-8")
        responses[url] = (
            200,
            {"Content-Type": "text/html; charset=utf-8"},
            html,
            url,
        )

    manifest = {
        "schema_version": 1,
        "published_at": "2026-12-07T00:00:00Z",
        "public_repository": "jrm-project/jrm-copilot-context",
        "public_commit": commit,
        "public_commit_url": "https://github.com/jrm-project/"
        "jrm-copilot-context/commit/{}".format(commit),
        "source_revision": None,
        "hash_algorithm": "sha256",
        "documents": documents,
    }
    manifest_url = SITE_URL + "manifest.json"
    responses[manifest_url] = (
        200,
        {"Content-Type": "application/json; charset=utf-8"},
        json.dumps(manifest).encode("utf-8"),
        manifest_url,
    )
    robots_url = SITE_URL + "robots.txt"
    responses[robots_url] = (404, {}, b"", robots_url)
    return responses


class PublicationChecksTests(unittest.TestCase):
    def test_publication_allowlist_contains_bootstrap_and_four_documents(self):
        self.assertEqual(5, len(DOCUMENTS))
        self.assertIn("docs/index.md", DOCUMENTS)
        self.assertEqual(
            {
                "docs/index.md",
                "docs/COPILOT_CONTEXT.md",
                "docs/JRM_AS_BUILT.md",
                "docs/JRM_FUNCTIONAL_DESIGN.md",
                "docs/JRM_ADMIN_GUIDE.md",
                "docs/styles.css",
            },
            APPROVED_FILES,
        )

    def test_secret_patterns_detect_credentials_without_returning_values(self):
        samples = (
            "-----BEGIN " + "OPENSSH PRIVATE KEY" + "-----",
            "ghp_" + ("a" * 36),
            "password = " + ("x" * 12),
            "https://" + "user" + ":" + "dummy-password" + "@example.invalid",
        )
        for sample in samples:
            with self.subTest(sample=sample[:10]):
                self.assertIsNotNone(secret_category(sample.encode("utf-8")))
                self.assertNotIn(sample, secret_category(sample.encode("utf-8")))

    def test_raw_markdown_url_is_pinned_to_public_commit(self):
        commit = "a" * 40
        url = raw_markdown_url(commit, "docs/COPILOT_CONTEXT.md")
        self.assertEqual(
            "https://raw.githubusercontent.com/jrm-project/"
            "jrm-copilot-context/{}/docs/COPILOT_CONTEXT.md".format(commit),
            url,
        )

    def test_non_secret_operational_text_is_allowed(self):
        self.assertIsNone(
            secret_category(
                b"Production changes require explicit authorization. "
                b"Verify live state before acting. "
                b".fa-user-secret:before{content:icon}"
            )
        )

    def test_unapproved_document_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docs = root / "docs"
            docs.mkdir()
            write_source_fixture(root)
            with patch.object(publish_docs, "ROOT", root), patch.object(
                publish_docs, "DOCS", docs
            ):
                self.assertEqual(APPROVED_FILES, publish_docs.source_paths())
                (docs / "unreviewed.md").write_text("Not approved.\n", encoding="utf-8")
                with self.assertRaisesRegex(
                    ValueError, "unapproved_files:docs/unreviewed.md"
                ):
                    publish_docs.source_paths()

    def test_empty_primary_document_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docs = root / "docs"
            write_source_fixture(root)
            (docs / "index.md").write_text("", encoding="utf-8")
            with patch.object(publish_docs, "ROOT", root), patch.object(
                publish_docs, "DOCS", docs
            ):
                with self.assertRaisesRegex(
                    ValueError, "empty_approved_file:docs/index.md"
                ):
                    publish_docs.source_paths()

    def test_required_source_sections_are_enforced(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            docs = root / "docs"
            write_source_fixture(root)
            (docs / "JRM_AS_BUILT.md").write_text(
                "## Reconciled status\n\nSummary only.\n", encoding="utf-8"
            )
            with patch.object(publish_docs, "ROOT", root), patch.object(
                publish_docs, "DOCS", docs
            ):
                with self.assertRaisesRegex(
                    ValueError,
                    "required_source_section_missing:docs/JRM_AS_BUILT.md",
                ):
                    publish_docs.source_paths()

    def test_rendered_required_sections_are_enforced(self):
        with tempfile.TemporaryDirectory() as temporary:
            site = Path(temporary) / "site"
            for relative, (title, route) in DOCUMENTS.items():
                page = publish_docs._html_path(site, route)
                page.parent.mkdir(parents=True, exist_ok=True)
                headings = [
                    section
                    for section in REQUIRED_SECTIONS[relative]
                    if section != "research/ai stack"
                ]
                content = "".join(
                    "<h2>{}</h2><p>{}</p>".format(section, "useful text " * 20)
                    for section in headings
                )
                page.write_text(
                    "<html><body><h1>{}</h1>{}</body></html>".format(title, content),
                    encoding="utf-8",
                )
            with self.assertRaisesRegex(
                ValueError,
                "required_rendered_section_missing:docs/JRM_AS_BUILT.md",
            ):
                publish_docs.check_site(site)

    def test_remote_verification_checks_commit_routes_and_raw_hashes(self):
        commit = "b" * 40
        responses = published_fixture(commit)
        with patch.object(
            publish_docs, "fetch_url", side_effect=lambda url: responses[url]
        ):
            results = publish_docs.verify_published(commit)
        self.assertIn("HTTP 200 and required sections: JRM As-Built", results)
        self.assertIn(
            "Published commit verified: {} (manifest and pinned Markdown)".format(
                commit
            ),
            results,
        )

    def test_remote_verification_rejects_published_hash_mismatch(self):
        commit = "c" * 40
        responses = published_fixture(commit)
        raw_url = raw_markdown_url(commit, "docs/index.md")
        status, headers, _, final_url = responses[raw_url]
        responses[raw_url] = (
            status,
            headers,
            b"altered public content",
            final_url,
        )
        with patch.object(
            publish_docs, "fetch_url", side_effect=lambda url: responses[url]
        ):
            with self.assertRaisesRegex(
                ValueError,
                "published_markdown_hash_mismatch:docs/index.md",
            ):
                publish_docs.verify_published(commit)

    def test_remote_verification_rejects_manifest_secret(self):
        commit = "f" * 40
        responses = published_fixture(commit)
        manifest_url = SITE_URL + "manifest.json"
        status, headers, content, final_url = responses[manifest_url]
        manifest = json.loads(content.decode("utf-8"))
        manifest["unexpected_note"] = "ghp_" + ("a" * 36)
        responses[manifest_url] = (
            status,
            headers,
            json.dumps(manifest).encode("utf-8"),
            final_url,
        )
        with patch.object(
            publish_docs, "fetch_url", side_effect=lambda url: responses[url]
        ):
            with self.assertRaisesRegex(
                ValueError, "potential_secret_in_published_manifest"
            ):
                publish_docs.verify_published(commit)

    def test_remote_verification_rejects_missing_primary_page(self):
        commit = "d" * 40
        responses = published_fixture(commit)
        url = SITE_URL + "JRM_AS_BUILT/"
        responses[url] = (404, {"Content-Type": "text/html"}, b"", url)
        with patch.object(
            publish_docs,
            "fetch_url",
            side_effect=lambda requested: responses[requested],
        ):
            with self.assertRaisesRegex(ValueError, "http_status:404"):
                publish_docs.verify_published(commit)

    def test_remote_verification_rejects_crawler_disallow(self):
        commit = "e" * 40
        responses = published_fixture(commit)
        url = SITE_URL + "robots.txt"
        responses[url] = (
            200,
            {"Content-Type": "text/plain"},
            b"User-agent: *\nDisallow: /\n",
            url,
        )
        with patch.object(
            publish_docs,
            "fetch_url",
            side_effect=lambda requested: responses[requested],
        ):
            with self.assertRaisesRegex(ValueError, "robots_disallows_site"):
                publish_docs.verify_published(commit)


if __name__ == "__main__":
    unittest.main()
