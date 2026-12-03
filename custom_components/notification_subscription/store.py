"""Persistent storage and CRUD for the data model."""

from __future__ import annotations

import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify

from .const import (
    DEFAULT_SETTINGS,
    LOG_LEVELS,
    MAX_ACTIVE,
    STORAGE_HISTORY_KEY,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUBSCRIBER_DEVICE,
    SUBSCRIBER_PERSON,
    subscription_key,
)
from .params import sanitize
from .profiles import PROFILE_TYPES

KINDS = ("category", "profile", "device")


class NotificationStore:
    """Holds profiles, categories, devices, subscriptions, active messages and history."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._history_store: Store = Store(hass, STORAGE_VERSION, STORAGE_HISTORY_KEY)
        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.profiles: dict[str, dict[str, Any]] = {}
        self.categories: dict[str, dict[str, Any]] = {}
        self.devices: dict[str, dict[str, Any]] = {}
        self.subscriptions: dict[str, dict[str, Any]] = {}
        self.active: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []

    # ---- load / save -------------------------------------------------------------

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data is None:
            self._seed()
        else:
            self.settings = {**DEFAULT_SETTINGS, **data.get("settings", {})}
            self.profiles = data.get("profiles", {})
            self.categories = data.get("categories", {})
            self.devices = data.get("devices", {})
            self.subscriptions = data.get("subscriptions", {})
            self.active = data.get("active", {})
        history = await self._history_store.async_load()
        self.history = (history or {}).get("items", [])

    def _seed(self) -> None:
        for ptype in PROFILE_TYPES.values():
            self.profiles[ptype.key] = {
                "id": ptype.key,
                "name": ptype.name_en,
                "type": ptype.key,
                "defaults": dict(ptype.defaults),
            }
        self.categories["general"] = {
            "id": "general",
            "name": "General",
            "icon": "mdi:bell",
            "overrides": {},
        }

    def _data(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "profiles": self.profiles,
            "categories": self.categories,
            "devices": self.devices,
            "subscriptions": self.subscriptions,
            "active": self.active,
        }

    def schedule_save(self) -> None:
        self._store.async_delay_save(self._data, 1)

    def schedule_history_save(self) -> None:
        self._history_store.async_delay_save(lambda: {"items": self.history}, 5)

    # ---- generic CRUD ------------------------------------------------------------

    def _collection(self, kind: str) -> dict[str, dict[str, Any]]:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        return {"category": self.categories, "profile": self.profiles, "device": self.devices}[kind]

    def upsert(self, kind: str, item: dict[str, Any]) -> dict[str, Any]:
        """Create or update; raises ValueError on invalid input."""
        collection = self._collection(kind)
        name = str(item.get("name", "")).strip()
        if not name:
            raise ValueError("name is required")
        item_id = item.get("id")
        existing = collection.get(item_id) if item_id else None
        if item_id and existing is None:
            raise ValueError(f"unknown {kind} {item_id!r}")
        if existing is None:
            item_id = self._new_id(kind, name, collection)
        record = {**(existing or {}), "id": item_id, "name": name}
        getattr(self, f"_fill_{kind}")(record, item)
        collection[item_id] = record
        self.schedule_save()
        return record

    @staticmethod
    def _new_id(kind: str, name: str, collection: dict[str, Any]) -> str:
        if kind == "device":
            return uuid.uuid4().hex[:10]
        base = slugify(name) or kind
        candidate, n = base, 2
        while candidate in collection:
            candidate, n = f"{base}_{n}", n + 1
        return candidate

    def _fill_category(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        record["icon"] = str(item.get("icon") or "mdi:bell")
        record["overrides"] = sanitize(item.get("overrides"))

    def _fill_profile(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        ptype_key = record.get("type") or item.get("type")
        ptype = PROFILE_TYPES.get(ptype_key)
        if ptype is None:
            raise ValueError(f"unknown profile type {ptype_key!r}")
        record["type"] = ptype.key  # type cannot change after creation
        record["defaults"] = sanitize(item.get("defaults"), set(ptype.supported))

    def _fill_device(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        service = str(item.get("notify_service", "")).strip().removeprefix("notify.")
        if not service:
            raise ValueError("notify_service is required")
        profile_id = item.get("profile_id")
        if profile_id not in self.profiles:
            raise ValueError("unknown profile")
        record.update(
            notify_service=service,
            profile_id=profile_id,
            enabled=bool(item.get("enabled", True)),
            person_id=item.get("person_id") or None,
            ha_device_id=item.get("ha_device_id") or None,
        )

    def delete(self, kind: str, item_id: str) -> None:
        collection = self._collection(kind)
        if item_id not in collection:
            raise ValueError(f"unknown {kind} {item_id!r}")
        if kind == "profile" and any(d["profile_id"] == item_id for d in self.devices.values()):
            raise ValueError("profile is still used by devices")
        del collection[item_id]
        if kind == "device":
            for nid, act in list(self.active.items()):
                act["devices"].pop(item_id, None)
                if not act["devices"]:
                    del self.active[nid]
        self.schedule_save()

    # ---- subscriptions -----------------------------------------------------------

    def subscribers(self) -> list[dict[str, str]]:
        """Persons (owning at least one device) and standalone devices."""
        persons = sorted({d["person_id"] for d in self.devices.values() if d.get("person_id")})
        result = [{"type": SUBSCRIBER_PERSON, "id": pid} for pid in persons]
        result += [
            {"type": SUBSCRIBER_DEVICE, "id": d["id"]}
            for d in self.devices.values()
            if not d.get("person_id")
        ]
        return result

    def sync_subscriptions(self) -> None:
        """Ensure one row per category x subscriber (so each has a toggle entity); drop stale rows."""
        wanted = {
            subscription_key(cid, s["type"], s["id"]): (cid, s)
            for cid in self.categories
            for s in self.subscribers()
        }
        for key, (cid, sub) in wanted.items():
            self.subscriptions.setdefault(
                key,
                {
                    "category_id": cid,
                    "subscriber_type": sub["type"],
                    "subscriber_id": sub["id"],
                    "enabled": False,
                },
            )
        for key in [k for k in self.subscriptions if k not in wanted]:
            del self.subscriptions[key]
        self.schedule_save()

    def set_subscription(self, key: str, enabled: bool) -> None:
        if key not in self.subscriptions:
            raise ValueError("unknown subscription")
        self.subscriptions[key]["enabled"] = enabled
        self.schedule_save()

    # ---- settings / history ------------------------------------------------------

    def update_settings(self, settings: dict[str, Any]) -> None:
        level = settings.get("log_level", self.settings["log_level"])
        if level not in LOG_LEVELS:
            raise ValueError("invalid log_level")
        size = int(settings.get("history_size", self.settings["history_size"]))
        if not 0 <= size <= 5000:
            raise ValueError("history_size must be between 0 and 5000")
        self.settings = {"log_level": level, "history_size": size}
        self.history = self.history[-size:] if size else []
        self.schedule_save()
        self.schedule_history_save()

    def add_history(self, record: dict[str, Any]) -> None:
        size = self.settings["history_size"]
        if size:
            self.history.append(record)
            self.history = self.history[-size:]
            self.schedule_history_save()

    def trim_active(self) -> None:
        while len(self.active) > MAX_ACTIVE:
            del self.active[next(iter(self.active))]
