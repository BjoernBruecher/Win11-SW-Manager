"""Tests for Windows Package Manager version lookup."""

import unittest
from pathlib import Path
from typing import Iterable, List, Optional, Sequence
from unittest.mock import Mock, patch

from src.program_versions import (
    ProgramVersionLookupError,
    get_download_url,
    get_latest_version_details,
    get_latest_versions,
    get_program_version_status,
    is_safe_download_url,
    parse_winget_list,
)
from src.table_status_cells import format_status_text, status_cell_color


class VersionStatusTests(unittest.TestCase):
    """Verify table status only claims latest when versions match."""

    def test_rejects_http_download_url(self) -> None:
        """Require HTTPS for installer and support URLs."""
        self.assertFalse(is_safe_download_url("http://example.test/setup.exe"))

    def test_accepts_https_download_url(self) -> None:
        """Accept HTTPS URLs without embedded credentials."""
        self.assertTrue(is_safe_download_url("https://example.test/setup.exe"))

    def test_update_status_shows_latest_version_number(self):
        """Show the available version instead of a generic update label."""
        translations = {
            "table_is_latest": "Latest",
            "table_download_update": "Update",
        }

        def translate(key: str) -> str:
            return translations[key]

        self.assertEqual(
            format_status_text({
                "update_status": "update",
                "latest_version": "2.0.0",
            }, translate),
            "\u2191 2.0.0",
        )
        self.assertEqual(
            format_status_text({
                "update_status": "latest",
                "latest_version": "1.0.0",
            }, translate),
            "Latest",
        )

    def test_distinguishes_latest_update_and_unknown_versions(self):
        """Only show a status for a known matching version or available update."""
        self.assertEqual(
            get_program_version_status({
                "version": "1.2.0",
                "latest_version": "1.2.0",
            }),
            "latest",
        )
        self.assertEqual(
            get_program_version_status({
                "version": "1.2.0",
                "latest_version": "2.0.0",
                "update_available": True,
            }),
            "update",
        )
        self.assertEqual(
            get_program_version_status({
                "version": "1.2.0",
                "latest_version": "",
            }),
            "",
        )
        self.assertEqual(
            get_program_version_status({
                "version": "1.2.0",
                "latest_version": "2.0.0",
            }),
            "",
        )

    def test_downloaded_update_uses_blue_status_color(self):
        """Use blue only after an update installer has downloaded."""
        self.assertEqual(
            status_cell_color(
                {"update_downloaded": True},
                "update",
            ),
            "#60a5fa",
        )
        self.assertEqual(
            status_cell_color({}, "update"),
            "#fb923c",
        )
        self.assertEqual(
            status_cell_color(
                {"update_downloaded": True},
                "latest",
            ),
            "#4ade80",
        )


def format_winget_table(
    rows: Iterable[Sequence[str]],
    include_available: bool = True,
    headers: Optional[List[str]] = None,
) -> str:
    """Format simple fixed-width winget output for parser tests."""
    headers = list(headers or ["Name", "Id", "Version"])
    widths = [16, 23, 11]
    if include_available:
        if len(headers) == 3:
            headers.append("Available")
        widths.append(11)
    if len(headers) == len(widths):
        headers.append("Source")
    header = "".join(
        f"{value:<{width}}"
        for value, width in zip(headers[:-1], widths)
    ) + headers[-1]
    lines = [header, "-" * len(header)]
    for row in rows:
        values = list(row)
        lines.append(
            "".join(
                f"{value:<{width}}"
                for value, width in zip(values[:-1], widths)
            ) + values[-1]
        )
    return "\n".join(lines)


