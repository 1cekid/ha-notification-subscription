"""Websocket API used by the admin panel (admin only)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from . import params
from .const import DOMAIN, SUBSCRIBER_PERSON
from .manager import NotificationManager
from .store import KINDS

T = f"{DOMAIN}/"


def _manager(hass: HomeAssistant) -> NotificationManager:
    manager = hass.data.get(DOMAIN)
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


def _device_picture(hass: HomeAssistant, device: dict[str, Any]) -> str | None:
    """Best effort: an entity picture of the HA device linked to a standalone device.

    The HA device is the one stored on the device, or the device of a notify entity with the
    same name as the notify action. HA devices have no picture of their own.
    """
    ent_reg = er.async_get(hass)
    device_ids = [device.get("ha_device_id")]
    notify_entity = ent_reg.async_get(f"notify.{device['notify_service']}")
    if notify_entity:
        device_ids.append(notify_entity.device_id)
    for device_id in filter(None, device_ids):
        entities = [e.entity_id for e in er.async_entries_for_device(ent_reg, device_id)]
        if picture := _picture(hass, entities):
            return picture
    return None


def _subscriber(hass: HomeAssistant, store, sub: dict[str, Any], person_names: dict[str, str]) -> dict[str, Any]:
    if sub["type"] == SUBSCRIBER_PERSON:
        return {**sub, "name": person_names.get(sub["id"], sub["id"]), "picture": _picture(hass, [sub["id"]])}
    device = store.devices[sub["id"]]
    if device.get("icon"):  # a chosen icon wins over a picture found automatically
        return {**sub, "name": device["name"], "picture": None, "icon": device["icon"]}
    return {**sub, "name": device["name"], "picture": _device_picture(hass, device)}


def _state(hass: HomeAssistant, manager: NotificationManager) -> dict[str, Any]:
    store = manager.store
    person_names = {p["id"]: p["name"] for p in _persons(hass)}
    return {
        "settings": store.settings,
        "profiles": list(store.profiles.values()),
        "notification_profiles": list(store.notification_profiles.values()),
        "categories": list(store.categories.values()),
        "devices": list(store.devices.values()),
        "subscribers": [_subscriber(hass, store, s, person_names) for s in store.subscribers()],
        "subscriptions": [{"key": key, **sub} for key, sub in store.subscriptions.items()],
        "history": list(reversed(store.history[-100:])),
        "meta": {
            "params": params.meta(),
            "field_hint": "title | message:prefix | data.<name>",
            "persons": [{"id": p["id"], "name": p["name"]} for p in _persons(hass)],
            "suggestions": _suggestions(hass, manager),
            "notify_services": sorted(hass.services.async_services().get("notify", {})),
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
    manager.store.delete(msg["kind"], msg["item_id"])
    manager.async_changed()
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
        vol.Optional("notification_profile"): str,
    }
)
async def ws_test(hass, manager, msg):
    try:
        record = await manager.async_send(
            msg["category_id"],
            msg["message"],
            msg["params"],
            only_device=msg.get("device_id"),
            notification_profile=msg.get("notification_profile"),
        )
    except Exception as err:  # surface service validation errors to the panel
        raise ValueError(str(err)) from err
    return {"deliveries": record["deliveries"]}


@_command({vol.Required("type"): T + "update_settings", vol.Required("settings"): dict})
async def ws_update_settings(hass, manager, msg):
    manager.store.update_settings(msg["settings"])
    return manager.store.settings


def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_get_state, ws_upsert, ws_delete, ws_set_subscription,
        ws_test, ws_update_settings,
    ):
        websocket_api.async_register_command(hass, command)
