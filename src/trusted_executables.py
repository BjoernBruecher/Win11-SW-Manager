"""Resolve Windows executables to absolute, trusted paths."""

import os
from pathlib import Path
from typing import Optional


def get_powershell_path() -> Optional[Path]:
    """Return the absolute Windows PowerShell executable path if present."""
    windows_directory = os.environ.get("SystemRoot") or os.environ.get("windir")
    if not windows_directory:
        return None

    path = (
        Path(windows_directory)
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    return path if path.is_file() else None


def get_winget_path() -> Optional[Path]:
    """Return an absolute Winget executable path if one is available."""
    candidates = []

    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(
            Path(local_app_data) / "Microsoft" / "WindowsApps" / "winget.exe"
        )

    program_files = os.environ.get("ProgramFiles")
    if program_files:
        windows_apps = Path(program_files) / "WindowsApps"
        candidates.extend(
            package_directory / "winget.exe"
            for package_directory in windows_apps.glob(
                "Microsoft.DesktopAppInstaller_*"
            )
            if package_directory.is_dir()
        )

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    return None
