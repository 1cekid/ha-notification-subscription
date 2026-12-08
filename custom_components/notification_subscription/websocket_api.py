"""Websocket API used by the admin panel (admin only)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from . import params
from .const import DOMAIN, SUBSCRIBER_PERSON
from .manager import NotificationManager, get_manager
from .profiles import seed_profiles
from .store import KINDS

T = f"{DOMAIN}/"
DEFAULT_DEVICE_ICON = "mdi:devices"  # placeholder for standalone devices without icon


def _manager(hass: HomeAssistant) -> NotificationManager:
    manager = get_manager(hass)
    if manager is None:
        raise ValueError("Notification Subscription is not set up")
    return manager


def _command(schema: dict[str, Any]) -> Callable:
    """Admin-only async command that reports ValueError as an 'invalid' error."""

    def decorator(func: Callable) -> Callable:
        @websocket_api.require_admin
        @websocket_api.websocket_command(schema)
        @websocket_api.async_response
        async def wrapper(hass: HomeAssistant, connection, msg: dict[str, Any]) -> None:
            try:
                result = await func(hass, _manager(hass), msg)
            except ValueError as err:
                connection.send_error(msg["id"], "invalid", str(err))
            else:
                connection.send_result(msg["id"], result)

        return wrapper

    return decorator


# ---- helpers ---------------------------------------------------------------------------


def _persons(hass: HomeAssistant) -> list[dict[str, Any]]:
    return [
        {"id": s.entity_id, "name": s.name, "device_trackers": s.attributes.get("device_trackers", [])}
        for s in hass.states.async_all("person")
    ]


def _suggestions(hass: HomeAssistant, manager: NotificationManager) -> list[dict[str, Any]]:
    """Companion-app logins, assigned to the person whose device tracker they provide."""
    ent_reg, dev_reg = er.async_get(hass), dr.async_get(hass)
    tracker_owner = {
        tracker: person["id"] for person in _persons(hass) for tracker in person["device_trackers"]
    }
    known = {d["notify_service"] for d in manager.store.devices.values()}
    result = []
    for entry in hass.config_entries.async_entries("mobile_app"):
        name = entry.data.get("device_name") or entry.title
        service = f"mobile_app_{slugify(name)}"
        devices = dr.async_entries_for_config_entry(dev_reg, entry.entry_id)
        person_id = next(
            (
                tracker_owner[e.entity_id]
                for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id)
                if e.entity_id in tracker_owner
            ),
            None,
        )
        result.append(
            {
                "name": name,
                "notify_service": service,
                "ha_device_id": devices[0].id if devices else None,
                "person_id": person_id,
                "os_name": entry.data.get("os_name") or "",
                "service_exists": hass.services.has_service("notify", service),
                "added": service in known,
            }
        )
    return result


def _picture(hass: HomeAssistant, entity_ids: list[str]) -> str | None:
    for entity_id in entity_ids:
        state = hass.states.get(entity_id)
        if state and state.attributes.get("entity_picture"):
            return state.attributes["entity_picture"]
    return None


def _subscriber(hass: HomeAssistant, store, sub: dict[str, Any], person_names: dict[str, str]) -> dict[str, Any]:
    if sub["type"] == SUBSCRIBER_PERSON:
        return {**sub, "name": person_names.get(sub["id"], sub["id"]), "picture": _picture(hass, [sub["id"]])}
    device = store.devices[sub["id"]]
    return {**sub, "name": device["name"], "picture": None, "icon": device.get("icon") or DEFAULT_DEVICE_ICON}


def _state(hass: HomeAssistant, manager: NotificationManager) -> dict[str, Any]:
    store = manager.store
    person_names = {p["id"]: p["name"] for p in _persons(hass)}
    return {
        "settings": store.settings,
        "profiles": list(store.profiles.values()),
        "notification_profiles": list(store.notification_profiles.values()),
        "categories": list(store.categories.values()),
        "devices": list(store.devices.values()),
        "actions": list(store.actions.values()),
        "proxies": list(store.proxies.values()),
        "subscribers": [_subscriber(hass, store, s, person_names) for s in store.subscribers()],
        "subscriptions": [{"key": key, **sub} for key, sub in store.subscriptions.items()],
        "history": list(reversed(store.history[-100:])),
        "meta": {
            "params": params.meta(),
            "field_hint": "title | data.<name> | empty (templates only)",
            "persons": [{"id": p["id"], "name": p["name"]} for p in _persons(hass)],
            "suggestions": _suggestions(hass, manager),
            "shipped_profiles": sorted(seed_profiles()),
            "notify_services": sorted(set(hass.services.async_services().get("notify", {})) - store.proxy_services()),
        },
    }


# ---- commands --------------------------------------------------------------------------


@_command({vol.Required("type"): T + "get_state"})
async def ws_get_state(hass, manager, msg):
    return _state(hass, manager)


@_command({vol.Required("type"): T + "upsert", vol.Required("kind"): vol.In(KINDS), vol.Required("item"): dict})
async def ws_upsert(hass, manager, msg):
    record = manager.store.upsert(msg["kind"], msg["item"])
    manager.async_changed()
    return record


@_command({vol.Required("type"): T + "delete", vol.Required("kind"): vol.In(KINDS), vol.Required("item_id"): str})
async def ws_delete(hass, manager, msg):
    await manager.async_delete(msg["kind"], msg["item_id"])
    return {}


@_command({vol.Required("type"): T + "set_subscription", vol.Required("key"): str, vol.Required("enabled"): bool})
async def ws_set_subscription(hass, manager, msg):
    manager.async_set_subscription(msg["key"], msg["enabled"])
    return {}


@_command(
    {
        vol.Required("type"): T + "test",
        vol.Required("category_id"): str,
        vol.Required("message"): str,
        vol.Optional("params", default={}): dict,
        vol.Optional("device_id"): str,
        vol.Optional("notification_profiles"): [str],
        vol.Optional("replace_actions", default=False): bool,
    }
)
async def ws_test(hass, manager, msg):
    try:
        record = await manager.async_send(
            msg["category_id"],
            msg["message"],
            msg["params"],
            only_device=msg.get("device_id"),
            notification_profiles=msg.get("notification_profiles"),
            replace_actions=msg["replace_actions"],
        )
    except HomeAssistantError as err:  # e.g. unknown category: show it in the panel
        raise ValueError(str(err)) from err
    return {"deliveries": record["deliveries"]}


@_command({vol.Required("type"): T + "reset_profile", vol.Required("profile_id"): str})
async def ws_reset_profile(hass, manager, msg):
    record = manager.store.reset_profile(msg["profile_id"])
    manager.async_changed()
    return record


@_command({vol.Required("type"): T + "update_settings", vol.Required("settings"): dict})
async def ws_update_settings(hass, manager, msg):
    manager.store.update_settings(msg["settings"])
    manager.apply_log_level()
    return manager.store.settings


def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_get_state, ws_upsert, ws_delete, ws_set_subscription,
        ws_test, ws_update_settings, ws_reset_profile,
    ):
        websocket_api.async_register_command(hass, command)
