"""Application controller connecting the inventory, view, and services."""

import ctypes
import json
import logging
from subprocess import CompletedProcess, TimeoutExpired
import threading
import tkinter as tk
import webbrowser
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple, cast

from .application_updates import (
    ReleaseCheckError,
    get_latest_release_version,
    is_newer_version
)
from .localization import detect_system_language, translate
from .program_downloads import (
    DownloadProgressTracker,
    UpdateDownloadError,
    download_installer
)
from .program_icons import get_program_icon_ppm
from .driver_repository import DriverRepository
from .program_repository import ProgramRepository
from .program_uninstaller import ProgramUninstaller
from .program_versions import (
    ProgramVersionLookupError,
    get_download_url,
    get_latest_version_details,
    has_safe_download_link,
    is_safe_download_url
)
from .single_instance import (
    acquire_application_mutex,
    release_application_mutex
)
from .software_manager_view import SoftwareManagerView
from .version import APP_VERSION


LATEST_RELEASE_URL = (
    "https://github.com/BjoernBruecher/Win11-SW-Manager/releases/latest"
)
WINGET_TROUBLESHOOTING_URL = (
    "https://github.com/BjoernBruecher/Win11-SW-Manager/"
    "blob/main/README.md#troubleshooting-winget-source-issues"
)

IMPORTED_PROGRAM_FIELDS = frozenset({
    "name",
    "version",
    "install_date",
    "estimated_size",
    "display_icon",
    "publisher",
    "install_location",
    "registry_key",
})


class LatestVersionLookup(NamedTuple):
    """Version metadata and installer links produced by a lookup."""

    versions: Optional[List[str]]
    package_ids: Optional[List[str]]
    updates: Optional[List[bool]]
    download_urls: Optional[List[str]]
    unavailable_links: int


