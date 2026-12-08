"""Event entity per category. It is the handle used to pick a category in actions and fires on send/clear."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import EVENT_ACTION, EVENT_CLEARED, EVENT_SENT, SIGNAL_NOTIFICATION, category_event_uid, SUBENTRY_CATEGORIES
from .entity import CategoryEntity, track_new


PARALLEL_UPDATES = 0  # nothing is polled; actions run in parallel

async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    track_new(
        hass, entry, manager,
        lambda cid: CategoryEvent(manager, cid),
        lambda: manager.store.categories.keys(),
        async_add_entities,
        SUBENTRY_CATEGORIES,
    )


class CategoryEvent(CategoryEntity, EventEntity):
    _attr_translation_key = "notification"
    _attr_event_types = [EVENT_SENT, EVENT_CLEARED, EVENT_ACTION]

    def __init__(self, manager, category_id: str) -> None:
        super().__init__(manager, category_id)
        self._attr_unique_id = category_event_uid(category_id)

    @property
    def icon(self) -> str:
        return self.category["icon"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NOTIFICATION, self._on_notification))

    @callback
    def _on_notification(self, payload: dict) -> None:
        if payload["category_id"] != self._category_id:
            return
        if payload["type"] == EVENT_ACTION:
            attrs = {k: v for k, v in payload.items() if k not in ("type", "category_id") and v is not None}
        else:
            attrs = {k: payload[k] for k in ("id", "message", "title", "tag") if payload.get(k) is not None}
        if "deliveries" in payload:
            attrs["devices"] = [d["device_name"] for d in payload["deliveries"] if d["status"] == "sent"]
        self._trigger_event(payload["type"], attrs)
        self.async_write_ha_state()