class ParseWingetListTests(unittest.TestCase):
    """Verify package matching and winget command handling."""

    def setUp(self) -> None:
        """Provide a trusted Winget path for command tests."""
        patcher = patch(
            "src.program_versions.get_winget_path",
            return_value=Path(
                r"C:\Users\Test\AppData\Local\Microsoft\WindowsApps\winget.exe"
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_reads_available_and_current_versions_by_exact_name(self):
        """Use an available version, or current version when up to date."""
        output = format_winget_table(
            [
                ("Example Editor", "Example.Editor", "1.0.0", "1.2.0", "winget"),
                ("Example Player", "Example.Player", "3.4.0", "", "winget"),
                ("Example Edit", "Example.Edit", "7.0.0", "8.0.0", "winget"),
            ]
        )
        programs = [
            {"name": "Example Editor"},
            {"name": "Example Player"},
            {"name": "Example Edit"},
            {"name": "Not Listed"},
        ]

        self.assertEqual(
            parse_winget_list(output, programs),
            ["1.2.0", "3.4.0", "8.0.0", ""],
        )

    def test_ambiguous_name_does_not_guess(self):
        """Leave duplicate package names blank when versions disagree."""
        output = format_winget_table(
            [
                ("Example App", "Example.App.Stable", "1.0", "2.0", "winget"),
                ("Example App", "Example.App.Beta", "1.0", "3.0", "winget"),
            ]
        )

        self.assertEqual(
            parse_winget_list(output, [{"name": "Example App"}]),
            [""],
        )

    def test_reads_current_version_when_no_update_column_exists(self):
        """Use a matched installed version if winget omits the update column."""
        output = format_winget_table(
            [
                ("Example Player", "Example.Player", "3.4.0", "winget"),
            ],
            include_available=False,
        )

        self.assertEqual(
            parse_winget_list(output, [{"name": "Example Player"}]),
            ["3.4.0"],
        )

    def test_reads_german_winget_column_headings(self):
        """Recognize the localized headings used by German Windows."""
        output = format_winget_table(
            [
                ("Example Player", "Example.Player", "3.4.0", "3.5.0", "winget"),
            ],
            headers=["Name", "Id", "Version", "Verfügbar"],
        )

        self.assertEqual(
            parse_winget_list(output, [{"name": "Example Player"}]),
            ["3.5.0"],
        )

    @patch("src.program_versions.subprocess.run")
    def test_returns_exact_package_ids_and_update_flags(self, run: Mock) -> None:
        """Only available updates are marked for installer lookup."""
        run.return_value.returncode = 0
        run.return_value.stdout = format_winget_table(
            [
                ("Example Editor", "Example.Editor", "1.0", "1.2", "winget"),
                ("Example Player", "Example.Player", "3.4", "", "winget"),
            ]
        )
        run.return_value.stderr = ""

        self.assertEqual(
            get_latest_version_details(
                [{"name": "Example Editor"}, {"name": "Example Player"}]
            ),
            (["1.2", "3.4"], ["Example.Editor", "Example.Player"], [True, False]),
        )

    @patch("src.program_versions.subprocess.run")
    def test_does_not_guess_package_id_for_duplicate_names(self, run: Mock) -> None:
        """Keep ambiguous IDs unavailable even when names share a version."""
        run.return_value.returncode = 0
        run.return_value.stdout = format_winget_table(
            [
                ("Example App", "Example.App.Stable", "1.0", "2.0", "winget"),
                ("Example App", "Example.App.Beta", "1.0", "2.0", "winget"),
            ]
        )
        run.return_value.stderr = ""

        self.assertEqual(
            get_latest_version_details([{"name": "Example App"}]),
            (["2.0"], [""], [True]),
        )

    def test_unrecognized_output_is_an_error(self):
        """Reject output that cannot be parsed as a package list."""
        with self.assertRaises(ProgramVersionLookupError):
            parse_winget_list("winget could not connect", [{"name": "App"}])

    @patch("src.program_versions.get_winget_path")
    @patch("src.program_versions.subprocess.run")
    def test_runs_winget_without_a_shell(
        self, run: Mock, get_winget_path: Mock
    ) -> None:
        """Call winget through argv, not through a command shell."""
        get_winget_path.return_value = Path(
            r"C:\Users\Test\AppData\Local\Microsoft\WindowsApps\winget.exe"
        )
        run.return_value.returncode = 0
        run.return_value.stdout = format_winget_table(
            [
                ("Example Editor", "Example.Editor", "1.0.0", "1.2.0", "winget"),
            ]
        )
        run.return_value.stderr = ""

        versions = get_latest_versions([{"name": "Example Editor"}])

        self.assertEqual(versions, ["1.2.0"])
        self.assertEqual(
            run.call_args.args[0][0],
            r"C:\Users\Test\AppData\Local\Microsoft\WindowsApps\winget.exe",
        )
        self.assertEqual(run.call_args.args[0][1], "list")
        self.assertFalse(run.call_args.kwargs["shell"])

    @patch("src.program_versions.subprocess.run")
    def test_reads_installer_url_for_the_exact_available_version(
        self, run: Mock
    ) -> None:
        """Resolve the installer URL for a specific package version."""
        run.return_value.returncode = 0
        run.return_value.stdout = (
            "Version: 1.2.0\n"
            "Installer Url: https://example.test/download/1.2.0.exe\n"
        )
        run.return_value.stderr = ""

        self.assertEqual(
            get_download_url("Example.Editor", "1.2.0"),
            "https://example.test/download/1.2.0.exe",
        )
        self.assertEqual(
            run.call_args.args[0][2:],
            [
                "--id",
                "Example.Editor",
                "--exact",
                "--version",
                "1.2.0",
                "--disable-interactivity",
            ],
        )
        self.assertFalse(run.call_args.kwargs["shell"])

    @patch("src.program_versions.subprocess.run")
    def test_reads_a_localized_installer_url_label(self, run: Mock) -> None:
        """Recognize translated winget field labels for installer URLs."""
        run.return_value.returncode = 0
        run.return_value.stdout = (
            "Version: 1.2.0\n"
            "Installationsprogramm-URL: "
            "https://example.test/download/1.2.0.exe\n"
        )
        run.return_value.stderr = ""

        self.assertEqual(
            get_download_url("Example.Editor", "1.2.0"),
            "https://example.test/download/1.2.0.exe",
        )

    @patch("src.program_versions.subprocess.run")
    def test_requires_an_https_installer_url(self, run: Mock) -> None:
        """Reject winget metadata without a safe web installer URL."""
        run.return_value.returncode = 0
        run.return_value.stdout = "Installer Url: file:///local/setup.exe\n"
        run.return_value.stderr = ""

        with self.assertRaisesRegex(ProgramVersionLookupError, "installer URL"):
            get_download_url("Example.Editor", "1.2.0")

    @patch("src.program_versions.subprocess.run")
    def test_rejects_http_installer_url(self, run: Mock) -> None:
        """Reject winget metadata that provides an HTTP installer URL."""
        run.return_value.returncode = 0
        run.return_value.stdout = (
            "Installer Url: http://example.test/download/setup.exe\n"
        )
        run.return_value.stderr = ""

        with self.assertRaisesRegex(ProgramVersionLookupError, "installer URL"):
            get_download_url("Example.Editor", "1.2.0")

    @patch("src.program_versions.subprocess.run")
    def test_reports_winget_source_errors(self, run: Mock) -> None:
        """Do not treat a failed winget lookup as a successful empty result."""
        run.return_value.returncode = 1
        run.return_value.stdout = ""
        run.return_value.stderr = "Source agreements have not been accepted."

        with self.assertRaisesRegex(ProgramVersionLookupError, "agreements"):
            get_latest_versions([{"name": "Example Editor"}])


if __name__ == "__main__":
    unittest.main()
