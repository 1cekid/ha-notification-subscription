"""Runtime logic: send, clear, re-send persistent messages, logging."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, TemplateError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.template import Template
from homeassistant.helpers.script import SCRIPT_MODE_PARALLEL, Script, async_validate_actions_config
from homeassistant.util import dt as dt_util

from .const import (
    CLEAR_AUTO,
    CLEAR_CATEGORY_DELETED,
    DOMAIN,
    EVENT_ACTION,
    EVENT_CLEARED,
    EVENT_MOBILE_ACTION,
    EVENT_MOBILE_CLEARED,
    EVENT_SENT,
    SIGNAL_CHANGED,
    SIGNAL_NOTIFICATION,
    BUTTON_PREFIX,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_REJECTED,
    STATUS_RUNNING,
    STATUS_SENT,
    category_id_from_uid,
)
from .params import MEDIA_KEYS, sanitize
from .profiles import MAX_BUTTONS, build_buttons, build_clear, build_payload, can_clear, can_resend, on_device
from .proxies import ProxyServices
from .resolver import effective_params, may_see, resolve_recipients, select_buttons
from .store import NotificationStore

_LOGGER = logging.getLogger(__name__)
# The panel's log level applies to the whole integration (all its modules log below this one).
_PACKAGE_LOGGER = logging.getLogger(__package__)
_LEVELS = {"error": logging.ERROR, "warning": logging.WARNING, "info": logging.INFO, "debug": logging.DEBUG}


def get_manager(hass: HomeAssistant) -> NotificationManager | None:
    """The manager of the loaded config entry (there is at most one), or None."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            return entry.runtime_data
    return None


