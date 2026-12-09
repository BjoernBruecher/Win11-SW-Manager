"""Tests for Windows device-driver inventory loading."""

import base64
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from src.driver_repository import DriverRepository


class DriverRepositoryTests(unittest.TestCase):
    """Verify PowerShell results are validated and mapped for the GUI."""

    def setUp(self) -> None:
        """Provide a trusted PowerShell path for inventory tests."""
        patcher = patch(
            "src.driver_repository.get_powershell_path",
            return_value=Path(
                r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
            ),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch("src.driver_repository.subprocess.run")
    def test_loads_and_sorts_driver_records(self, run: Mock) -> None:
        """Sort records and permit removal only for OEM INF packages."""
        records = [
            {
                "DeviceName": "Zeta device",
                "DriverVersion": "1.2",
                "DriverProviderName": "Intel Corporation",
                "DriverDate": "20240101",
                "InfName": "oem8.inf",
                "DeviceID": "USB\\ZETA"
            },
            {
                "DeviceName": "Alpha device",
                "DriverVersion": "3.4",
                "DriverProviderName": "Other",
                "DriverDate": "20240202",
                "InfName": "machine.inf",
                "DeviceID": "PCI\\ALPHA"
            }
        ]
        encoded = base64.b64encode(
            json.dumps(records).encode("utf-8")
        ).decode("ascii")
        run.return_value = Mock(returncode=0, stdout=encoded, stderr="")

        drivers = DriverRepository.load_drivers()

        self.assertEqual(
            [driver["name"] for driver in drivers],
            ["Alpha device", "Zeta device"]
        )
        self.assertEqual(drivers[0]["uninstall_string"], "")
        self.assertEqual(
            drivers[1]["uninstall_string"],
            "pnputil.exe /delete-driver oem8.inf"
        )
        self.assertEqual(drivers[1]["update_vendor"], "Intel")
        self.assertEqual(
            drivers[1]["update_url"],
            "https://www.intel.com/content/www/us/en/support/detect.html"
        )
        self.assertEqual(drivers[1]["install_date"], "20240101")
        self.assertIn("-EncodedCommand", run.call_args.args[0])
        self.assertEqual(
            run.call_args.kwargs["creationflags"],
            getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

    @patch("src.driver_repository.subprocess.run")
    def test_reports_driver_query_failure(self, run: Mock) -> None:
        """Surface PowerShell query errors to the controller."""
        run.return_value = Mock(
            returncode=1, stdout="", stderr="CIM query failed"
        )

        with self.assertRaisesRegex(RuntimeError, "CIM query failed"):
            DriverRepository.load_drivers()

    @patch("src.driver_repository.subprocess.run")
    def test_maps_microsoft_and_realtek_support_pages(
        self, run: Mock
    ) -> None:
        """Associate Microsoft and Realtek drivers with official pages."""
        records = [
            {
                "DeviceName": "Microsoft device",
                "DriverProviderName": "Microsoft",
                "InfName": "machine.inf"
            },
            {
                "DeviceName": "Realtek device",
                "DriverProviderName": "Realtek Semiconductor Corp.",
                "InfName": "oem8.inf"
            }
        ]
        encoded = base64.b64encode(
            json.dumps(records).encode("utf-8")
        ).decode("ascii")
        run.return_value = Mock(returncode=0, stdout=encoded, stderr="")

        drivers = DriverRepository.load_drivers()
        support_pages = {
            driver["update_vendor"]: driver["update_url"]
            for driver in drivers
        }

        self.assertEqual(
            support_pages["Microsoft"],
            "https://www.catalog.update.microsoft.com/Home.aspx"
        )
        self.assertEqual(
            support_pages["Realtek"],
            "https://www.realtek.com/Download/Index"
        )

    @patch("src.driver_repository.subprocess.run")
    def test_maps_hp_asus_dell_and_cisco_support_pages(
        self, run: Mock
    ) -> None:
        """Associate requested manufacturers with their official pages."""
        providers = (
            ("HP device", "Hewlett-Packard"),
            ("ASUS device", "ASUSTeK COMPUTER INC."),
            ("Dell device", "Dell Inc."),
            ("Cisco device", "Cisco Systems, Inc.")
        )
        records = [
            {"DeviceName": name, "DriverProviderName": provider}
            for name, provider in providers
        ]
        encoded = base64.b64encode(
            json.dumps(records).encode("utf-8")
        ).decode("ascii")
        run.return_value = Mock(returncode=0, stdout=encoded, stderr="")

        drivers = DriverRepository.load_drivers()
        support_pages = {
            driver["update_vendor"]: driver["update_url"]
            for driver in drivers
        }

        self.assertEqual(
            support_pages["HP"], "https://support.hp.com/us-en/drivers"
        )
        self.assertEqual(
            support_pages["ASUS"],
            "https://www.asus.com/support/download-center/"
        )
        self.assertEqual(
            support_pages["Dell"],
            "https://www.dell.com/support/home/en-us?app=drivers"
        )
        self.assertEqual(
            support_pages["Cisco"],
            "https://software.cisco.com/download/home"
        )

    @patch("src.driver_repository.subprocess.run")
    def test_maps_lenovo_sierra_synaptics_elan_and_wacom_pages(
        self, run: Mock
    ) -> None:
        """Associate requested providers with their official support pages."""
        providers = (
            ("Lenovo device", "Lenovo"),
            ("Sierra device", "Sierra Wireless, Inc."),
            ("Synaptics device", "Synaptics, Inc."),
            ("ELAN device", "ELAN Microelectronics Corp."),
            ("Wacom device", "Wacom Co., Ltd.")
        )
        records = [
            {"DeviceName": name, "DriverProviderName": provider}
            for name, provider in providers
        ]
        encoded = base64.b64encode(
            json.dumps(records).encode("utf-8")
        ).decode("ascii")
        run.return_value = Mock(returncode=0, stdout=encoded, stderr="")

        drivers = DriverRepository.load_drivers()
        support_pages = {
            driver["update_vendor"]: driver["update_url"]
            for driver in drivers
        }

        self.assertEqual(
            support_pages["Lenovo"], "https://support.lenovo.com/us/en"
        )
        self.assertEqual(
            support_pages["Sierra Wireless"],
            "https://www.sierrawireless.com/support/"
        )
        self.assertEqual(
            support_pages["Synaptics"],
            "https://www.synaptics.com/products/displaylink-graphics/downloads"
        )
        self.assertEqual(
            support_pages["ELAN"],
            "https://www.emc.com.tw/eng/download.aspx"
        )
        self.assertEqual(
            support_pages["Wacom"],
            "https://www.wacom.com/en-us/support/product-support/drivers"
        )

    @patch("src.driver_repository.subprocess.run")
    def test_maps_surface_dolby_crowdstrike_fpc_and_palo_alto_pages(
        self, run: Mock
    ) -> None:
        """Associate requested providers with their official support pages."""
        providers = (
            ("Surface UEFI", "Microsoft Corporation"),
            ("Dolby Audio", "Dolby Laboratories"),
            ("CrowdStrike Falcon", "CrowdStrike, Inc."),
            ("Fingerprint Sensor", "Fingerprint Cards AB"),
            ("Palo Alto Networks Adapter", "PaloAltoNetworks")
        )
        records = [
            {"DeviceName": name, "DriverProviderName": provider}
            for name, provider in providers
        ]
        encoded = base64.b64encode(
            json.dumps(records).encode("utf-8")
        ).decode("ascii")
        run.return_value = Mock(returncode=0, stdout=encoded, stderr="")

        drivers = DriverRepository.load_drivers()
        support_pages = {
            driver["update_vendor"]: driver["update_url"]
            for driver in drivers
        }

        self.assertEqual(
            support_pages["Surface"],
            "https://learn.microsoft.com/en-us/surface/manage-surface-driver-and-firmware-updates"
        )
        self.assertEqual(
            support_pages["Dolby"], "https://www.dolby.com/technologies/dolby-atmos/"
        )
        self.assertEqual(
            support_pages["CrowdStrike"], "https://supportportal.crowdstrike.com/"
        )
        self.assertEqual(support_pages["Fingerprint Cards"], "https://www.fpc.com/")
        self.assertEqual(
            support_pages["Palo Alto Networks"],
            "https://support.paloaltonetworks.com/"
        )

    @patch("src.driver_repository.subprocess.run")
    def test_rejects_malformed_driver_response(self, run: Mock) -> None:
        """Reject invalid JSON returned by the Windows inventory query."""
        run.return_value = Mock(
            returncode=0,
            stdout=base64.b64encode(b"not-json").decode("ascii"),
            stderr=""
        )

        with self.assertRaisesRegex(RuntimeError, "invalid driver inventory"):
            DriverRepository.load_drivers()


if __name__ == "__main__":
    unittest.main()
