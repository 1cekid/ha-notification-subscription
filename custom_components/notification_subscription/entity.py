"""Shared entity base."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_CHANGED
from .devices import HUB, category_identifier
from .manager import NotificationManager


def hub_device() -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, HUB)}, name="Notification Subscription")


class NSEntity(Entity):
    """Entity that refreshes when the configuration changes and removes itself when obsolete."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: NotificationManager) -> None:
        self._manager = manager

    def _exists(self) -> bool:
        return True

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_CHANGED, self._handle_changed))

    @callback
    def _handle_changed(self) -> None:
        if not self._exists():
            er.async_get(self.hass).async_remove(self.entity_id)
        else:
            self.async_write_ha_state()


class CategoryEntity(NSEntity):
    """Entity that belongs to a category (device = the category)."""

    def __init__(self, manager: NotificationManager, category_id: str) -> None:
        super().__init__(manager)
        self._category_id = category_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, category_identifier(category_id))},
            name=f"Category {manager.store.categories[category_id]['name']}",
        )

    def _exists(self) -> bool:
        return self._category_id in self._manager.store.categories

    @property
    def category(self) -> dict:
        return self._manager.store.categories[self._category_id]


@callback
def track_new(hass, entry, manager, factory, keys, async_add_entities, subentry: str) -> None:
    """Add entities for new keys now and whenever the configuration changes.

    The entities (and so their devices) belong to the given config subentry.
    """
    known: set[str] = set()

    @callback
    def _add() -> None:
        current = set(keys())
        known.intersection_update(current)
        new = sorted(current - known)
        known.update(new)
        if new:
            async_add_entities([factory(key) for key in new], config_subentry_id=manager.subentry_ids[subentry])

    _add()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CHANGED, _add))
