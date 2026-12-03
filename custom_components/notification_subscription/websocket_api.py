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

from . import params, profiles
from .const import DOMAIN, SUBSCRIBER_DEVICE, SUBSCRIBER_PERSON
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


def _visibility(hass: HomeAssistant, manager: NotificationManager) -> dict[str, dict[str, Any]]:
    """Entity id and hidden flag of each subscription toggle (the admin's way to pre-set/lock subscriptions)."""
    ent_reg = er.async_get(hass)
    out = {}
    for key in manager.store.subscriptions:
        entity_id = ent_reg.async_get_entity_id("switch", DOMAIN, f"sub_{key}")
        entry = ent_reg.async_get(entity_id) if entity_id else None
        out[key] = {"entity_id": entity_id, "hidden": bool(entry and entry.hidden_by)}
    return out


def _state(hass: HomeAssistant, manager: NotificationManager) -> dict[str, Any]:
    store = manager.store
    person_names = {p["id"]: p["name"] for p in _persons(hass)}
    visibility = _visibility(hass, manager)
    return {
        "settings": store.settings,
        "profiles": list(store.profiles.values()),
        "categories": list(store.categories.values()),
        "devices": list(store.devices.values()),
        "subscribers": [
            {
                **s,
                "name": person_names.get(s["id"], s["id"])
                if s["type"] == SUBSCRIBER_PERSON
                else store.devices[s["id"]]["name"],
            }
            for s in store.subscribers()
        ],
        "subscriptions": [{"key": key, **sub, **visibility[key]} for key, sub in store.subscriptions.items()],
        "active": list(store.active.values()),
        "history": list(reversed(store.history[-100:])),
        "meta": {
            "params": params.meta(),
            "profile_types": profiles.meta(),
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
        vol.Required("type"): T + "bulk_subscription",
        vol.Required("enabled"): bool,
        vol.Optional("category_id"): str,
        vol.Optional("subscriber_type"): vol.In([SUBSCRIBER_PERSON, SUBSCRIBER_DEVICE]),
        vol.Optional("subscriber_id"): str,
    }
)
async def ws_bulk_subscription(hass, manager, msg):
    """Pre-set many subscriptions at once; filter by category and/or subscriber (none = all)."""
    for sub in manager.store.subscriptions.values():
        if _matches(sub, msg):
            sub["enabled"] = msg["enabled"]
    manager.store.schedule_save()
    manager.async_changed()
    return {}


@_command(
    {
        vol.Required("type"): T + "set_visibility",
        vol.Required("hidden"): bool,
        vol.Optional("category_id"): str,
        vol.Optional("subscriber_type"): vol.In([SUBSCRIBER_PERSON, SUBSCRIBER_DEVICE]),
        vol.Optional("subscriber_id"): str,
    }
)
async def ws_set_visibility(hass, manager, msg):
    """Hide/show subscription toggles. Hidden toggles keep working but vanish from generated dashboards."""
    ent_reg = er.async_get(hass)
    hider = er.RegistryEntryHider.INTEGRATION if msg["hidden"] else None
    for key, sub in manager.store.subscriptions.items():
        if not _matches(sub, msg):
            continue
        entity_id = ent_reg.async_get_entity_id("switch", DOMAIN, f"sub_{key}")
        if entity_id:
            ent_reg.async_update_entity(entity_id, hidden_by=hider)
    return {}


def _matches(sub: dict[str, Any], msg: dict[str, Any]) -> bool:
    return all(
        msg.get(field) in (None, sub[sub_field])
        for field, sub_field in (
            ("category_id", "category_id"),
            ("subscriber_type", "subscriber_type"),
            ("subscriber_id", "subscriber_id"),
        )
    )


@_command({vol.Required("type"): T + "clear", vol.Required("category_id"): str})
async def ws_clear(hass, manager, msg):
    if msg["category_id"] not in manager.store.categories:
        raise ValueError("unknown category")
    return {"cleared": await manager.async_clear({msg["category_id"]})}


@_command(
    {
        vol.Required("type"): T + "test",
        vol.Required("category_id"): str,
        vol.Required("message"): str,
        vol.Optional("params", default={}): dict,
    }
)
async def ws_test(hass, manager, msg):
    try:
        record = await manager.async_send(msg["category_id"], msg["message"], msg["params"])
    except Exception as err:  # surface service validation errors to the panel
        raise ValueError(str(err)) from err
    return {"deliveries": record["deliveries"]}


@_command({vol.Required("type"): T + "update_settings", vol.Required("settings"): dict})
async def ws_update_settings(hass, manager, msg):
    manager.store.update_settings(msg["settings"])
    return manager.store.settings


def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (
        ws_get_state, ws_upsert, ws_delete, ws_set_subscription, ws_bulk_subscription,
        ws_set_visibility, ws_clear, ws_test, ws_update_settings,
    ):
        websocket_api.async_register_command(hass, command)
