"""Download selected update installers without executing them."""

import http.client
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Tuple
from urllib.parse import unquote, urlsplit

from .program_versions import has_safe_download_link, is_safe_download_url


class UpdateDownloadError(RuntimeError):
    """Raised when an update installer cannot be downloaded safely."""


class DownloadProgressTracker:
    """Aggregate byte progress from concurrent installer downloads."""

    def __init__(
        self, report: Callable[[int, Optional[int]], None]
    ) -> None:
        self._report = report
        self._progress: Dict[int, Tuple[int, Optional[int]]] = {}
        self._lock = threading.Lock()
        self._last_report = 0.0

    def update(
        self,
        program: Dict[str, Any],
        downloaded_bytes: int,
        total_bytes: Optional[int]
    ) -> None:
        """Record one transfer update and publish when not rate-limited."""
        with self._lock:
            self._progress[id(program)] = (downloaded_bytes, total_bytes)
            self._publish_locked(force=False)

    def refresh(self) -> None:
        """Publish the latest aggregate after a download finishes."""
        with self._lock:
            self._publish_locked(force=True)

    def _publish_locked(self, force: bool) -> None:
        now = time.monotonic()
        if not force and now - self._last_report < 0.1:
            return
        self._last_report = now

        sizes_known = bool(self._progress) and all(
            total is not None
            for _, total in self._progress.values()
        )
        downloaded_bytes = sum(
            downloaded
            for downloaded, _ in self._progress.values()
        )
        total_bytes = (
            sum(total for _, total in self._progress.values() if total is not None)
            if sizes_known else None
        )
        self._report(downloaded_bytes, total_bytes)


def _safe_filename_component(value: object, fallback: str) -> str:
    component = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(value).strip())
    component = component.rstrip(" .")[:120]
    if not component or component in {".", ".."}:
        return fallback
    if re.match(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])$", component, re.I):
        return f"_{component}"
    return component


def _installer_filename(program: Dict[str, Any], url: str) -> str:
    name = _safe_filename_component(program.get("name", ""), "update")
    version = _safe_filename_component(
        program.get("latest_version", ""), "latest"
    )
    extension = Path(unquote(urlsplit(url).path)).suffix
    if not re.fullmatch(r"\.[A-Za-z0-9]{1,10}", extension):
        extension = ""
    filename = f"{name} {version}"
    filename = filename[:180 - len(extension)].rstrip(" .")
    return f"{filename}{extension}"


def _move_to_unique_destination(
    temporary_path: Path, directory: Path, filename: str
) -> Path:
    stem = Path(filename).stem
    suffix = Path(filename).suffix
    for index in range(1, 10000):
        candidate_name = (
            filename if index == 1 else f"{stem} ({index}){suffix}"
        )
        destination = directory / candidate_name
        try:
            temporary_path.rename(destination)
        except FileExistsError:
            continue
        return destination
    raise UpdateDownloadError(
        f"Could not choose a unique filename for {filename}."
    )


def _response_content_length(response: object) -> Optional[int]:
    headers = getattr(response, "headers", None)
    try:
        total_size = int(
            headers.get("Content-Length", "") if headers is not None else ""
        )
    except (TypeError, ValueError):
        return None
    return total_size if total_size > 0 else None


def _stream_response(
    response: Any,
    installer_file: Any,
    progress_callback: Optional[
        Callable[[int, Optional[int]], None]
    ]
) -> int:
    total_size = _response_content_length(response)
    if progress_callback is not None:
        progress_callback(0, total_size)

    downloaded_bytes = 0
    while True:
        chunk = response.read(1024 * 1024)
        if not chunk:
            break
        installer_file.write(chunk)
        downloaded_bytes += len(chunk)
        if progress_callback is not None:
            progress_callback(downloaded_bytes, total_size)

    if total_size is None and progress_callback is not None:
        progress_callback(downloaded_bytes, downloaded_bytes)
    return downloaded_bytes


def download_installer(
    program: Dict[str, Any],
    download_directory: Path,
    progress_callback: Optional[Callable[[int, Optional[int]], None]] = None
) -> Path:
    """Download a safe update URL to disk without launching the installer."""
    url = str(program.get("download_url", "")).strip()
    if not has_safe_download_link(program):
        raise UpdateDownloadError("A valid download link is not available.")

    try:
        download_directory.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".win11-sw-manager-",
            suffix=".part",
            dir=str(download_directory)
        )
    except OSError as exc:
        raise UpdateDownloadError(str(exc)) from exc

    temporary_path = Path(temporary_name)
    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Win11-SW-Manager"}
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            if not is_safe_download_url(response.geturl()):
                raise UpdateDownloadError(
                    "The installer redirected to an unsafe URL."
                )
            with os.fdopen(descriptor, "wb") as installer_file:
                descriptor = -1
                size = _stream_response(
                    response, installer_file, progress_callback
                )
        if not size:
            raise UpdateDownloadError("The installer download was empty.")
        return _move_to_unique_destination(
            temporary_path,
            download_directory,
            _installer_filename(program, url)
        )
    except (
        OSError,
        urllib.error.URLError,
        http.client.HTTPException,
        ValueError
    ) as exc:
        raise UpdateDownloadError(str(exc)) from exc
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass
