"""Persistent storage and CRUD for the data model."""

from __future__ import annotations

import uuid
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.util import slugify

from .const import (
    DEFAULT_SETTINGS,
    LOG_LEVELS,
    MAX_ACTIVE,
    MAX_BUTTONS_TRACKED,
    STORAGE_HISTORY_KEY,
    STORAGE_HISTORY_VERSION,
    STORAGE_KEY,
    STORAGE_VERSION,
    SUBSCRIBER_DEVICE,
    SUBSCRIBER_PERSON,
    subscription_key,
)
from .params import sanitize
from .migrations import migrate
from .profiles import implementable, normalize_profile, sanitize_profile, seed_notification_profiles, seed_profiles

KINDS = ("category", "profile", "device", "notification_profile", "action")
ACTION_TYPES = ("event", "uri", "reply")


class _MigratingStore(Store):
    """Store that migrates older data with migrations.py (Home Assistant runs this once)."""

    async def _async_migrate_func(self, old_major_version: int, old_minor_version: int, old_data: dict) -> dict:
        return migrate(old_major_version, old_data)


class NotificationStore:
    """Holds profiles, categories, devices, subscriptions, active messages and history."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store: Store = _MigratingStore(hass, STORAGE_VERSION, STORAGE_KEY)
        self._history_store: Store = Store(hass, STORAGE_HISTORY_VERSION, STORAGE_HISTORY_KEY)
        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.profiles: dict[str, dict[str, Any]] = {}
        self.notification_profiles: dict[str, dict[str, Any]] = {}
        self.categories: dict[str, dict[str, Any]] = {}
        self.devices: dict[str, dict[str, Any]] = {}
        self.actions: dict[str, dict[str, Any]] = {}
        self.subscriptions: dict[str, dict[str, Any]] = {}
        self.active: dict[str, dict[str, Any]] = {}
        self.buttons: dict[str, dict[str, Any]] = {}  # token -> what one device received
        self.history: list[dict[str, Any]] = []

    # ---- load / save -------------------------------------------------------------

    async def async_load(self) -> None:
        data = await self._store.async_load()
        if data is None:
            self._seed()
        else:
            self.settings = {**DEFAULT_SETTINGS, **data.get("settings", {})}
            self.profiles = {pid: normalize_profile(p) for pid, p in data.get("profiles", {}).items()}
            self.notification_profiles = data.get("notification_profiles", {})
            self.categories = data.get("categories", {})
            for cat in self.categories.values():
                cat["overrides"] = sanitize(cat.get("overrides"))  # options removed from the catalog
            self.devices = data.get("devices", {})
            self.actions = data.get("actions", {})
            self.subscriptions = data.get("subscriptions", {})
            self.active = data.get("active", {})
            self.buttons = data.get("buttons", {})
        history = await self._history_store.async_load()
        self.history = (history or {}).get("items", [])

    def _seed(self) -> None:
        self.profiles = seed_profiles()
        self.notification_profiles = seed_notification_profiles()
        self.categories["general"] = {
            "id": "general",
            "name": "General",
            "icon": "mdi:bell",
            "overrides": {},
            "notification_profile_ids": [],
        }

    def _data(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "profiles": self.profiles,
            "notification_profiles": self.notification_profiles,
            "categories": self.categories,
            "devices": self.devices,
            "actions": self.actions,
            "subscriptions": self.subscriptions,
            "active": self.active,
            "buttons": self.buttons,
        }

    def schedule_save(self) -> None:
        self._store.async_delay_save(self._data, 1)

    def schedule_history_save(self) -> None:
        self._history_store.async_delay_save(lambda: {"items": self.history}, 5)

    async def async_flush(self) -> None:
        """Write both stores now (replaces pending delayed saves), e.g. before unloading."""
        await self._store.async_save(self._data())
        await self._history_store.async_save({"items": self.history})

    # ---- generic CRUD ------------------------------------------------------------

    def _collection(self, kind: str) -> dict[str, dict[str, Any]]:
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        return {
            "category": self.categories,
            "profile": self.profiles,
            "device": self.devices,
            "notification_profile": self.notification_profiles,
            "action": self.actions,
        }[kind]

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
        fill = {
            "category": self._fill_category,
            "profile": self._fill_profile,
            "device": self._fill_device,
            "notification_profile": self._fill_notification_profile,
            "action": self._fill_action,
        }[kind]
        fill(record, item)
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
        np_ids = [n for n in dict.fromkeys(item.get("notification_profile_ids") or []) if n]
        if unknown := [n for n in np_ids if n not in self.notification_profiles]:
            raise ValueError(f"unknown notification profiles: {', '.join(unknown)}")
        record["notification_profile_ids"] = [n for n in self.notification_profiles if n in np_ids]  # configured order

    def _fill_profile(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        record.update(sanitize_profile(item, set(self.notification_profiles)))

    def _fill_notification_profile(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        record["icon"] = str(item.get("icon") or "mdi:bell-cog")
        actions = [a for a in dict.fromkeys(item.get("actions") or []) if a]
        if unknown := [a for a in actions if a not in self.actions]:
            raise ValueError(f"unknown actions: {', '.join(unknown)}")
        record["actions"] = actions
        self._set_implementations(record["id"], item.get("implementations"))

    def reorder_notification_profiles(self, ids: list[str]) -> None:
        """New order of the notification profiles (later ones win on conflicts). Must name all of them."""
        if sorted(ids) != sorted(self.notification_profiles):
            raise ValueError("the order must name every notification profile once")
        self.notification_profiles = {np_id: self.notification_profiles[np_id] for np_id in ids}
        for cat in self.categories.values():
            cat["notification_profile_ids"] = [n for n in ids if n in cat.get("notification_profile_ids", [])]
        self.schedule_save()

    def _set_implementations(self, np_id: str, implementations: dict[str, Any] | None) -> None:
        """Store what each given device profile sends for a notification profile (empty = not implemented).

        Everything is validated before anything changes.
        """
        if implementations is None:
            return
        clean = {}
        for profile_id, values in implementations.items():
            if (profile := self.profiles.get(profile_id)) is None:
                raise ValueError(f"unknown profile {profile_id!r}")
            clean[profile_id] = sanitize(values, implementable(profile))
        for profile_id, values in clean.items():
            impls = self.profiles[profile_id].setdefault("notification_profiles", {})
            if values:
                impls[np_id] = values
            else:
                impls.pop(np_id, None)

    def _fill_action(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        action_type = item.get("type") or "event"
        if action_type not in ACTION_TYPES:
            raise ValueError("invalid action type")
        uri = str(item.get("uri") or "").strip()
        if action_type == "uri" and not uri:
            raise ValueError("uri is required")
        ha_action = item.get("ha_action") or None
        if ha_action is not None:
            try:
                cv.SCRIPT_SCHEMA(ha_action)
            except vol.Invalid as err:
                raise ValueError(f"invalid action: {err}") from err
        is_uri = action_type == "uri"  # the app opens the URL itself and reports nothing back
        record.update(
            type=action_type,
            uri=uri if is_uri else None,
            clear=bool(item.get("clear")) and not is_uri,
            ha_action=None if is_uri else ha_action,
            visible_to=[str(x) for x in item.get("visible_to") or [] if x],
        )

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
            icon=str(item.get("icon") or "").strip() or None,
        )

    def delete(self, kind: str, item_id: str) -> None:
        collection = self._collection(kind)
        if item_id not in collection:
            raise ValueError(f"unknown {kind} {item_id!r}")
        if kind == "profile" and any(d["profile_id"] == item_id for d in self.devices.values()):
            raise ValueError("profile is still used by devices")
        del collection[item_id]
        if kind == "notification_profile":
            for cat in self.categories.values():
                if item_id in cat.get("notification_profile_ids", []):
                    cat["notification_profile_ids"].remove(item_id)
            for profile in self.profiles.values():
                profile["notification_profiles"].pop(item_id, None)
        if kind == "action":
            for np in self.notification_profiles.values():
                if item_id in np.get("actions", []):
                    np["actions"].remove(item_id)
        if kind == "device":
            self.drop_buttons(lambda b: b["device_id"] == item_id)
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
        """Ensure one row per category x subscriber (so each has a toggle entity); drop stale rows.

        Saves only when rows were added or removed.
        """
        subscribers = self.subscribers()
        wanted = {
            subscription_key(cid, s["type"], s["id"]): (cid, s)
            for cid in self.categories
            for s in subscribers
        }
        missing = [key for key in wanted if key not in self.subscriptions]
        stale = [key for key in self.subscriptions if key not in wanted]
        for key in missing:
            cid, sub = wanted[key]
            self.subscriptions[key] = {
                "category_id": cid,
                "subscriber_type": sub["type"],
                "subscriber_id": sub["id"],
                "enabled": False,
            }
        for key in stale:
            del self.subscriptions[key]
        if missing or stale:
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

    def drop_buttons(self, predicate) -> None:
        for token in [t for t, b in self.buttons.items() if predicate(b)]:
            del self.buttons[token]

    def trim_buttons(self) -> None:
        while len(self.buttons) > MAX_BUTTONS_TRACKED:
            del self.buttons[next(iter(self.buttons))]

    def add_tap(self, notification_id: str, tap: dict[str, Any]) -> dict[str, Any] | None:
        """Note a button tap on its message in the history (if the message is still there)."""
        record = next((r for r in reversed(self.history) if r["id"] == notification_id), None)
        if record is None:
            return None
        record.setdefault("taps", []).append(tap)
        self.schedule_history_save()
        return tap

    def trim_active(self) -> None:
        while len(self.active) > MAX_ACTIVE:
            del self.active[next(iter(self.active))]
