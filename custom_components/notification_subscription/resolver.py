"""Pure logic: who receives a notification and which option values apply."""

from __future__ import annotations

from typing import Any

from .const import SUBSCRIBER_DEVICE, SUBSCRIBER_PERSON
from .params import PARAM_BY_KEY, is_empty
from .profiles import defaults, supports


def resolve_recipients(
    category_id: str,
    devices: dict[str, dict[str, Any]],
    subscriptions: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Enabled notification devices that are subscribed (directly or via their person)."""
    persons: set[str] = set()
    standalone: set[str] = set()
    for sub in subscriptions.values():
        if sub["category_id"] != category_id or not sub["enabled"]:
            continue
        if sub["subscriber_type"] == SUBSCRIBER_PERSON:
            persons.add(sub["subscriber_id"])
        elif sub["subscriber_type"] == SUBSCRIBER_DEVICE:
            standalone.add(sub["subscriber_id"])
    result = []
    for device in devices.values():
        if not device["enabled"]:
            continue
        owner = device.get("person_id")
        if (owner and owner in persons) or (not owner and device["id"] in standalone):
            result.append(device)
    return result


def merge_params(*layers: dict[str, Any]) -> dict[str, Any]:
    """Later layers win. Empty values never override."""
    merged: dict[str, Any] = {}
    for layer in layers:
        for key, value in layer.items():
            if not is_empty(value):
                merged[key] = value
    return merged


def effective_params(
    profile: dict[str, Any],
    category_overrides: dict[str, Any],
    call_params: dict[str, Any],
    notification_profile_id: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Device profile default < category < notification profile < call.

    The notification profile layer is the device profile's own implementation of it (may be empty).
    Returns the values the device supports and the asked-for options it does not support.
    """
    implementation = profile.get("notification_profiles", {}).get(notification_profile_id, {}) if notification_profile_id else {}
    merged = merge_params(defaults(profile), category_overrides, implementation, call_params)
    effective = {k: v for k, v in merged.items() if supports(profile, k)}
    asked = set(category_overrides) | set(call_params)
    ignored = sorted(
        key
        for key in asked
        if key in PARAM_BY_KEY and key not in effective and not is_empty(merged.get(key)) and merged.get(key) is not False
    )
    return effective, ignored
