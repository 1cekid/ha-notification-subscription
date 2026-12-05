"""Versioned migrations of the stored data, run once by Home Assistant's Store.

Each step takes the data of one version and returns the data of the next. Version 1 was used
by 0.1 and 0.2, so the 1 -> 2 step handles both formats.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .params import sanitize
from .profiles import CRITICAL, seed_ios, seed_notification_profiles, seed_profiles


def _is_on(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "on", "yes", "1")
    return bool(value)


def _profile_1_to_2(profile: dict[str, Any]) -> dict[str, Any]:
    if "options" not in profile:  # 0.1: type-based profile
        seeded = seed_profiles().get(profile.get("type"), seed_profiles()["android"])
        name = "Android" if profile.get("type") == "android" else profile.get("name", seeded["name"])
        profile = {**seeded, "id": profile["id"], "name": name}
    presets = profile.pop("presets", None)
    if presets is not None:  # 0.2: the 'critical' preset implements the notification profile
        critical = sanitize(presets.get(CRITICAL))
        profile["notification_profiles"] = {CRITICAL: critical} if critical else {}
    profile.setdefault("notification_profiles", {})
    profile["options"].pop(CRITICAL, None)
    profile.pop("type", None)
    return profile


def migrate_1_to_2(data: dict[str, Any]) -> dict[str, Any]:
    """0.1/0.2 -> 0.3: generic profiles; 'critical' option and presets become notification profiles."""
    data["profiles"] = {pid: _profile_1_to_2(p) for pid, p in data.get("profiles", {}).items()}
    data.setdefault("notification_profiles", seed_notification_profiles())
    for cat in data.get("categories", {}).values():
        critical = _is_on((cat.get("overrides") or {}).pop(CRITICAL, None))
        cat.setdefault("notification_profile_id", CRITICAL if critical else None)
    return data


def migrate_2_to_3(data: dict[str, Any]) -> dict[str, Any]:
    """0.4 -> 0.5: action buttons. The shipped Android profile supports them; categories have none."""
    for pid, profile in data.get("profiles", {}).items():
        profile.setdefault("actions", pid == "android")
    for cat in data.get("categories", {}).values():
        cat.setdefault("actions", [])
    data.setdefault("actions", {})
    return data


def migrate_3_to_4(data: dict[str, Any]) -> dict[str, Any]:
    """0.5: ship an iOS device profile (unless one with that id exists)."""
    data.setdefault("profiles", {}).setdefault("ios", seed_ios())
    return data


def migrate_4_to_5(data: dict[str, Any]) -> dict[str, Any]:
    """0.5: the shipped "LG TV" profile is now the generic "Basic" (unless renamed)."""
    profile = data.get("profiles", {}).get("lg_tv")
    if isinstance(profile, dict) and profile.get("name") == "LG TV":
        profile["name"] = "Basic"
    return data


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    1: migrate_1_to_2,
    2: migrate_2_to_3,
    3: migrate_3_to_4,
    4: migrate_4_to_5,
}


def migrate(version: int, data: dict[str, Any]) -> dict[str, Any]:
    """Run every step from the stored version to the current one."""
    while version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version += 1
    return data
