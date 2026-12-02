"""Check GitHub for newer application releases."""

import json
import re
from typing import Dict, Tuple, cast
from urllib.request import Request, urlopen


LATEST_RELEASE_API_URL = (
    "https://api.github.com/repos/BjoernBruecher/"
    "Win11-SW-Manager/releases/latest"
)
_RELEASE_TAG_PATTERN = re.compile(r"^v?(\d+(?:\.\d+){2,3})$")


class ReleaseCheckError(RuntimeError):
    """Raised when the latest GitHub release cannot be checked."""


def get_latest_release_version() -> str:
    """Fetch the tag of the latest published GitHub release."""
    request = Request(
        LATEST_RELEASE_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Win11-SW-Manager",
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            release: object = json.loads(response.read().decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ReleaseCheckError(str(error)) from error

    if not isinstance(release, dict):
        raise ReleaseCheckError("GitHub returned an invalid release response.")
    release_data: Dict[str, object] = cast(Dict[str, object], release)
    tag: object = release_data.get("tag_name")
    if not isinstance(tag, str) or not _RELEASE_TAG_PATTERN.fullmatch(tag):
        raise ReleaseCheckError(
            "GitHub returned a release tag with an unsupported version."
        )
    return tag[1:] if tag.startswith("v") else tag


def is_newer_version(latest: str, current: str) -> bool:
    """Compare numeric three- or four-part application versions."""
    latest_parts = _parse_version(latest)
    current_parts = _parse_version(current)
    width = max(len(latest_parts), len(current_parts))
    return latest_parts + (0,) * (width - len(latest_parts)) > (
        current_parts + (0,) * (width - len(current_parts))
    )


def _parse_version(version: str) -> Tuple[int, ...]:
    match = _RELEASE_TAG_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError(f"Unsupported application version: {version}")
    return tuple(int(part) for part in match.group(1).split("."))
