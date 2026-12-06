"""Versioned migrations of the stored data, run once by Home Assistant's Store.

Each step takes the data of one version and returns the data of the next. Only steps from the
last released version are kept; older steps are removed (see CLAUDE.md).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from .params import PARAM_BY_KEY
from .profiles import CRITICAL, IOS_ONLY, android_critical, ios_critical, seed_notification_profiles

_LOGGER = logging.getLogger(__name__)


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
    _drop_category_notification_profiles(data)
    _actions_to_option(data)
    return data


def _actions_to_option(data: dict[str, Any]) -> None:
    """Action buttons are an option of the catalog: the profile switch becomes the option's switch,
    a notification profile's actions go to its implementation on every profile that supports them."""
    profiles = data.get("profiles", {})
    for pid, profile in profiles.items():
        support = profile.pop("actions", pid in ("android", "ios"))
        options = profile.setdefault("options", {})
        if not isinstance(options.get("actions"), dict):
            options["actions"] = {"enabled": bool(support), "field": "data.actions", "default": None}
    for np_id, np in data.get("notification_profiles", {}).items():
        actions = np.pop("actions", None) or []
        if not actions:
            continue
        for profile in profiles.values():
            if profile["options"]["actions"].get("enabled"):
                impl = profile.setdefault("notification_profiles", {}).setdefault(np_id, {})
                impl["actions"] = list(dict.fromkeys([*(impl.get("actions") or []), *actions]))


def _drop_category_notification_profiles(data: dict[str, Any]) -> None:
    """Notification profiles are chosen per call only; categories lose their default."""
    nps = data.get("notification_profiles", {})
    for cat in data.get("categories", {}).values():
        cat.pop("notification_profile_ids", None)  # interim builds of 0.5
        if np_id := cat.pop("notification_profile_id", None):
            _LOGGER.warning(
                "Category '%s' no longer has the default notification profile '%s'; name it in the send calls instead",
                cat.get("name", "?"), (nps.get(np_id) or {}).get("name", np_id),
            )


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
        for key in IOS_ONLY:  # new options; kept as they are when the step is repeated
            options.setdefault(key, {"enabled": True, "field": PARAM_BY_KEY[key].field, "default": None})
        ios.setdefault("notification_profiles", {}).setdefault(CRITICAL, ios_critical())


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    4: migrate_4_to_5,
    # Interim builds of 0.5 stored versions 5 and 6 before every part of the step existed; it is safe to repeat.
    5: migrate_4_to_5,
    6: migrate_4_to_5,
}


def migrate(version: int, data: dict[str, Any]) -> dict[str, Any]:
    """Run every step from the stored version to the current one."""
    while version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version += 1
    return data
