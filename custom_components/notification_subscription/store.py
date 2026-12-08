"""Persistent storage and CRUD for the data model."""

from __future__ import annotations

import re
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

KINDS = ("category", "profile", "device", "notification_profile", "action", "proxy")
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
        self.proxies: dict[str, dict[str, Any]] = {}  # notify services that pass messages on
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
            for action in self.actions.values():
                action.pop("script", None)  # interim builds; use the Home Assistant action
            self.proxies = data.get("proxies", {})
            for proxy in self.proxies.values():  # 0.5 passed messages on to a category instead
                proxy.pop("category_id", None)
                proxy.pop("notification_profiles", None)
                proxy.setdefault("ha_action", None)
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

        }

    def _data(self) -> dict[str, Any]:
        return {
            "settings": self.settings,
            "profiles": self.profiles,
            "notification_profiles": self.notification_profiles,
            "categories": self.categories,
            "devices": self.devices,
            "actions": self.actions,
            "proxies": self.proxies,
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
            "proxy": self.proxies,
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
            "proxy": self._fill_proxy,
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
        record["overrides"] = self._known_actions(sanitize(item.get("overrides")))

    def _fill_profile(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        clean = sanitize_profile(item, set(self.notification_profiles))
        for values in clean["notification_profiles"].values():
            self._known_actions(values)
        record.update(clean)

    def _fill_notification_profile(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        record["icon"] = str(item.get("icon") or "mdi:bell-cog")
        record.pop("actions", None)  # now part of the implementations
        self._set_implementations(record["id"], item.get("implementations"))

    def _known_actions(self, values: dict[str, Any]) -> dict[str, Any]:
        """Option values whose action buttons must exist. Raises ValueError."""
        if unknown := [a for a in values.get("actions") or [] if a not in self.actions]:
            raise ValueError(f"unknown actions: {', '.join(unknown)}")
        return values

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
            clean[profile_id] = self._known_actions(sanitize(values, implementable(profile)))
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
        ha_action = self._ha_action(item)
        is_uri = action_type == "uri"  # the app opens the URL itself and reports nothing back
        record.update(
            type=action_type,
            uri=uri if is_uri else None,
            clear=bool(item.get("clear")) and not is_uri,
            title=str(item.get("title") or "").strip() or None,
            ha_action=None if is_uri else ha_action,
            visible_to=[str(x) for x in item.get("visible_to") or [] if x],
        )

    def _fill_proxy(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        service = str(item.get("service", "")).strip().removeprefix("notify.")
        if not re.fullmatch(r"[a-z0-9_]+", service):
            raise ValueError("service: lower case letters, digits and _ only")
        if any(p["service"] == service and p["id"] != record["id"] for p in self.proxies.values()):
            raise ValueError(f"notify.{service} is already a proxy")
        if any(d["notify_service"] == service for d in self.devices.values()):
            raise ValueError(f"notify.{service} is used by a device")
        ha_action = self._ha_action(item)
        record.update(service=service, ha_action=ha_action)

    @staticmethod
    def _ha_action(item: dict[str, Any]) -> list | None:
        """The Home Assistant action to run (actions, proxies)."""
        ha_action = item.get("ha_action") or None
        if ha_action is not None:
            try:
                cv.SCRIPT_SCHEMA(ha_action)
            except vol.Invalid as err:
                raise ValueError(f"invalid action: {err}") from err
        return ha_action

    def reset_profile(self, profile_id: str) -> dict[str, Any]:
        """Back to the shipped version; implementations of own notification profiles are kept."""
        seed = seed_profiles().get(profile_id)
        if seed is None or profile_id not in self.profiles:
            raise ValueError("only shipped device profiles can be reset")
        own = {
            np_id: values
            for np_id, values in self.profiles[profile_id]["notification_profiles"].items()
            if np_id not in seed["notification_profiles"] and np_id in self.notification_profiles
        }
        seed["notification_profiles"] = {
            np_id: values for np_id, values in seed["notification_profiles"].items() if np_id in self.notification_profiles
        } | own
        self.profiles[profile_id] = normalize_profile(seed)
        self.schedule_save()
        return self.profiles[profile_id]

    def proxy_services(self) -> set[str]:
        return {p["service"] for p in self.proxies.values()}

    def _fill_device(self, record: dict[str, Any], item: dict[str, Any]) -> None:
        service = str(item.get("notify_service", "")).strip().removeprefix("notify.")
        if not service:
            raise ValueError("notify_service is required")
        if service in self.proxy_services():
            raise ValueError("a device cannot send to a proxy")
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
            for profile in self.profiles.values():
                profile["notification_profiles"].pop(item_id, None)
        if kind == "action":  # remove the button from every option layer
            def drop(bag: dict[str, Any], key: str) -> None:
                if item_id in (bag.get(key) or []):
                    bag[key] = [a for a in bag[key] if a != item_id] or None
                    if bag[key] is None and key == "actions":
                        del bag[key]

            for cat in self.categories.values():
                drop(cat["overrides"], "actions")
            for profile in self.profiles.values():
                for values in profile["notification_profiles"].values():
                    drop(values, "actions")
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
