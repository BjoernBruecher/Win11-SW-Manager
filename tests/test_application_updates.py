"""Tests for checking newer GitHub releases."""

# pyright: reportUnknownMemberType=false

import json
import unittest
from unittest.mock import Mock, patch

from src.application_updates import (
    ReleaseCheckError,
    get_latest_release_version,
    is_newer_version,
)


class ApplicationUpdateTests(unittest.TestCase):
    """Verify release fetching and numeric version comparisons."""

    def test_detects_newer_equal_and_older_versions(self) -> None:
        """Treat numeric components as versions, not lexical strings."""
        self.assertTrue(is_newer_version("v0.9.14.1", "0.9.13.17"))
        self.assertTrue(is_newer_version("1.2.4", "1.2.3.99"))
        self.assertFalse(is_newer_version("0.9.13.17", "0.9.13.17"))
        self.assertFalse(is_newer_version("0.9.13.16", "0.9.13.17"))

    @patch("src.application_updates.urlopen")
    def test_reads_the_latest_release_tag(self, urlopen: Mock) -> None:
        """Read a valid tag from GitHub's latest-release response."""
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = json.dumps({
            "tag_name": "v0.9.14.1",
            "html_url": (
                "https://github.com/BjoernBruecher/"
                "Win11-SW-Manager/releases/tag/v0.9.14.1"
            ),
        }).encode("utf-8")

        self.assertEqual(get_latest_release_version(), "0.9.14.1")
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 10)

    @patch("src.application_updates.urlopen")
    def test_rejects_an_invalid_release_response(self, urlopen: Mock) -> None:
        """Reject tags the app cannot compare safely."""
        response = urlopen.return_value.__enter__.return_value
        response.read.return_value = b'{"tag_name":"latest"}'

        with self.assertRaisesRegex(ReleaseCheckError, "unsupported version"):
            get_latest_release_version()
