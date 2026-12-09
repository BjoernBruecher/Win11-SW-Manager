"""Read installed Windows Plug and Play driver records."""

import base64
import json
import re
import subprocess
from typing import Any, Dict, List

from .trusted_executables import get_powershell_path


_DRIVER_QUERY: str = r"""
$ErrorActionPreference = 'Stop'
$drivers = @(Get-CimInstance -ClassName Win32_PnPSignedDriver | ForEach-Object {
    [PSCustomObject]@{
        DeviceName = $_.DeviceName
        DriverVersion = $_.DriverVersion
        DriverProviderName = $_.DriverProviderName
        DriverDate = if ($_.DriverDate) { $_.DriverDate.ToString('yyyyMMdd') } else { '' }
        InfName = $_.InfName
        DeviceID = $_.DeviceID
    }
})
$json = ConvertTo-Json -InputObject $drivers -Depth 2 -Compress
[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($json))
"""
_VENDOR_SUPPORT: Dict[str, tuple[str, str]] = {
    "microsoft surface": (
        "Surface",
        "https://learn.microsoft.com/en-us/surface/manage-surface-driver-and-firmware-updates"
    ),
    "surface": (
        "Surface",
        "https://learn.microsoft.com/en-us/surface/manage-surface-driver-and-firmware-updates"
    ),
    "dolby": (
        "Dolby",
        "https://www.dolby.com/technologies/dolby-atmos/"
    ),
    "crowdstrike": (
        "CrowdStrike",
        "https://supportportal.crowdstrike.com/"
    ),
    "fingerprint cards": (
        "Fingerprint Cards",
        "https://www.fpc.com/"
    ),
    "palo alto networks": (
        "Palo Alto Networks",
        "https://support.paloaltonetworks.com/"
    ),
    "paloaltonetworks": (
        "Palo Alto Networks",
        "https://support.paloaltonetworks.com/"
    ),
    "intel": (
        "Intel",
        "https://www.intel.com/content/www/us/en/support/detect.html"
    ),
    "nvidia": (
        "NVIDIA",
        "https://www.nvidia.com/Download/index.aspx?lang=en-us"
    ),
    "advanced micro devices": (
        "AMD",
        "https://www.amd.com/en/support/download/drivers.html"
    ),
    "amd": (
        "AMD",
        "https://www.amd.com/en/support/download/drivers.html"
    ),
    "microsoft": (
        "Microsoft",
        "https://www.catalog.update.microsoft.com/Home.aspx"
    ),
    "realtek": (
        "Realtek",
        "https://www.realtek.com/Download/Index"
    ),
    "hp": (
        "HP",
        "https://support.hp.com/us-en/drivers"
    ),
    "hewlett packard": (
        "HP",
        "https://support.hp.com/us-en/drivers"
    ),
    "asus": (
        "ASUS",
        "https://www.asus.com/support/download-center/"
    ),
    "asustek": (
        "ASUS",
        "https://www.asus.com/support/download-center/"
    ),
    "dell": (
        "Dell",
        "https://www.dell.com/support/home/en-us?app=drivers"
    ),
    "cisco": (
        "Cisco",
        "https://software.cisco.com/download/home"
    ),
    "lenovo": (
        "Lenovo",
        "https://support.lenovo.com/us/en"
    ),
    "sierra wireless": (
        "Sierra Wireless",
        "https://www.sierrawireless.com/support/"
    ),
    "synaptics": (
        "Synaptics",
        "https://www.synaptics.com/products/displaylink-graphics/downloads"
    ),
    "elan": (
        "ELAN",
        "https://www.emc.com.tw/eng/download.aspx"
    ),
    "wacom": (
        "Wacom",
        "https://www.wacom.com/en-us/support/product-support/drivers"
    )
}


class DriverRepository:
    """Provide device-driver records and safe package-removal commands."""

    @staticmethod
    def load_drivers() -> List[Dict[str, Any]]:
        """Return PnP driver records sorted by device name."""
        powershell = get_powershell_path()
        if powershell is None:
            raise RuntimeError("Trusted PowerShell executable was not found.")
        encoded_query: str = base64.b64encode(
            _DRIVER_QUERY.encode("utf-16le")
        ).decode("ascii")
        result = subprocess.run(
            [
                str(powershell),
                "-NoProfile",
                "-NonInteractive",
                "-EncodedCommand",
                encoded_query
            ],
            capture_output=True,
            check=False,
            encoding="ascii",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            timeout=60
        )
        if result.returncode != 0:
            raise RuntimeError(
                result.stderr.strip() or "Windows driver inventory failed."
            )

        try:
            output = base64.b64decode(result.stdout.strip(), validate=True)
            records = json.loads(output.decode("utf-8"))
        except (ValueError, UnicodeError) as error:
            raise RuntimeError(
                "Windows returned invalid driver inventory data."
            ) from error
        if not isinstance(records, list):
            raise RuntimeError("Windows returned an invalid driver inventory.")

        drivers: List[Dict[str, Any]] = []
        for record in records:
            if not isinstance(record, dict):
                raise RuntimeError("Windows returned an invalid driver entry.")
            name = record.get("DeviceName")
            if not isinstance(name, str) or not name.strip():
                continue
            inf_name = record.get("InfName")
            inf = inf_name if isinstance(inf_name, str) else ""
            provider = record.get("DriverProviderName") or ""
            provider_key = re.sub(
                r"[^a-z0-9]+", " ", str(provider).casefold()
            ).strip()
            name_key = re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()
            search_key = f"{provider_key} {name_key}"
            vendor, support_url = next(
                (
                    vendor_details
                    for provider_name, vendor_details
                    in _VENDOR_SUPPORT.items()
                    if f" {provider_name} " in f" {search_key} "
                ),
                ("", "")
            )
            uninstall = (
                f"pnputil.exe /delete-driver {inf}"
                if re.fullmatch(r"oem\d+\.inf", inf, re.IGNORECASE)
                else ""
            )
            drivers.append({
                "name": name,
                "version": record.get("DriverVersion") or "",
                "publisher": provider,
                "install_date": record.get("DriverDate") or "",
                "estimated_size": inf,
                "update_status": record.get("DeviceID") or "",
                "inf_name": inf,
                "update_vendor": vendor,
                "update_url": support_url,
                "uninstall_string": uninstall,
                "driver": True
            })
        return sorted(
            drivers, key=lambda driver: driver["name"].casefold()
        )
