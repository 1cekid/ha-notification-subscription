"""Versioned migrations of the stored data, run once by Home Assistant's Store.

Each step takes the data of one version and returns the data of the next. Only steps from the
last released version are kept; older steps are removed (see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .params import PARAM_BY_KEY
from .profiles import CRITICAL, IOS_ONLY, android_critical, ios_critical, seed_notification_profiles


def migrate_4_to_5(data: dict[str, Any]) -> dict[str, Any]:
    """"LG TV" becomes the generic "Basic" without images (unless renamed); "Critical" is restored."""
    profile = data.get("profiles", {}).get("lg_tv")
    if isinstance(profile, dict) and profile.get("name") == "LG TV":
        profile["name"] = "Basic"
        image = profile.get("options", {}).get("image")
        if isinstance(image, dict):
            image.update(enabled=False, field="data.image", default=None)
    _restore_critical(data)
    _timeout_to_auto_clear(data)
    _actions_to_notification_profiles(data)
    for cat in data.get("categories", {}).values():  # several default notification profiles
        np_id = cat.pop("notification_profile_id", None)
        cat.setdefault("notification_profile_ids", [np_id] if np_id else [])
    return data


def _actions_to_notification_profiles(data: dict[str, Any]) -> None:
    """Actions moved from categories to notification profiles.

    A category's actions go to its notification profile, if that has none yet; otherwise they are dropped.
    """
    nps = data.setdefault("notification_profiles", {})
    for np in nps.values():
        np.setdefault("actions", [])
    for cat in data.get("categories", {}).values():
        actions = cat.pop("actions", None) or []
        np = nps.get(cat.get("notification_profile_id") or "")
        if actions and np is not None and not np["actions"]:
            np["actions"] = list(actions)


def _timeout_to_auto_clear(data: dict[str, Any]) -> None:
    """The device timeout option is now the device implementation of auto clear."""
    bags = [cat.setdefault("overrides", {}) for cat in data.get("categories", {}).values()]
    for profile in data.get("profiles", {}).values():
        options = profile.get("options", {})
        timeout = options.pop("timeout", None)
        auto_clear = options.get("auto_clear")
        if timeout and timeout.get("enabled") and not (auto_clear and auto_clear.get("enabled")):
            options["auto_clear"] = {"enabled": True, "field": timeout.get("field") or "data.timeout", "default": timeout.get("default")}
    for bag in bags:
        if "timeout" in bag:
            bag.setdefault("auto_clear", bag.pop("timeout"))


def _restore_critical(data: dict[str, Any]) -> None:
    """Bring back the notification profile "Critical" and its Android and iOS implementations."""
    data.setdefault("notification_profiles", {}).setdefault(CRITICAL, seed_notification_profiles()[CRITICAL])
    profiles = data.get("profiles", {})
    if isinstance(android := profiles.get("android"), dict):
        android.setdefault("notification_profiles", {}).setdefault(CRITICAL, android_critical())
    if isinstance(ios := profiles.get("ios"), dict):
        options = ios.setdefault("options", {})
        for key in IOS_ONLY:
            options[key] = {"enabled": True, "field": PARAM_BY_KEY[key].field, "default": None}
        ios.setdefault("notification_profiles", {}).setdefault(CRITICAL, ios_critical())


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    4: migrate_4_to_5,
}


def migrate(version: int, data: dict[str, Any]) -> dict[str, Any]:
    """Run every step from the stored version to the current one."""
    while version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version += 1
    return data
