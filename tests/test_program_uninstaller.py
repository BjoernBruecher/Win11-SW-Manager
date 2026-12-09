"""Tests for safe Windows application uninstall command preparation."""

import unittest
from unittest.mock import patch

from src.program_uninstaller import ProgramUninstaller


class ProgramUninstallerTests(unittest.TestCase):
    """Verify silent MSI switches are blocked consistently."""

    def test_blocks_command_shells_before_process_execution(self) -> None:
        """Reject command interpreters that could execute imported payloads."""
        for command in (
            "cmd.exe /c calc.exe",
            "powershell.exe -EncodedCommand aGVsbG8=",
            "wscript.exe payload.vbs",
            "python.exe -c \"print('payload')\"",
            "node.exe payload.js",
        ):
            with self.subTest(command=command):
                with patch(
                    "src.program_uninstaller.ProgramUninstaller.split_command",
                    return_value=command.split(),
                ):
                    with self.assertRaises(ValueError):
                        ProgramUninstaller.prepare_arguments(command)

    def test_blocks_silent_msi_variants(self) -> None:
        """Reject quiet and passive MSI switches before process execution."""
        for argument in (
            "/qn",
            "/qn+",
            "/qb",
            "/qb!",
            "/qb+!",
            "/qr",
            "/qf",
            "/quiet",
            "/passive",
        ):
            with self.subTest(argument=argument):
                command = f'msiexec.exe /x "{{00000000-0000-0000-0000-000000000000}}" {argument}'
                with patch(
                    "src.program_uninstaller.ProgramUninstaller.split_command",
                    return_value=[
                        "msiexec.exe",
                        "/x",
                        "{00000000-0000-0000-0000-000000000000}",
                        argument,
                    ],
                ):
                    with self.assertRaises(ValueError):
                        ProgramUninstaller.prepare_arguments(command)


if __name__ == "__main__":
    unittest.main()