class NotificationManager:
    """Owns the store and performs deliveries."""

    def __init__(self, hass: HomeAssistant, store: NotificationStore) -> None:
        self.hass = hass
        self.store = store
        self._unsub: list[CALLBACK_TYPE] = []
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self.subentry_ids: dict[str, str] = {}  # SUBENTRY_* -> config subentry id
        self.proxies = ProxyServices(hass, self)

    # ---- lifecycle ---------------------------------------------------------------

    async def async_start(self) -> None:
        self.apply_log_level()
        self.store.sync_subscriptions()
        self.proxies.sync()
        self._unsub.append(self.hass.bus.async_listen(EVENT_MOBILE_CLEARED, self._handle_cleared))
        self._unsub.append(self.hass.bus.async_listen(EVENT_MOBILE_ACTION, self._handle_action))
        for nid, act in self.store.active.items():
            self._schedule_auto_clear(nid, act)

    @callback
    def async_stop(self) -> None:
        self.proxies.stop()
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()
        _PACKAGE_LOGGER.setLevel(logging.NOTSET)

    def apply_log_level(self) -> None:
        """Set the integration's logger to the configured level.

        Home Assistant logs only warnings and above by default; without this, 'info' and
        'debug' from the settings would show nothing unless 'logger:' is configured as well.
        """
        _PACKAGE_LOGGER.setLevel(_LEVELS[self.store.settings["log_level"]])

    def _log(self, level: str, msg: str, *args: Any) -> None:
        _LOGGER.log(_LEVELS[level], msg, *args)

    @callback
    def async_changed(self) -> None:
        """Structure changed (categories, devices, subscriptions): resync and notify entities."""
        self.store.sync_subscriptions()
        self.proxies.sync()
        async_dispatcher_send(self.hass, SIGNAL_CHANGED)

    async def async_delete(self, kind: str, item_id: str) -> None:
        """Delete an item. A category's messages are removed from the devices first."""
        if kind == "category" and item_id in self.store.categories:
            await self.async_clear({item_id}, reason=CLEAR_CATEGORY_DELETED)
        self.store.delete(kind, item_id)
        # Deleting a device can leave messages without recipients; the store drops them.
        for nid in [n for n in self._timers if n not in self.store.active]:
            self._cancel_timer(nid)
        self.async_changed()

    # ---- category lookup ---------------------------------------------------------

    def resolve_category(self, ref: str) -> dict[str, Any]:
        """Accept an event-entity id (the category's entity), a category id, or a name."""
        ref = str(ref).strip()
        if ref.startswith("event."):
            entry = er.async_get(self.hass).async_get(ref)
            if entry and entry.platform == DOMAIN:
                cid = category_id_from_uid(entry.unique_id)
                if cid in self.store.categories:
                    return self.store.categories[cid]
        if ref in self.store.categories:
            return self.store.categories[ref]
        for cat in self.store.categories.values():
            if cat["name"].casefold() == ref.casefold():
                return cat
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_category", translation_placeholders={"ref": ref}
        )

    def resolve_notification_profiles(self, refs: str | list[str] | None) -> list[dict[str, Any]]:
        """Accept notification profile ids or names (empty ones are skipped).

        Returned in the given order without duplicates; later ones win on conflicts.
        """
        wanted: dict[str, None] = {}
        for ref in [refs] if isinstance(refs, str) else refs or []:
            ref = str(ref or "").strip()
            if not ref:
                continue
            if ref in self.store.notification_profiles:
                wanted[ref] = None
                continue
            match = next((np for np in self.store.notification_profiles.values() if np["name"].casefold() == ref.casefold()), None)
            if match is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="unknown_notification_profile",
                    translation_placeholders={"ref": ref},
                )
            wanted[match["id"]] = None
        return [self.store.notification_profiles[np_id] for np_id in wanted]

    def resolve_actions(self, refs: list[str]) -> list[dict[str, Any]]:
        """Accept action ids or names, keeping their order; duplicates are dropped."""
        result: list[dict[str, Any]] = []
        for ref in refs:
            ref = str(ref).strip()
            if not ref:
                continue
            action = self.store.actions.get(ref) or next(
                (a for a in self.store.actions.values() if a["name"].casefold() == ref.casefold()), None
            )
            if action is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="unknown_action", translation_placeholders={"ref": ref}
                )
            if action not in result:
                result.append(action)
        return result

    def expand_categories(self, refs: list[str]) -> list[dict[str, Any]]:
        """Like resolve_category, additionally expanding Home Assistant group helpers."""
        result: dict[str, dict[str, Any]] = {}
        for ref in refs:
            state = self.hass.states.get(ref) if "." in ref else None
            members = state.attributes.get("entity_id") if state and state.domain == "group" else None
            for member in members or [ref]:
                cat = self.resolve_category(member)
                result[cat["id"]] = cat
        return list(result.values())

    # ---- send --------------------------------------------------------------------

    async def async_send(
        self,
        category_ref: str,
        message: str,
        params: dict[str, Any],
        only_device: str | None = None,
        notification_profiles: str | list[str] | None = None,
        replace_actions: bool = False,
    ) -> dict[str, Any]:
        """Send to the category's subscribers, or (test) only to one device regardless of subscriptions.

        The notification profiles apply in the given order (later ones win). Action buttons of all
        layers are combined, or the call's replace them all (replace_actions); the call's may be given by name.
        """
        self._log(
            "debug", "Send requested: category=%r message=%r notification_profiles=%r params=%r%s%s",
            category_ref, message, notification_profiles, params,
            f" test to device {only_device!r}" if only_device else "", " actions replaced" if replace_actions else "",
        )
        cat = self.resolve_category(category_ref)
        nps = self.resolve_notification_profiles(notification_profiles)
        np_ids = [np["id"] for np in nps]
        params = dict(params)
        if params.get("actions"):
            params["actions"] = [a["id"] for a in self.resolve_actions(params["actions"])]
        call_params = sanitize(params)
        nid = uuid.uuid4().hex[:12]
        generated_tag = f"ns-{cat['id']}-{nid}"
        if only_device:
            if only_device not in self.store.devices:
                raise ServiceValidationError(
                    translation_domain=DOMAIN, translation_key="unknown_device", translation_placeholders={"ref": only_device}
                )
            recipients = [self.store.devices[only_device]]
        else:
            recipients = resolve_recipients(cat["id"], self.store.devices, self.store.subscriptions)
        record: dict[str, Any] = {
            "id": nid,
            "time": dt_util.utcnow().isoformat(),
            "category_id": cat["id"],
            "category_name": cat["name"],
            "message": message,
            "title": call_params.get("title"),
            "notification_profiles": [np["name"] for np in nps],
            "tag": None,
            "deliveries": [],
        }
        active: dict[str, Any] = {
            "id": nid,
            "category_id": cat["id"],
            "tag": None,
            "time": record["time"],
            "auto_clear": None,
            "devices": {},
        }
        self._log(
            "info", "%s %s in '%s' -> %d device(s): %s", "Test" if only_device else "Notification", nid, cat["name"],
            len(recipients), ", ".join(d["name"] for d in recipients) or "none",
        )
        self._log(
            "debug", "%s: notification profiles %s, call values %s",
            nid, [np["name"] for np in nps] or "none", call_params,
        )

        # Prepare every delivery, send them concurrently, then record results in recipient order.
        jobs = []
        media: dict[str, str] = {}
        for device in recipients:
            profile = self.store.profiles[device["profile_id"]]
            # Only options the profile supports take part from here on.
            effective, ignored = effective_params(profile, cat["overrides"], call_params, np_ids, replace_actions)
            await self._async_resolve_media(effective, media)
            chosen = [self.store.actions[a] for a in effective.get("actions", []) if a in self.store.actions]
            shown, hidden, over = select_buttons(device, chosen)
            clearable = can_clear(profile)
            auto_clear = None if on_device(profile, "auto_clear") else effective.get("auto_clear")
            # 'Clear everywhere' needs the message tracked by tag, like persistent and auto clear.
            needs_tag = clearable and (effective.get("persistent") or auto_clear or any(a["clear"] for a in shown))
            tag = effective.get("tag") or (generated_tag if needs_tag else None)
            if tag and clearable:
                effective["tag"] = tag
            template_errors: list[str] = []
            variables = {
                **effective,
                "message": message,
                "category": cat["name"],
                "notification_profiles": [np["name"] for np in nps],
                "device": device["name"],
                "person": device.get("person_id"),
            }
            self._log(
                "debug", "%s '%s' (profile '%s'): values %s, ignored %s, tag %s",
                nid, device["name"], profile["name"], effective, ignored or "none", tag if clearable else None,
            )
            payload = build_payload(profile, effective, message, self._renderer(variables, template_errors))
            buttons = [(f"{BUTTON_PREFIX}{uuid.uuid4().hex[:16]}", a) for a in shown]
            if buttons:
                payload.setdefault("data", {})["actions"] = build_buttons(buttons)
            notes = [f"template error: {err}" for err in template_errors]
            if ignored:
                notes.append(f"ignored unsupported: {', '.join(ignored)}")
                self._log("info", "'%s' ignores unsupported parameters: %s", device["name"], ", ".join(ignored))
            if hidden:
                notes.append(f"actions not shown: {', '.join(a['name'] for a in hidden)}")
                self._log("info", "'%s' does not show actions it may not see: %s",
                          device["name"], ", ".join(a["name"] for a in hidden))
            if over:
                notes.append(f"actions over the limit of {MAX_BUTTONS}: {', '.join(a['name'] for a in over)}")
                self._log("info", "'%s' shows only %d actions; dropped: %s",
                          device["name"], MAX_BUTTONS, ", ".join(a["name"] for a in over))
            delivery = {
                "device_id": device["id"],
                "device_name": device["name"],
                "status": STATUS_SENT,
                "detail": "; ".join(notes),
                "actions": [a["name"] for a in shown],
            }
            for key, action in buttons:
                if action["type"] != "uri":  # the app reports nothing back for URL buttons
                    self.store.buttons[key.removeprefix(BUTTON_PREFIX)] = {
                        "notification_id": nid,
                        "device_id": device["id"],
                        "action_id": action["id"],
                        "category_id": cat["id"],
                        "tag": tag if clearable else None,
                        "message": message,
                        "title": call_params.get("title"),
                    }
            if shown or hidden or over:
                self._log(
                    "debug", "%s '%s': buttons %s", nid, device["name"],
                    [a["name"] for a in shown] or "none",
                )
            jobs.append((device, profile, effective, tag if clearable else None, payload, delivery))

        await asyncio.gather(*(self._async_deliver(nid, device, payload, delivery) for device, _, _, _, payload, delivery in jobs))

        for device, profile, effective, tag, payload, delivery in jobs:
            record["deliveries"].append(delivery)
            if delivery["status"] != STATUS_SENT:
                self.store.drop_buttons(lambda b: b["notification_id"] == nid and b["device_id"] == device["id"])
            if delivery["status"] == STATUS_SENT and tag:
                record["tag"] = active["tag"] = tag
                active["devices"][device["id"]] = {
                    "service": device["notify_service"],
                    "payload": payload,
                    "persistent": bool(effective.get("persistent") and can_resend(profile)),
                }
                seconds = None if on_device(profile, "auto_clear") else effective.get("auto_clear")
                if seconds:
                    active["auto_clear"] = max(active["auto_clear"] or 0, seconds)

        if active["devices"]:
            # A newer message with the same tag replaces the older one on the device.
            for old_id, old in list(self.store.active.items()):
                if old["tag"] == active["tag"] and old["category_id"] == cat["id"]:
                    self._log("info", "%s replaces %s on the devices (same tag %s)", nid, old_id, old["tag"])
                    self._cancel_timer(old_id)
                    del self.store.active[old_id]
            self.store.active[nid] = active
            self.store.trim_active()
            self._schedule_auto_clear(nid, active)
        self.store.trim_buttons()
        self.store.add_history(record)
        self.store.schedule_save()
        async_dispatcher_send(self.hass, SIGNAL_NOTIFICATION, {"type": EVENT_SENT, **record})
        return record

    async def _async_deliver(
        self, nid: str, device: dict[str, Any], payload: dict[str, Any], delivery: dict[str, Any]
    ) -> None:
        """Call the device's notify action; a failure is recorded in the delivery."""
        self._log("debug", "%s -> notify.%s %s", nid, device["notify_service"], payload)
        try:
            await self.hass.services.async_call("notify", device["notify_service"], payload, blocking=True)
            self._log("debug", "%s delivered to '%s'", nid, device["name"])
        except HomeAssistantError as err:
            delivery["status"] = STATUS_FAILED
            delivery["detail"] = str(err)
            self._log("error", "Delivery to '%s' failed: %s", device["name"], err)

    # ---- clear -------------------------------------------------------------------

    async def async_clear(
        self,
        category_ids: set[str] | None = None,
        tag: str | None = None,
        notification_id: str | None = None,
        reason: str | None = None,
    ) -> int:
        """Remove tracked messages from all devices. Returns the number of messages cleared.

        With a reason (CLEAR_* in const.py) the clearing is noted on each message in the history.
        """
        cleared = 0
        affected: set[str] = set()
        for nid, act in list(self.store.active.items()):
            if category_ids is not None and act["category_id"] not in category_ids:
                continue
            if tag and act["tag"] != tag:
                continue
            if notification_id and nid != notification_id:
                continue
            # Remove first: the app may report the clearing as a swipe-away; we must not re-send then.
            del self.store.active[nid]
            self._cancel_timer(nid)
            self.store.drop_buttons(lambda b: b["notification_id"] == nid)
            for dev_id, info in act["devices"].items():
                device = self.store.devices.get(dev_id)
                profile = self.store.profiles.get(device["profile_id"]) if device else None
                payload = build_clear(profile, act["tag"]) if profile else None
                if not payload:
                    continue
                try:
                    await self.hass.services.async_call("notify", info["service"], payload, blocking=True)
                except HomeAssistantError as err:
                    self._log("error", "Clearing on '%s' failed: %s", device["name"], err)
            if reason:
                self.store.add_tap(nid, {"type": "cleared", "time": dt_util.utcnow().isoformat(), "reason": reason})
            affected.add(act["category_id"])
            cleared += 1
        if cleared:
            self.store.schedule_save()
            for cid in affected:
                async_dispatcher_send(
                    self.hass, SIGNAL_NOTIFICATION, {"type": EVENT_CLEARED, "category_id": cid}
                )
        self._log("info", "Cleared %d message(s)", cleared)
        return cleared

    # ---- auto clear & re-send ----------------------------------------------------

    def _schedule_auto_clear(self, nid: str, act: dict[str, Any]) -> None:
        seconds = act.get("auto_clear")
        if not seconds:
            return
        elapsed = (dt_util.utcnow() - dt_util.parse_datetime(act["time"])).total_seconds()

        async def _fire(_now: Any) -> None:
            self._timers.pop(nid, None)
            await self.async_clear(notification_id=nid, reason=CLEAR_AUTO)

        self._timers[nid] = async_call_later(self.hass, max(1, seconds - elapsed), _fire)

    def _cancel_timer(self, nid: str) -> None:
        if cancel := self._timers.pop(nid, None):
            cancel()

    @callback
    def _handle_cleared(self, event: Event) -> None:
        """A user swiped a message away: record it and send persistent ones again.

        Messages cleared by the integration are no longer active when the app reports them.
        """
        tag = event.data.get("tag")
        if not tag:
            return
        reported = event.data.get("device_id")
        for nid, act in self.store.active.items():
            if act["tag"] != tag:
                continue
            targets = [(dev_id, info) for dev_id, info in act["devices"].items() if dev_id in self.store.devices]
            if reported:
                targets = [t for t in targets if self.is_reported_device(self.store.devices[t[0]], reported)]
            elif len(targets) > 1:
                self._log("error", "Cannot tell which device dismissed tag %s", tag)
                self.store.add_tap(nid, self._dismissal(None, resent=False))
                continue
            for dev_id, info in targets:
                device = self.store.devices[dev_id]
                self._log("info", "Message %s dismissed on '%s'", tag, device["name"])
                self.store.add_tap(nid, self._dismissal(device, resent=info["persistent"]))
                if info["persistent"]:
                    self._log("info", "Re-sending persistent message %s to '%s'", tag, device["name"])
                    self.hass.async_create_task(self._async_resend(device["name"], info), f"{DOMAIN} re-send {tag}")

    @staticmethod
    def _dismissal(device: dict[str, Any] | None, resent: bool) -> dict[str, Any]:
        """History entry for a message swiped away on a device (None: device unknown)."""
        return {
            "type": "dismissed",
            "time": dt_util.utcnow().isoformat(),
            "device_name": device["name"] if device else "",
            "person": device.get("person_id") if device else None,
            "resent": resent,
        }

    async def _async_resend(self, name: str, info: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call("notify", info["service"], info["payload"], blocking=True)
        except HomeAssistantError as err:
            self._log("error", "Re-sending to '%s' failed: %s", name, err)

    def is_reported_device(self, device: dict[str, Any], reported: str) -> bool:
        """Whether a device id from a companion app event belongs to this device.

        The app reports its own registration id, which is the mobile_app identifier of the
        Home Assistant device; the Home Assistant device id is accepted as well.
        """
        ha_device_id = device.get("ha_device_id")
        if not ha_device_id:
            return False
        if reported == ha_device_id:
            return True
        ha_device = dr.async_get(self.hass).async_get(ha_device_id)
        return bool(ha_device) and ("mobile_app", reported) in ha_device.identifiers

    # ---- action buttons ------------------------------------------------------------

    @callback
    def _handle_action(self, event: Event) -> None:
        """A button was tapped. Only buttons this very device received for this message are accepted."""
        key = str(event.data.get("action") or "")
        if not key.startswith(BUTTON_PREFIX):
            return  # not one of ours
        button = self.store.buttons.get(key.removeprefix(BUTTON_PREFIX))
        if button is None:
            self._log("error", "Rejected unknown or expired action button %s", key)
            return
        device = self.store.devices.get(button["device_id"])
        action = self.store.actions.get(button["action_id"])
        if device is None or action is None:
            self._log("error", "Rejected action button %s: its device or action no longer exists", key)
            return
        tap = {
            "time": dt_util.utcnow().isoformat(),
            "action_name": action["name"],
            "device_name": device["name"],
            "person": device.get("person_id"),
            "reply_text": event.data.get("reply_text"),
            "status": STATUS_OK,
            "detail": "",
            "cleared": False,
        }
        reported = event.data.get("device_id")
        reason = None
        if reported and device.get("ha_device_id") and not self.is_reported_device(device, reported):
            reason = f"reported by another device ({reported})"
        elif not may_see(device, action):
            reason = f"'{device['name']}' may no longer use it"
        if reason:
            self._log("error", "Rejected action '%s' on '%s': %s", action["name"], device["name"], reason)
            self.store.add_tap(button["notification_id"], {**tap, "status": STATUS_REJECTED, "detail": reason})
            return
        tap = self.store.add_tap(button["notification_id"], tap) or tap
        variables = {
            "action": action["id"],
            "action_name": action["name"],
            "notification_id": button["notification_id"],
            "category": button["category_id"],
            "person": device.get("person_id"),
            "device": device["name"],
            "device_id": device["id"],
            "tag": button["tag"],
            "reply_text": event.data.get("reply_text"),
            "message": button["message"],
            "title": button["title"],
        }
        self._log("info", "Action '%s' tapped on '%s'", action["name"], device["name"])
        async_dispatcher_send(
            self.hass, SIGNAL_NOTIFICATION, {"type": EVENT_ACTION, "category_id": button["category_id"], **variables}
        )
        if action.get("ha_action"):
            tap["status"] = STATUS_RUNNING
            self.hass.async_create_task(
                self._async_run_action(action, variables, event.context, tap), f"{DOMAIN} action {action['id']}"
            )
        if action.get("clear"):
            tap["cleared"] = True
            self.hass.async_create_task(
                self.async_clear(notification_id=button["notification_id"]), f"{DOMAIN} clear after action"
            )

    async def _async_run_action(
        self, action: dict[str, Any], variables: dict[str, Any], context: Any, tap: dict[str, Any]
    ) -> None:
        try:
            await self.async_run_ha_action(action, variables, context)
        except (vol.Invalid, HomeAssistantError) as err:
            self._log("error", "Action '%s' failed: %s", action["name"], err)
            tap.update(status=STATUS_FAILED, detail=str(err))
        else:
            tap["status"] = STATUS_OK
        self.store.schedule_history_save()

    def _renderer(self, variables: dict[str, Any], errors: list[str]) -> Callable[[str], Any]:
        """Render device profile templates with the message's values; failures are noted, not raised."""

        def render(source: str) -> Any:
            try:
                result = Template(source, self.hass).async_render(variables, parse_result=False)
                self._log("debug", "Template %r -> %r", source, result)
                return result
            except TemplateError as err:
                errors.append(str(err))
                self._log("error", "Template %r failed: %s", source, err)
                return None

        return render

    async def _async_resolve_media(self, values: dict[str, Any], cache: dict[str, str]) -> None:
        """Turn media picker values (media-source://…) into URLs the app can load."""
        for key in MEDIA_KEYS & values.keys():
            ref = values[key]
            if not (isinstance(ref, str) and ref.startswith("media-source://")):
                continue
            if ref not in cache:
                try:
                    from homeassistant.components import media_source  # noqa: PLC0415

                    cache[ref] = (await media_source.async_resolve_media(self.hass, ref, None)).url
                except HomeAssistantError as err:
                    self._log("warning", "Cannot resolve %s: %s", ref, err)
                    cache[ref] = ref
            values[key] = cache[ref]

    async def async_run_ha_action(self, item: dict[str, Any], variables: dict[str, Any], context: Any) -> None:
        """Run the item's Home Assistant action with the given variables (actions, proxies)."""
        if item.get("ha_action"):
            self._log("debug", "Running the Home Assistant action of '%s' with %s", item["name"], variables)
            sequence = await async_validate_actions_config(self.hass, cv.SCRIPT_SCHEMA(item["ha_action"]))
            script = Script(
                self.hass, sequence, f"Notification Subscription {item['name']}", DOMAIN,
                script_mode=SCRIPT_MODE_PARALLEL, logger=_LOGGER,
            )
            await script.async_run(variables, context)
            self._log("debug", "Home Assistant action of '%s' done", item["name"])

    # ---- subscriptions (used by switches and websocket API) ----------------------

    def async_set_subscription(self, key: str, enabled: bool) -> None:
        self.store.set_subscription(key, enabled)
        async_dispatcher_send(self.hass, SIGNAL_CHANGED)
