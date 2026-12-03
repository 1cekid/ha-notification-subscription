"""Pure logic: who receives a notification and which parameters apply."""

from __future__ import annotations

from typing import Any

from .const import SUBSCRIBER_DEVICE, SUBSCRIBER_PERSON
from .params import PARAM_BY_KEY, is_empty
from .profiles import ProfileType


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


def merge_params(
    profile_defaults: dict[str, Any],
    category_overrides: dict[str, Any],
    call_params: dict[str, Any],
) -> dict[str, Any]:
    """Profile < Category < Call. Empty values never override."""
    merged: dict[str, Any] = {}
    for layer in (profile_defaults, category_overrides, call_params):
        for key, value in layer.items():
            if not is_empty(value):
                merged[key] = value
    return merged


def unsupported_params(
    ptype: ProfileType,
    merged: dict[str, Any],
    category_overrides: dict[str, Any],
    call_params: dict[str, Any],
) -> list[str]:
    """Parameters the caller/category asked for (truthy) that this device type cannot do."""
    asked = set(category_overrides) | set(call_params)
    return sorted(
        key
        for key in asked
        if key in PARAM_BY_KEY and key not in ptype.supported and merged.get(key)
    )
