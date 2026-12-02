"""Pure data helpers used by the software-manager view."""

import math
from datetime import datetime
from tkinter import ttk
from typing import Any, Dict, List, Optional, Set, Union


SortValue = Union[float, datetime, str]


def program_sort_value(
    program: Dict[str, Any], column: str
) -> Optional[SortValue]:
    """Return a type-aware sort value, or None for missing metadata."""
    if column == "update_status":
        status = program.get("update_status")
        return (
            {"latest": "1", "update": "2"}.get(str(status))
            if status is not None
            else None
        )
    value = program.get(column)
    if value is None or value == "":
        return None
    if column == "estimated_size":
        try:
            size = float(value)
        except (TypeError, ValueError):
            return None
        return size if math.isfinite(size) else None
    if column == "install_date":
        try:
            return datetime.strptime(str(value), "%Y%m%d")
        except ValueError:
            return None
    text = str(value).strip().casefold()
    return text or None


def update_program_stats(
    programs: List[Dict[str, Any]],
    filtered: List[Dict[str, Any]],
    summary_values: Dict[str, ttk.Label],
) -> None:
    """Refresh installed, visible, and publisher summary counters."""
    publishers: Set[str] = {
        str(program.get("publisher", "")).strip().casefold()
        for program in programs
        if str(program.get("publisher", "")).strip()
    }
    summary_values["installed"].config(text=str(len(programs)))
    summary_values["visible"].config(text=str(len(filtered)))
    summary_values["publishers"].config(text=str(len(publishers)))
