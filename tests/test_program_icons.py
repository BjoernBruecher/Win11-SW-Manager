"""Tests for safe application-icon path handling."""

import unittest
from unittest.mock import Mock, patch

from src.program_icons import get_program_icon_ppm, is_safe_local_icon_path


class ProgramIconPathTests(unittest.TestCase):
    """Verify icon extraction rejects network and device paths."""

    def test_rejects_unc_icon_path(self) -> None:
        """Reject a UNC server-and-share path."""
        self.assertFalse(is_safe_local_icon_path(r"\\server\share\app.exe"))

    def test_rejects_windows_device_namespace_path(self) -> None:
        """Reject Win32 device namespace paths."""
        self.assertFalse(is_safe_local_icon_path(r"\\?\C:\app.exe"))
        self.assertFalse(is_safe_local_icon_path(r"\\.\C:\app.exe"))

    def test_rejects_relative_icon_path(self) -> None:
        """Reject icon paths without a drive root."""
        self.assertFalse(is_safe_local_icon_path(r"app.exe"))

    def test_accepts_absolute_local_drive_path(self) -> None:
        """Accept an absolute local drive path."""
        self.assertTrue(is_safe_local_icon_path(r"C:\Program Files\App\app.exe"))

    def test_rejects_mapped_network_drive(self) -> None:
        """Reject a drive reported as a mapped network resource."""
        with patch("src.program_icons.sys.platform", "win32"):
            with patch(
                "src.program_icons.ctypes.windll", create=True
            ) as windll:
                windll.kernel32.GetDriveTypeW.return_value = 4
                self.assertFalse(is_safe_local_icon_path(r"Z:\App\app.exe"))

    @patch("src.program_icons.os.path.isfile", return_value=False)
    @patch("src.program_icons._extract_icon_handles")
    def test_unc_path_is_not_checked_or_extracted(
        self, extract_icon: Mock, isfile: Mock
    ) -> None:
        """Stop before filesystem and icon extraction calls for UNC paths."""
        self.assertIsNone(get_program_icon_ppm(r"\\server\share\app.exe"))
        isfile.assert_not_called()
        extract_icon.assert_not_called()


if __name__ == "__main__":
    unittest.main()
