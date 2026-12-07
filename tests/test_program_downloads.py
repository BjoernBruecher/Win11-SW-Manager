"""Tests for downloading update installers without executing them."""

# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false

import io
import tempfile
from typing import Any, Dict, cast
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.program_downloads import (
    DownloadProgressTracker,
    UpdateDownloadError,
    download_installer,
)


class FakeResponse(io.BytesIO):
    """Provide an HTTP response stream with a final URL."""

    def __init__(
        self,
        content: bytes,
        url: str,
        headers: Any = None,
    ) -> None:
        """Create a response with an optional content-length header."""
        super().__init__(content)
        self.url: str = url
        self.headers: Dict[str, str] = cast(Dict[str, str], headers or {})

    def geturl(self) -> Any:
        """Return the response URL."""
        return self.url


class DownloadInstallerTests(unittest.TestCase):
    """Verify safe URLs, filenames, and completed installer files."""

    def setUp(self) -> None:
        """Prepare a safe sample package."""
        self.program = {
            "name": "Example App",
            "latest_version": "2.0",
            "update_available": True,
            "download_url": "https://example.com/installer.exe",
        }

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_downloads_to_a_named_file_without_running_it(self, urlopen: Mock) -> None:
        """Save the complete response under a program and version filename."""
        urlopen.return_value = FakeResponse(
            b"installer-content",
            "https://example.com/installer.exe"
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            path: Path = download_installer(
                self.program, Path(temporary_directory)
            )

            self.assertEqual(path.name, "Example App 2.0.exe")
            self.assertEqual(path.read_bytes(), b"installer-content")

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_reports_transferred_bytes_and_content_length(self, urlopen: Mock) -> None:
        """Report received bytes against the response content length."""
        urlopen.return_value = FakeResponse(
            b"installer",
            "https://example.com/installer.exe",
            {"Content-Length": "9"},
        )
        progress = []
        with tempfile.TemporaryDirectory() as temporary_directory:
            download_installer(
                self.program,
                Path(temporary_directory),
                progress_callback=lambda received, total: progress.append(
                    (received, total)
                ),
            )

        self.assertEqual(progress, [(0, 9), (9, 9)])

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_reports_unknown_content_length_for_streaming_servers(self, urlopen: Mock) -> None:
        """Report bytes and resolve the total when a stream ends."""
        urlopen.return_value = FakeResponse(
            b"installer",
            "https://example.com/installer.exe",
        )
        progress = []
        with tempfile.TemporaryDirectory() as temporary_directory:
            download_installer(
                self.program,
                Path(temporary_directory),
                progress_callback=lambda received, total: progress.append(
                    (received, total)
                ),
            )

        self.assertEqual(progress, [(0, None), (9, None), (9, 9)])

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_does_not_overwrite_an_existing_download(self, urlopen: Mock) -> None:
        """Choose a unique destination rather than overwrite a prior file."""
        urlopen.side_effect = [
            FakeResponse(b"first", "https://example.com/installer.exe"),
            FakeResponse(b"second", "https://example.com/installer.exe"),
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            first: Path = download_installer(self.program, directory)
            second: Path = download_installer(self.program, directory)

            self.assertEqual(first.read_bytes(), b"first")
            self.assertEqual(second.read_bytes(), b"second")
            self.assertEqual(second.name, "Example App 2.0 (2).exe")

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_rejects_an_unsafe_redirect(self, urlopen: Mock) -> None:
        """Reject redirects to non-HTTP destinations."""
        urlopen.return_value = FakeResponse(b"installer", "file:///setup.exe")
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaises(UpdateDownloadError):
                download_installer(
                    self.program, Path(temporary_directory)
                )
            self.assertEqual(list(Path(temporary_directory).iterdir()), [])

    @patch("src.program_downloads.urllib.request.urlopen")
    def test_rejects_an_http_redirect(self, urlopen: Mock) -> None:
        """Reject redirects that downgrade from HTTPS to HTTP."""
        urlopen.return_value = FakeResponse(
            b"installer", "http://example.com/installer.exe"
        )
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaises(UpdateDownloadError):
                download_installer(
                    self.program, Path(temporary_directory)
                )
            self.assertEqual(list(Path(temporary_directory).iterdir()), [])


class DownloadProgressTrackerTests(unittest.TestCase):
    """Verify progress aggregation across concurrent transfers."""

    @patch("src.program_downloads.time.monotonic", side_effect=[1.0, 1.2, 1.4])
    def test_aggregates_known_transfer_sizes(self, _monotonic: Mock) -> None:
        """Sum transferred and expected bytes across active downloads."""
        progress = []
        tracker = DownloadProgressTracker(
            lambda downloaded, total: progress.append((downloaded, total))
        )
        first: Dict[str, Any] = {"name": "First"}
        second: Dict[str, Any] = {"name": "Second"}

        tracker.update(first, 3, 10)
        tracker.update(second, 4, 20)
        tracker.refresh()

        self.assertEqual(progress, [(3, 10), (7, 30), (7, 30)])

    @patch("src.program_downloads.time.monotonic", return_value=1.0)
    def test_uses_unknown_total_when_any_transfer_lacks_content_length(
        self, _monotonic: Mock
    ) -> None:
        """Use indeterminate progress while active transfer size is unknown."""
        progress = []
        tracker = DownloadProgressTracker(
            lambda downloaded, total: progress.append((downloaded, total))
        )

        tracker.update({"name": "Streaming"}, 4, None)

        self.assertEqual(progress, [(4, None)])
