"""Tests for application-level version lookup behavior."""

# pyright: reportPrivateUsage=false, reportAttributeAccessIssue=false
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false
# pyright: reportUnknownLambdaType=false, reportUnknownParameterType=false
# pyright: reportUnknownVariableType=false, reportMissingParameterType=false

import threading
import time
import json
import tempfile
from typing import Any, Callable, Dict, Optional
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.rounded_widgets import RoundedButton
from src.software_manager import (
    LatestVersionLookup,
    SoftwareManager,
    WINGET_TROUBLESHOOTING_URL,
)
from src.software_manager_view import SoftwareManagerView


class SoftwareManagerTests(unittest.TestCase):
    """Verify troubleshooting guidance for winget lookup failures."""

    @patch("src.software_manager.messagebox.showerror")
    @patch("src.software_manager.filedialog.askopenfilename")
    def test_import_discards_supplied_uninstall_commands(
        self, askopenfilename: Mock, _showerror: Mock
    ) -> None:
        """Imported execution fields must never enter the active inventory."""
        payload = {
            "programs": [{
                "name": "Browser",
                "registry_key": "Browser",
                "uninstall_string": "cmd.exe /c calc.exe",
                "quiet_uninstall_string": "powershell.exe -c calc",
                "update_url": "https://example.com/payload",
                "driver": True,
            }]
        }
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".json", delete=False
        ) as json_file:
            json.dump(payload, json_file)
            json_path = json_file.name
        askopenfilename.return_value = json_path

        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            show_list_progress=Mock(),
            set_programs=Mock(),
            program_icons={},
            hide_list_progress=Mock(),
            set_status=Mock(),
        )
        manager.view.language = SimpleNamespace(get=lambda: "US")
        setattr(manager, "_text", lambda key, **kwargs: key)
        setattr(manager, "_start_latest_version_lookup", Mock())

        manager.import_json()

        imported = manager.view.set_programs.call_args.args[0]
        self.assertEqual(imported, [{
            "name": "Browser",
            "registry_key": "Browser",
        }])
        Path(json_path).unlink()

    def test_uninstall_rejects_unmatched_imported_command_identity(self) -> None:
        """An imported record cannot provide or trigger an arbitrary command."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.repository = SimpleNamespace(load_programs=Mock(return_value=[]))
        manager.view = SimpleNamespace(
            language=SimpleNamespace(get=lambda: "US"),
        )
        setattr(manager, "_text", lambda key, **kwargs: key)

        with patch("src.software_manager.messagebox.showwarning") as warning:
            result = manager.uninstall_one({
                "name": "Browser",
                "registry_key": "Browser",
                "uninstall_string": "cmd.exe /c calc.exe",
            })

        self.assertFalse(result)
        warning.assert_called_once()

    def test_uninstall_rejects_current_user_registry_command(self) -> None:
        """HKCU uninstall entries must not run in the elevated process."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.repository = SimpleNamespace(load_programs=Mock(return_value=[{
            "name": "Browser",
            "registry_key": "Browser",
            "registry_root": "HKEY_CURRENT_USER",
            "uninstall_string": "vendor.exe /uninstall",
        }]))
        manager.view = SimpleNamespace(
            language=SimpleNamespace(get=lambda: "US"),
        )
        setattr(manager, "_text", lambda key, **kwargs: key)

        with patch("src.software_manager.messagebox.showwarning") as warning:
            result = manager.uninstall_one({
                "name": "Browser",
                "registry_key": "Browser",
                "registry_root": "HKEY_CURRENT_USER",
            })

        self.assertFalse(result)
        warning.assert_called_once()

    @patch("src.software_manager_view.ttk.Scrollbar")
    @patch("src.software_manager_view.ttk.Treeview")
    def test_create_table_returns_widget_without_setting_read_only_property(
        self, treeview: Mock, _scrollbar: Mock
    ) -> None:
        """Build the tree for the interface builder to store."""
        view: SoftwareManagerView = SoftwareManagerView.__new__(
            SoftwareManagerView
        )
        view.widgets = {"status_cells": {}}
        tree = treeview.return_value

        result = view._create_table(Mock())  # pylint: disable=protected-access

        self.assertIs(result, tree)

    @patch("src.software_manager.is_newer_version", return_value=True)
    @patch(
        "src.software_manager.get_latest_release_version",
        return_value="0.9.14.1",
    )
    def test_new_release_is_dispatched_to_the_ui(
        self, _get_latest_release_version: Mock, _is_newer_version: Mock
    ) -> None:
        """Only send a newer GitHub version to the UI thread."""
        scheduled = []
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.root = SimpleNamespace(
            after=lambda delay, callback, *args: scheduled.append(
                (delay, callback, args)
            )
        )

        manager._release_check_worker()  # pylint: disable=protected-access

        self.assertEqual(len(scheduled), 1)
        self.assertEqual(scheduled[0][2], ("0.9.14.1",))

    @patch("src.software_manager.is_newer_version", return_value=False)
    @patch(
        "src.software_manager.get_latest_release_version",
        return_value="0.9.13.17",
    )
    def test_current_release_does_not_show_an_update_link(
        self, _get_latest_release_version: Mock, _is_newer_version: Mock
    ) -> None:
        """Do not show the release link when this build is current."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.root = Mock()

        manager._release_check_worker()  # pylint: disable=protected-access

        manager.root.after.assert_not_called()

    @patch("src.software_manager.webbrowser.open", return_value=True)
    def test_release_link_opens_the_latest_github_release(self, open_browser: Mock) -> None:
        """Open GitHub's latest release page from the footer link."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)

        manager.open_latest_release()

        open_browser.assert_called_once_with(
            "https://github.com/BjoernBruecher/"
            "Win11-SW-Manager/releases/latest"
        )

    @patch("src.software_manager.webbrowser.open", return_value=True)
    def test_driver_update_link_opens_the_vendor_page(
        self, open_browser: Mock
    ) -> None:
        """Open an official vendor page when a driver link is activated."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            language=SimpleNamespace(get=lambda: "US")
        )
        url = "https://www.intel.com/content/www/us/en/support/detect.html"

        manager.open_driver_support_page(url)

        open_browser.assert_called_once_with(url)

    @patch("src.software_manager.messagebox.showerror")
    @patch("src.software_manager.webbrowser.open")
    def test_driver_update_link_rejects_non_web_urls(
        self, open_browser: Mock, show_error: Mock
    ) -> None:
        """Reject a driver status link that is not an HTTP(S) URL."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            language=SimpleNamespace(get=lambda: "US")
        )

        manager.open_driver_support_page("file:///C:/Windows")

        open_browser.assert_not_called()
        show_error.assert_called_once()

    @patch("src.software_manager.get_download_url")
    @patch("src.software_manager.get_latest_version_details")
    def test_versions_are_dispatched_before_download_link_lookups(
        self, get_versions: Mock, get_download_url: Mock
    ) -> None:
        """Show available versions without waiting for installer URLs."""
        programs: list[dict[str, str]] = [{"name": "Example App"}]
        scheduled = []
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.root = SimpleNamespace(
            after=lambda delay, callback, *args: scheduled.append(args)
        )
        get_versions.return_value = (["2.0"], ["Example.App"], [True])

        def find_download_url(*_args) -> str:
            self.assertEqual(len(scheduled), 1)
            return "https://example.com/installer.exe"

        get_download_url.side_effect = find_download_url

        manager._latest_version_worker(  # pylint: disable=protected-access
            programs, 3
        )

        self.assertEqual(len(scheduled), 2)
        self.assertEqual(scheduled[0][2].versions, ["2.0"])
        self.assertEqual(scheduled[0][2].download_urls, [""])
        self.assertFalse(scheduled[0][3])
        self.assertEqual(scheduled[1][2].download_urls, [
            "https://example.com/installer.exe"
        ])

    @patch("src.software_manager.get_latest_version_details")
    def test_unexpected_lookup_error_is_reported_to_ui(self, get_versions: Mock) -> None:
        """Dispatch a failure result instead of leaving the status checking."""
        programs = []
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.root = Mock()
        get_versions.side_effect = RuntimeError("unexpected failure")

        with self.assertLogs("root", level="ERROR"):
            manager._latest_version_worker(  # pylint: disable=protected-access
                programs, 3
            )

        manager.root.after.assert_called_once()
        self.assertIsNone(manager.root.after.call_args.args[4].versions)

    @patch("src.software_manager.threading.Thread")
    def test_selected_updates_are_started_as_one_batch(self, thread: Mock) -> None:
        """Include every selected safe update and ignore non-updates."""
        selected = [
            {
                "name": "First App",
                "update_available": True,
                "download_url": "https://example.com/first.exe",
            },
            {
                "name": "Second App",
                "update_available": True,
                "download_url": "https://example.com/second.exe",
            },
            {"name": "Current App", "update_available": False},
        ]
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.downloads_in_progress = False
        manager.view = SimpleNamespace(
            selected_programs=lambda: selected,
            set_downloads_in_progress=Mock(),
            show_progress=Mock(),
            hide_progress=Mock(),
            set_status=Mock()
        )

        manager.download_selected_updates()

        self.assertEqual(len(thread.call_args.kwargs["args"][0]), 2)
        self.assertEqual(thread.call_args.kwargs["args"][1], [])
        manager.view.show_progress.assert_called_once_with(
            "Horizontal.TProgressbar"
        )
        thread.return_value.start.assert_called_once()
        self.assertTrue(manager.downloads_in_progress)

    def test_download_worker_never_runs_more_than_two_downloads(self) -> None:
        """Run parallel downloads with a hard two-worker ceiling."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.root = Mock()
        download_lock = threading.Lock()
        start_together = threading.Barrier(2)
        active = 0
        maximum_active = 0
        started = 0

        def fake_download(
            program: Dict[str, str],
            _directory: Path,
            *,
            progress_callback: Optional[Callable[[int, Optional[int]], None]] = None,
        ) -> Path:
            nonlocal active, maximum_active, started
            if progress_callback is not None:
                progress_callback(5, 10)
            with download_lock:
                started += 1
                wait_for_pair: bool = started <= 2
                active += 1
                maximum_active = max(maximum_active, active)
            try:
                if wait_for_pair:
                    start_together.wait(timeout=2)
                time.sleep(0.02)
                return Path(program["name"])
            finally:
                with download_lock:
                    active -= 1

        programs: list[dict[str, str]] = [
            {"name": f"App {index}"} for index in range(5)
        ]
        manager.view = SimpleNamespace(
            mark_update_downloaded=Mock(),
            update_progress=Mock()
        )
        with patch(
            "src.software_manager.download_installer",
            side_effect=fake_download
        ):
            manager._download_updates_worker(  # pylint: disable=protected-access
                programs, []
            )

        self.assertEqual(maximum_active, 2)
        self.assertEqual(
            manager.root.after.call_args.args[1].__name__,
            "_finish_download_batch"
        )
        callbacks: list[Any] = [
            call.args[1] for call in manager.root.after.call_args_list
        ]
        self.assertEqual(
            callbacks.count(manager.view.mark_update_downloaded),
            len(programs),
        )

    def test_uninstall_progress_shows_percentage_on_red_bar(self) -> None:
        """Update main-window progress and status without a progress window."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            update_progress=Mock(),
            status=Mock(),
            language=SimpleNamespace(get=lambda: "US")
        )
        manager.root = Mock()

        manager._update_uninstall_progress(  # pylint: disable=protected-access
            (1, 2, 4)
        )

        manager.view.update_progress.assert_called_once_with(
            2, 4, "#b83d50"
        )
        status_text: str = manager.view.status.config.call_args.kwargs["text"]
        self.assertIn("2 of 4 processed", status_text)
        manager.root.update_idletasks.assert_called_once_with()

    @patch("src.software_manager.messagebox.askyesno")
    def test_uninstall_selection_skips_batch_confirmation(
        self, askyesno: Mock
    ) -> None:
        """Start the batch directly; individual confirmations remain in place."""
        programs = [{"name": "Example App"}]
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            selected_programs=Mock(return_value=programs)
        )

        with patch.object(manager, "_uninstall_programs") as uninstall:
            with patch.object(manager, "refresh") as refresh:
                manager.uninstall_selected()

        uninstall.assert_called_once_with(programs)
        refresh.assert_called_once_with()
        askyesno.assert_not_called()

    @patch("src.software_manager_view.position_status_cells")
    def test_multiple_updateable_selections_enable_downloads(
        self, _position_status_cells
    ) -> None:
        """Enable the batch action when selected rows have safe update links."""
        view: SoftwareManagerView = SoftwareManagerView.__new__(SoftwareManagerView)
        view._interface_widgets = SimpleNamespace(  # pylint: disable=protected-access
            tree=Mock(),
            status=Mock(),
            list_progress=Mock(),
        )
        view.tree.selection.return_value = ("1", "2")
        view.widgets = {
            "summary_values": {"selected": Mock()},
            "action_buttons": {
                "download_update": Mock(),
                "uninstall_button": Mock(),
            },
            "status_cells": {},
        }
        view.downloads_in_progress = False
        view.selected_programs = Mock(return_value=[
            {
                "update_available": True,
                "download_url": "https://example.com/first.exe",
            },
            {
                "update_available": True,
                "download_url": "https://example.com/second.exe",
            },
        ])

        view.update_selection_count()

        button: RoundedButton = view.action_buttons["download_update"]
        button.set_enabled.assert_called_once_with(True)
        uninstall_button: RoundedButton = view.action_buttons[
            "uninstall_button"
        ]
        uninstall_button.set_enabled.assert_called_once_with(True)

        view.set_downloads_in_progress(True)

        self.assertFalse(button.set_enabled.call_args.args[0])

        view.selected_programs.return_value = []
        view.update_selection_count()

        self.assertFalse(uninstall_button.set_enabled.call_args.args[0])

    @patch("src.software_manager_view.SoftwareManagerView.selected_programs")
    @patch("src.software_manager_view.SoftwareManagerView._populate_program_table")
    def test_download_completion_marks_only_current_program(
        self, populate_program_table, selected_programs
    ) -> None:
        """Store downloaded state on the matching visible inventory row."""
        program = {"name": "Example App", "update_available": True}
        view: SoftwareManagerView = SoftwareManagerView.__new__(SoftwareManagerView)
        view.programs = [program]
        selected_programs.return_value = [program]

        view.mark_update_downloaded(program)

        self.assertTrue(program["update_downloaded"])
        populate_program_table.assert_called_once_with([program])

    def test_failed_lookup_exposes_troubleshooting_link(self) -> None:
        """Expose the README link when latest-version lookup fails."""
        programs = []
        view = Mock()
        view.programs = programs
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.latest_version_lookup_generation = 3
        manager.view = view

        manager._finish_latest_version_lookup(  # pylint: disable=protected-access
            programs,
            3,
            LatestVersionLookup(None, None, None, None, 0)
        )

        view.set_status_link.assert_called_once_with(
            "status_versions_unavailable",
            manager.open_winget_troubleshooting
        )
        view.hide_list_progress.assert_called_once_with()

    @patch("src.software_manager.threading.Thread")
    def test_latest_version_lookup_shows_indeterminate_progress(
        self, thread: Mock
    ) -> None:
        """Show the shared bouncing progress bar during version checking."""
        programs = [{"name": "Example App"}]
        view = Mock()
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.latest_version_lookup_generation = 0
        manager.view = view

        manager._start_latest_version_lookup(  # pylint: disable=protected-access
            programs
        )

        view.show_list_progress.assert_called_once_with()
        view.set_status.assert_called_once_with("status_checking_versions")
        thread.return_value.start.assert_called_once_with()

    def test_lookup_progress_stays_visible_until_links_are_complete(self) -> None:
        """Keep progress visible between version and installer-link results."""
        programs = [{"name": "Example App"}]
        view = Mock()
        view.programs = programs
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.latest_version_lookup_generation = 3
        manager.view = view
        lookup = LatestVersionLookup(
            ["2.0"], ["Example.App"], [True], [""], 0
        )

        manager._finish_latest_version_lookup(  # pylint: disable=protected-access
            programs, 3, lookup, links_complete=False
        )

        view.hide_list_progress.assert_not_called()

        manager._finish_latest_version_lookup(  # pylint: disable=protected-access
            programs, 3, lookup
        )

        view.hide_list_progress.assert_called_once_with()

    def test_list_progress_uses_indeterminate_animation(self) -> None:
        """Animate the shared footer progress indicator while work is pending."""
        progress = Mock()
        progress.winfo_manager.return_value = ""
        view: SoftwareManagerView = SoftwareManagerView.__new__(
            SoftwareManagerView
        )
        view._interface_widgets = SimpleNamespace(  # pylint: disable=protected-access
            list_progress=progress
        )

        view.show_list_progress()

        progress.configure.assert_called_once_with(
            mode="indeterminate", maximum=100, value=0
        )
        progress.pack.assert_called_once()
        progress.start.assert_called_once_with(12)

        view.hide_list_progress()

        self.assertEqual(progress.stop.call_count, 2)
        progress.pack_forget.assert_called_once_with()

    @patch("src.software_manager.webbrowser.open", return_value=True)
    def test_troubleshooting_link_opens_readme_anchor(self, open_browser) -> None:
        """Open the README section from the status link callback."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)

        manager.open_winget_troubleshooting()

        open_browser.assert_called_once_with(WINGET_TROUBLESHOOTING_URL)

    @patch("src.software_manager.messagebox.showerror")
    @patch("src.software_manager.webbrowser.open", return_value=False)
    def test_troubleshooting_link_reports_browser_failure(
        self, _open_browser, show_error
    ) -> None:
        """Report when the user's browser cannot open the README link."""
        manager: SoftwareManager = SoftwareManager.__new__(SoftwareManager)
        manager.view = SimpleNamespace(
            language=SimpleNamespace(get=lambda: "US")
        )

        manager.open_winget_troubleshooting()

        show_error.assert_called_once_with(
            "Error",
            "The troubleshooting guide could not be opened in a browser."
        )