class SoftwareManager:
    """Coordinate application workflows and background registry refreshes."""

    def __init__(self, root: tk.Tk) -> None:
        """Create services and view, then start the initial inventory scan."""
        self.root: tk.Tk = root
        self.repository: ProgramRepository = ProgramRepository()
        self.driver_repository: DriverRepository = DriverRepository()
        self.uninstaller: ProgramUninstaller = ProgramUninstaller()
        self.busy: bool = False
        self.downloads_in_progress: bool = False
        self.latest_version_lookup_generation: int = 0
        self.view: SoftwareManagerView = SoftwareManagerView(
            root,
            on_refresh=self.refresh,
            on_export=self.export_json,
            on_import=self.import_json,
            on_uninstall=self.uninstall_selected,
            on_download_update=self.download_selected_updates,
            on_open_driver_support=self.open_driver_support_page
        )
        self._initial_refresh_id: Optional[str] = self.root.after(
            100, self._start_initial_refresh
        )
        self.root.after(200, self._start_release_check)

    def _start_release_check(self) -> None:
        """Check GitHub for a newer release without blocking the interface."""
        threading.Thread(
            target=self._release_check_worker,
            daemon=True
        ).start()

    def _release_check_worker(self) -> None:
        """Fetch the latest tag and display a link if it is newer."""
        try:
            latest_version: str = get_latest_release_version()
            newer_available: bool = is_newer_version(latest_version, APP_VERSION)
        except (ReleaseCheckError, ValueError) as error:
            logging.warning("Could not check for application updates: %s", error)
            return
        if newer_available:
            self.root.after(
                0, self._show_release_update, latest_version
            )

    def _show_release_update(self, version: str) -> None:
        self.view.set_update_available(version, self.open_latest_release)

    def open_latest_release(self) -> None:
        """Open the latest application release in the default browser."""
        try:
            opened: bool = webbrowser.open(LATEST_RELEASE_URL)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            messagebox.showerror(
                self._text("status_error"),
                self._text("update_browser_error")
            )

    def open_driver_support_page(self, url: str) -> None:
        """Open an official driver support page after validating its URL."""
        if not is_safe_download_url(url):
            messagebox.showerror(
                self._text("status_error"),
                self._text("driver_browser_error")
            )
            return
        try:
            opened: bool = webbrowser.open(url)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            messagebox.showerror(
                self._text("status_error"),
                self._text("driver_browser_error")
            )

    def _start_initial_refresh(self) -> None:
        """Start the initial scan after the main window has rendered."""
        self._initial_refresh_id = None
        self.refresh()

    def _text(self, key: str, **values: object) -> str:
        """Return translated text for the current interface language."""
        return translate(self.view.language.get(), key, **values)

    def refresh(self) -> None:
        """Reload installed programs and icons in a background thread."""
        if self._initial_refresh_id is not None:
            self.root.after_cancel(self._initial_refresh_id)
            self._initial_refresh_id = None
        if self.busy:
            return

        self.latest_version_lookup_generation += 1
        self.busy = True
        self.view.set_status("status_searching")
        self.view.show_list_progress()
        threading.Thread(
            target=self._refresh_worker, daemon=True
        ).start()

    def _refresh_worker(self) -> None:
        """Read both inventories and dispatch their results to the UI thread."""
        try:
            programs: List[Dict[str, Any]] = self.repository.load_programs()
            icon_data: Dict[str, bytes | None] = self._load_program_icons(programs)
        except (OSError, ValueError, ctypes.ArgumentError) as exc:
            programs = []
            icon_data: Dict[str, Optional[bytes]] = {}
            error = str(exc)
        else:
            error = None
        try:
            drivers = self.driver_repository.load_drivers()
        except (OSError, ValueError, RuntimeError, TimeoutExpired) as exc:
            drivers: List[Dict[str, Any]] = []
            driver_error: Optional[str] = str(exc)
        else:
            driver_error = None

        self.root.after(
            0,
            self._finish_refresh,
            programs,
            icon_data,
            error,
            drivers,
            driver_error
        )

    @staticmethod
    def _load_program_icons(
        programs: List[Dict[str, Any]]
    ) -> Dict[str, Optional[bytes]]:
        """Load each distinct registry-provided icon."""
        icon_data: Dict[str, Optional[bytes]] = {}
        for program in programs:
            icon_path: str = str(program.get("display_icon", "")).strip()
            if not icon_path or icon_path in icon_data:
                continue
            try:
                icon_data[icon_path] = get_program_icon_ppm(icon_path)
            except (OSError, ValueError, ctypes.ArgumentError):
                icon_data[icon_path] = None
        return icon_data

    def _finish_refresh(
        self,
        programs: List[Dict[str, Any]],
        icon_data: Dict[str, Optional[bytes]],
        error: Optional[str],
        drivers: List[Dict[str, Any]],
        driver_error: Optional[str]
    ) -> None:
        """Update both inventory tabs after their background scans finish."""
        self.busy = False
        for program in programs:
            program["_trusted_inventory"] = (
                program.get("registry_root") == "HKEY_LOCAL_MACHINE"
            )
        for driver in drivers:
            driver["_trusted_inventory"] = True
        if error:
            self.view.hide_list_progress()
            self.view.set_status("status_error")
            messagebox.showerror(self._text("status_error"), error)
        else:
            program_images: Dict[str, tk.PhotoImage] = {}
            for icon_path, image_data in icon_data.items():
                if not image_data:
                    continue
                try:
                    program_images[icon_path] = tk.PhotoImage(
                        master=self.root,
                        data=image_data
                    )
                except tk.TclError:
                    continue
            self.view.show_list_progress(
                mode="determinate", maximum=len(programs)
            )
            try:
                self.view.set_programs(programs, program_images)
            finally:
                self.view.hide_list_progress()
            self.view.set_status("status_refreshed")
            self._start_latest_version_lookup(programs)
        self.view.set_drivers(drivers)
        if driver_error:
            messagebox.showerror(
                self._text("status_error"),
                self._text("driver_inventory_error", error=driver_error)
            )

    def _start_latest_version_lookup(
        self, programs: List[Dict[str, Any]]
    ) -> None:
        """Check package sources without blocking the interface."""
        if not programs:
            return
        self.latest_version_lookup_generation += 1
        generation: int = self.latest_version_lookup_generation
        self.view.set_latest_versions([""] * len(programs))
        self.view.set_status("status_checking_versions")
        self.view.show_list_progress()
        threading.Thread(
            target=self._latest_version_worker,
            args=(programs, generation),
            daemon=True
        ).start()

    def _latest_version_worker(
        self, programs: List[Dict[str, Any]], generation: int
    ) -> None:
        """Retrieve versions and update download links in the background."""
        try:
            versions, package_ids, updates = get_latest_version_details(
                programs
            )
        except ProgramVersionLookupError:
            lookup = LatestVersionLookup(
                None, None, None, None, 0
            )
        # Keep the background lookup failure visible instead of stranding UI state.
        except Exception:  # pylint: disable=broad-exception-caught
            logging.exception("Could not check latest program versions.")
            lookup = LatestVersionLookup(
                None, None, None, None, 0
            )
        else:
            download_urls: List[str] = [""] * len(programs)
            unavailable_links = 0
            lookup = LatestVersionLookup(
                versions,
                package_ids,
                updates,
                list(download_urls),
                0
            )
            self.root.after(
                0,
                self._finish_latest_version_lookup,
                programs,
                generation,
                lookup,
                False
            )
            for index, (package_id, version, update_available) in enumerate(
                zip(package_ids, versions, updates)
            ):
                if not update_available:
                    continue
                if not package_id:
                    unavailable_links += 1
                    continue
                try:
                    download_urls[index] = get_download_url(
                        package_id, version
                    )
                except ProgramVersionLookupError as exc:
                    logging.warning(
                        "Could not get the download link for %s %s: %s",
                        package_id,
                        version,
                        exc
                    )
                    unavailable_links += 1
                # One unexpected package failure must not stop other lookups.
                except Exception:  # pylint: disable=broad-exception-caught
                    logging.exception(
                        "Unexpected error getting the download link for %s %s.",
                        package_id,
                        version
                    )
                    unavailable_links += 1
            lookup = LatestVersionLookup(
                versions,
                package_ids,
                updates,
                download_urls,
                unavailable_links
            )
        self.root.after(
            0,
            self._finish_latest_version_lookup,
            programs,
            generation,
            lookup
        )

    def _finish_latest_version_lookup(
        self,
        programs: List[Dict[str, Any]],
        generation: int,
        lookup: LatestVersionLookup,
        links_complete: bool = True
    ) -> None:
        """Apply version data only if it still belongs to the shown list."""
        if (
            generation != self.latest_version_lookup_generation
            or self.view.programs is not programs
        ):
            return
        if lookup.versions is None:
            self.view.hide_list_progress()
            self.view.set_status_link(
                "status_versions_unavailable",
                self.open_winget_troubleshooting
            )
            return
        self.view.set_latest_versions(
            lookup.versions,
            package_ids=lookup.package_ids,
            updates=lookup.updates,
            download_urls=lookup.download_urls
        )
        if not links_complete:
            return
        self.view.hide_list_progress()
        if lookup.unavailable_links:
            self.view.set_status(
                "status_download_links_unavailable",
                count=lookup.unavailable_links
            )
        else:
            self.view.set_status("status_versions_checked")

    def open_winget_troubleshooting(self) -> None:
        """Open the README section for winget source troubleshooting."""
        try:
            opened: bool = webbrowser.open(WINGET_TROUBLESHOOTING_URL)
        except (OSError, webbrowser.Error):
            opened = False
        if not opened:
            messagebox.showerror(
                self._text("status_error"),
                self._text("troubleshooting_browser_error")
            )

    def download_selected_updates(self) -> None:
        """Download selected update installers, with no more than two active."""
        if self.downloads_in_progress:
            return

        selected_updates: List[Dict[str, Any]] = [
            program for program in self.view.selected_programs()
            if program.get("update_available")
        ]
        if not selected_updates:
            messagebox.showwarning(
                self._text("download_selection_title"),
                self._text("download_selection_required")
            )
            return

        programs: List[Dict[str, Any]] = [
            program for program in selected_updates
            if has_safe_download_link(program)
        ]
        failures: List[Tuple[str, str]] = [
            (
                str(program.get("name", "")),
                self._text("download_link_unavailable")
            )
            for program in selected_updates
            if not has_safe_download_link(program)
        ]
        if not programs:
            messagebox.showerror(
                self._text("download_error_title"),
                self._text("download_link_unavailable")
            )
            return

        self.downloads_in_progress = True
        self.view.set_downloads_in_progress(True)
        self.view.show_progress("Horizontal.TProgressbar")
        self.view.set_status(
            "status_downloading_updates",
            completed=0,
            total=len(programs)
        )
        try:
            threading.Thread(
                target=self._download_updates_worker,
                args=(programs, failures),
                daemon=True
            ).start()
        except (OSError, RuntimeError) as exc:
            self.downloads_in_progress = False
            self.view.set_downloads_in_progress(False)
            self.view.hide_progress()
            self.view.set_status(
                "status_downloads_failed",
                downloaded=0,
                failed=len(programs) + len(failures)
            )
            messagebox.showerror(
                self._text("download_error_title"), str(exc)
            )

    def _download_updates_worker(
        self,
        programs: List[Dict[str, Any]],
        failures: List[Tuple[str, str]]
    ) -> None:
        """Download the batch with at most two concurrent installer requests."""
        downloaded = 0
        completed = 0
        total: int = len(programs)

        def report_transfer(
            downloaded_bytes: int, total_bytes: Optional[int]
        ) -> None:
            self.root.after(
                0,
                self.view.update_progress,
                downloaded_bytes,
                total_bytes
            )

        transfer_progress = DownloadProgressTracker(report_transfer)

        try:
            download_directory: Path = Path.home() / "Downloads"
        except (OSError, RuntimeError) as exc:
            logging.exception("Could not locate the Downloads folder.")
            failures.extend(
                (str(program.get("name", "")), str(exc))
                for program in programs
            )
            self.root.after(
                0, self._finish_download_batch, downloaded, failures
            )
            return

        try:
            executor = ThreadPoolExecutor(
                max_workers=2, thread_name_prefix="update-download"
            )
        except (OSError, RuntimeError) as exc:
            logging.exception("Could not start update download workers.")
            failures.extend(
                (str(program.get("name", "")), str(exc))
                for program in programs
            )
            self.root.after(
                0, self._finish_download_batch, downloaded, failures
            )
            return

        with executor:
            futures, completed = self._submit_update_downloads(
                executor,
                programs=programs,
                download_directory=download_directory,
                transfer_progress=transfer_progress,
                failures=failures,
                completed=completed,
                total=total,
            )
            downloaded = self._collect_update_downloads(
                futures,
                transfer_progress=transfer_progress,
                failures=failures,
                completed=completed,
                total=total,
            )
        self.root.after(
            0, self._finish_download_batch, downloaded, failures
        )

    def _submit_update_downloads(
        self,
        executor: ThreadPoolExecutor,
        *,
        programs: List[Dict[str, Any]],
        download_directory: Path,
        transfer_progress: DownloadProgressTracker,
        failures: List[Tuple[str, str]],
        completed: int,
        total: int,
    ) -> Tuple[Dict[Future[Path], Dict[str, Any]], int]:
        """Submit installer downloads and report requests that cannot start."""
        futures: Dict[Future[Path], Dict[str, Any]] = {}
        for program in programs:
            try:
                future = executor.submit(
                    download_installer,
                    program,
                    download_directory,
                    progress_callback=(
                        lambda received, expected, item=program:
                        transfer_progress.update(item, received, expected)
                    ),
                )
            except RuntimeError as exc:
                name = str(program.get("name", ""))
                logging.exception(
                    "Could not start the download for %s.", name
                )
                failures.append((name, str(exc)))
                completed += 1
                self.root.after(
                    0, self._update_download_progress, completed, total
                )
                continue
            futures[future] = program
        return futures, completed

    def _collect_update_downloads(
        self,
        futures: Dict[Future[Path], Dict[str, Any]],
        *,
        transfer_progress: DownloadProgressTracker,
        failures: List[Tuple[str, str]],
        completed: int,
        total: int,
    ) -> int:
        """Collect completed installer downloads and update the UI state."""
        downloaded = 0
        for future in as_completed(futures):
            program = futures[future]
            name = str(program.get("name", ""))
            try:
                path = future.result()
            except UpdateDownloadError as exc:
                logging.warning(
                    "Could not download the update for %s: %s", name, exc
                )
                failures.append((name, str(exc)))
            # Preserve per-program failure reporting and finish the whole batch.
            except Exception as exc:  # pylint: disable=broad-exception-caught
                logging.exception(
                    "Unexpected error downloading the update for %s.", name
                )
                failures.append((name, str(exc)))
            else:
                downloaded += 1
                logging.info("Downloaded update for %s to %s", name, path)
                self.root.after(
                    0, self.view.mark_update_downloaded, program
                )
            transfer_progress.refresh()
            completed += 1
            self.root.after(
                0, self._update_download_progress, completed, total
            )
        return downloaded

    def _update_download_progress(
        self, completed: int, total: int
    ) -> None:
        """Update the footer as each selected installer finishes."""
        self.view.set_status(
            "status_downloading_updates",
            completed=completed,
            total=total
        )

    def _finish_download_batch(
        self,
        downloaded: int,
        failures: List[Tuple[str, str]]
    ) -> None:
        """Restore the download action and report the batch result."""
        self.downloads_in_progress = False
        self.view.set_downloads_in_progress(False)
        self.view.hide_progress()
        if failures:
            failed: int = len(failures)
            self.view.set_status(
                "status_downloads_partial" if downloaded else
                "status_downloads_failed",
                downloaded=downloaded,
                failed=failed
            )
            details: str = "\n".join(
                f"{name}: {reason}" for name, reason in failures
            )
            show_message: Callable[..., str] = (
                messagebox.showwarning if downloaded
                else messagebox.showerror
            )
            show_message(
                self._text("download_error_title"),
                self._text("download_batch_errors", errors=details)
            )
            return
        self.view.set_status(
            "status_downloads_complete", count=downloaded
        )

    def export_json(self) -> None:
        """Save the full program inventory as a JSON file."""
        path: str = filedialog.asksaveasfilename(
            title=self._text("export_title"),
            defaultextension=".json",
            initialfile=self._text("json_filename"),
            filetypes=[(self._text("json_files"), "*.json")]
        )
        if not path:
            return

        export_programs = [
            {
                key: value
                for key, value in program.items()
                if key != "_trusted_inventory"
            }
            for program in self.view.programs
        ]
        data: Dict[str, Any] = {
            "export_date": datetime.now().isoformat(),
            "program_count": len(export_programs),
            "programs": export_programs
        }
        try:
            with open(path, "w", encoding="utf-8") as json_file:
                json.dump(data, json_file, indent=4, ensure_ascii=False)
            self.view.set_status("status_exported")
            messagebox.showinfo(
                self._text("export_title"),
                self._text("export_success")
            )
        except (OSError, TypeError, ValueError) as exc:
            messagebox.showerror(
                self._text("export_error_title"), str(exc)
            )

    def import_json(self) -> None:
        """Load and validate a program inventory from a JSON file."""
        path: str = filedialog.askopenfilename(
            title=self._text("import_json"),
            initialfile=self._text("json_filename"),
            filetypes=[(self._text("json_files"), "*.json")]
        )
        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as json_file:
                data = json.load(json_file)
            if not isinstance(data, dict):
                raise ValueError(self._text("invalid_json"))

            data_object = cast(Dict[str, object], data)
            imported_value: object = data_object.get("programs", [])
            if not isinstance(imported_value, list):
                raise ValueError(self._text("invalid_json"))
            imported_items = cast(List[object], imported_value)
            imported: List[Dict[str, Any]] = []
            for program in imported_items:
                if not isinstance(program, dict):
                    raise ValueError(self._text("invalid_programs"))
                program_object = cast(Dict[str, object], program)
                if not isinstance(program_object.get("name"), str):
                    raise ValueError(self._text("invalid_programs"))
                sanitized = {
                    key: value
                    for key, value in program_object.items()
                    if key in IMPORTED_PROGRAM_FIELDS
                }
                imported.append(cast(Dict[str, Any], sanitized))
            self.view.show_list_progress(
                mode="determinate", maximum=len(imported)
            )
            try:
                self.view.set_programs(imported, self.view.program_icons)
            finally:
                self.view.hide_list_progress()
            self.view.set_status("status_imported")
            self._start_latest_version_lookup(imported)
        except (OSError, TypeError, UnicodeError, ValueError) as exc:
            messagebox.showerror(
                self._text("import_error_title"), str(exc)
            )

    def uninstall_selected(self) -> None:
        """Process each selected program with its individual confirmation."""
        programs: List[Dict[str, Any]] = self.view.selected_programs()
        if not programs:
            messagebox.showwarning(
                self._text("selection_warning_title"),
                self._text("selection_warning")
            )
            return

        self._uninstall_programs(programs)
        self.refresh()

    def _update_uninstall_progress(
        self,
        counts: Tuple[int, int, int],
        current_program: str = ""
    ) -> None:
        """Refresh uninstall counts and the main-window progress bar."""
        successful, processed, total = counts
        status_text: str = self._text(
            "progress_status",
            successful=successful,
            total=total,
            remaining=total - successful,
            processed=processed
        )
        if current_program:
            status_text += self._text(
                "progress_current", program=current_program
            )
        if total > 1:
            self.view.update_progress(processed, total, "#b83d50")
        self.view.status.config(text=status_text)
        self.root.update_idletasks()

    def _uninstall_programs(
        self, programs: List[Dict[str, Any]]
    ) -> None:
        """Uninstall selected programs and update their progress."""
        total: int = len(programs)
        if total > 1:
            self.view.show_progress("Uninstall.Horizontal.TProgressbar", total)
        successful = 0
        try:
            for processed, program in enumerate(programs, start=1):
                self._update_uninstall_progress(
                    (successful, processed - 1, total),
                    program["name"]
                )
                if self.uninstall_one(program):
                    successful += 1
                self._update_uninstall_progress(
                    (successful, processed, total)
                )
        finally:
            if total > 1:
                self.view.hide_progress()
        self.view.set_status(
            "status_uninstall_finished",
            successful=successful,
            total=total
        )

    def uninstall_one(self, program: Dict[str, Any]) -> bool:
        """Confirm and safely run one program's uninstall command."""
        name = program["name"]
        is_driver = bool(program.get("driver"))
        command = (
            str(program.get("uninstall_string", ""))
            or str(program.get("quiet_uninstall_string", ""))
        ) if bool(program.get("_trusted_inventory")) else ""
        if not bool(program.get("_trusted_inventory")):
            command = self._resolve_trusted_uninstall_command(program)
        if not command:
            messagebox.showwarning(
                self._text("no_uninstall_title"),
                self._text("no_uninstall_command", name=name)
            )
            return False

        confirmation = (
            self._text(
                "driver_confirm_message",
                inf=program.get("inf_name", ""),
                name=name
            )
            if is_driver
            else self._text("single_confirm_message", name=name)
        )
        confirmation = f"{confirmation}\n\n{command}"
        confirm: bool = messagebox.askyesno(
            self._text(
                "driver_confirm_title" if is_driver else "single_confirm_title"
            ),
            confirmation
        )
        if not confirm:
            return False

        try:
            result: CompletedProcess[bytes] = self.uninstaller.run(
                command, language=self.view.language.get()
            )
        except (OSError, ValueError, ctypes.ArgumentError) as exc:
            messagebox.showerror(
                self._text("uninstall_error_title"),
                f"{name}:\n{exc}"
            )
            return False

        if result.returncode == 0:
            messagebox.showinfo(
                self._text("uninstall_success_title"),
                self._text("uninstall_success", name=name)
            )
            return True
        messagebox.showwarning(
            self._text("uninstall_failed_title"),
            self._text(
                "uninstall_failed", code=result.returncode
            )
        )
        return False

    def _resolve_trusted_uninstall_command(
        self, program: Dict[str, Any]
    ) -> str:
        """Resolve an imported record back to a trusted registry command."""
        name = str(program.get("name", "")).strip()
        if not name:
            return ""
        registry_key = str(program.get("registry_key", "")).strip()
        version = str(program.get("version", "")).strip()
        try:
            trusted_programs = self.repository.load_programs()
        except (OSError, ValueError, RuntimeError):
            return ""
        for trusted in trusted_programs:
            if trusted.get("registry_root") != "HKEY_LOCAL_MACHINE":
                continue
            trusted_name = str(trusted.get("name", "")).strip()
            trusted_key = str(trusted.get("registry_key", "")).strip()
            trusted_version = str(trusted.get("version", "")).strip()
            if trusted_name.lower() != name.lower():
                continue
            if registry_key and trusted_key != registry_key:
                continue
            if version and trusted_version != version:
                continue
            command = (
                str(trusted.get("uninstall_string", "")).strip()
                or str(trusted.get("quiet_uninstall_string", "")).strip()
            )
            if command:
                return command
        return ""


def main() -> None:
    """Launch the Windows software manager."""
    instance_mutex: int | None = acquire_application_mutex()
    if instance_mutex is None:
        language: str = detect_system_language()
        messagebox.showinfo(
            translate(language, "already_running_title"),
            translate(language, "already_running_message")
        )
        return

    try:
        main_window = tk.Tk()
        SoftwareManager(main_window)
        main_window.mainloop()
    finally:
        release_application_mutex(instance_mutex)
