"""Versioned migrations of the stored data, run once by Home Assistant's Store.

Each step takes the data of one version and returns the data of the next. Only steps from the
last released version are kept; older steps are removed (see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def migrate_4_to_5(data: dict[str, Any]) -> dict[str, Any]:
    """The shipped "LG TV" profile is now the generic "Basic" without images (unless renamed)."""
    profile = data.get("profiles", {}).get("lg_tv")
    if isinstance(profile, dict) and profile.get("name") == "LG TV":
        profile["name"] = "Basic"
        image = profile.get("options", {}).get("image")
        if isinstance(image, dict):
            image.update(enabled=False, field="data.image", default=None)
    return data


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    4: migrate_4_to_5,
}


def migrate(version: int, data: dict[str, Any]) -> dict[str, Any]:
    """Run every step from the stored version to the current one."""
    while version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version += 1
    return data
