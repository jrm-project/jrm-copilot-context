import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import publish_docs
from tools.publish_docs import (
    APPROVED_FILES,
    DOCUMENTS,
    raw_markdown_url,
    secret_category,
)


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
            "-----BEGIN OPENSSH PRIVATE KEY-----",
            "ghp_" + ("a" * 36),
            "password = " + ("x" * 12),
            "https://user:dummy-password@example.invalid",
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
            for relative in APPROVED_FILES:
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("Approved fixture.\n", encoding="utf-8")
            with patch.object(publish_docs, "ROOT", root), patch.object(
                publish_docs, "DOCS", docs
            ):
                self.assertEqual(APPROVED_FILES, publish_docs.source_paths())
                (docs / "unreviewed.md").write_text("Not approved.\n", encoding="utf-8")
                with self.assertRaisesRegex(
                    ValueError, "unapproved_files:docs/unreviewed.md"
                ):
                    publish_docs.source_paths()


if __name__ == "__main__":
    unittest.main()
