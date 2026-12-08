"""One toggle per category x subscriber (person or standalone device)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN, SUBSCRIBER_PERSON, SUBENTRY_SUBSCRIBERS
from .devices import subscriber_identifier
from .entity import NSEntity, track_new


PARALLEL_UPDATES = 0  # nothing is polled; actions run in parallel

async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    track_new(
        hass, entry, manager,
        lambda key: SubscriptionSwitch(manager, key),
        lambda: manager.store.subscriptions.keys(),
        async_add_entities,
        SUBENTRY_SUBSCRIBERS,
    )


class SubscriptionSwitch(NSEntity, SwitchEntity):
    _attr_translation_key = "subscription"  # icon only; the name is the category's

    def __init__(self, manager, key: str) -> None:
        super().__init__(manager)
        self._key = key
        self._attr_unique_id = f"sub_{key}"
        sub = manager.store.subscriptions[key]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subscriber_identifier(sub["subscriber_type"], sub["subscriber_id"]))},
            name=self._subscriber_name(sub),
        )

    def _subscriber_name(self, sub: dict) -> str:
        if sub["subscriber_type"] == SUBSCRIBER_PERSON:
            state = self._manager.hass.states.get(sub["subscriber_id"])
            return state.name if state else sub["subscriber_id"]
        device = self._manager.store.devices.get(sub["subscriber_id"])
        return device["name"] if device else sub["subscriber_id"]

    def _exists(self) -> bool:
        return self._key in self._manager.store.subscriptions

    @property
    def name(self) -> str:
        sub = self._manager.store.subscriptions.get(self._key)
        category = self._manager.store.categories.get(sub["category_id"]) if sub else None
        return category["name"] if category else self._key

    @property
    def is_on(self) -> bool:
        return self._manager.store.subscriptions[self._key]["enabled"]

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._manager.async_set_subscription(self._key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._manager.async_set_subscription(self._key, False)
