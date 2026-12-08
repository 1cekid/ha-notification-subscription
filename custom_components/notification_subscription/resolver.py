"""Pure logic: who receives a notification and which option values apply."""

from __future__ import annotations

from typing import Any

from .const import SUBSCRIBER_DEVICE, SUBSCRIBER_PERSON
from .params import COMBINED_KEYS, PARAM_BY_KEY, is_empty
from .profiles import MAX_BUTTONS, defaults, supports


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
    """Later layers win; list options (actions) are combined without duplicates. Empty values never override."""
    merged: dict[str, Any] = {}
    for layer in layers:
        for key, value in layer.items():
            if is_empty(value):
                continue
            merged[key] = list(dict.fromkeys([*merged.get(key, []), *value])) if key in COMBINED_KEYS else value
    return merged


def effective_params(
    profile: dict[str, Any],
    category_overrides: dict[str, Any],
    call_params: dict[str, Any],
    notification_profile_ids: list[str] | None = None,
    replace_actions: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Device profile default < category < notification profiles (in the given order) < call.

    The notification profile layers are the device profile's own implementations of them (may be empty).
    With replace_actions, only the call's action buttons are used (none if it has none).
    Returns the values the device supports and the asked-for options it does not support.
    """
    implementations = profile.get("notification_profiles", {})
    layers = [implementations.get(np_id, {}) for np_id in notification_profile_ids or []]
    category = {k: v for k, v in category_overrides.items() if k != "actions"}  # categories add no buttons
    merged = merge_params(defaults(profile), category, *layers, call_params)
    if replace_actions:  # only the call's buttons, none if it has none
        merged.pop("actions", None)
        if call_params.get("actions"):
            merged["actions"] = list(call_params["actions"])
    effective = {k: v for k, v in merged.items() if supports(profile, k)}
    asked = set(category) | set(call_params)
    ignored = sorted(
        key
        for key in asked
        if key in PARAM_BY_KEY and key not in effective and not is_empty(merged.get(key)) and merged.get(key) is not False
    )
    return effective, ignored


def may_see(device: dict[str, Any], action: dict[str, Any]) -> bool:
    """An action limited to persons/standalone devices is shown only to their devices."""
    audience = action.get("visible_to") or []
    if not audience:
        return True
    owner = device.get("person_id")
    return owner in audience if owner else device["id"] in audience


def select_buttons(
    device: dict[str, Any], actions: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Buttons for one device, in the given order: (shown, not allowed, over the limit)."""
    allowed = [a for a in actions if may_see(device, a)]
    hidden = [a for a in actions if a not in allowed]
    return allowed[:MAX_BUTTONS], hidden, allowed[MAX_BUTTONS:]
