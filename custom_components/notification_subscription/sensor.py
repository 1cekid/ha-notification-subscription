"""Global sensors: last notification and number of tracked (clearable) messages."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util

from .const import SIGNAL_NOTIFICATION
from .entity import NSEntity, hub_device


PARALLEL_UPDATES = 0  # nothing is polled; actions run in parallel

async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    async_add_entities([LastNotificationSensor(manager), ActiveNotificationsSensor(manager)])


class _HubSensor(NSEntity, SensorEntity):
    def __init__(self, manager) -> None:
        super().__init__(manager)
        self._attr_device_info = hub_device()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NOTIFICATION, self._refresh))

    @callback
    def _refresh(self, _payload: dict) -> None:
        self.async_write_ha_state()


class LastNotificationSensor(_HubSensor):
    _attr_translation_key = "last_notification"
    _attr_unique_id = "last_notification"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def _last(self) -> dict | None:
        history = self._manager.store.history
        return history[-1] if history else None

    @property
    def native_value(self):
        return dt_util.parse_datetime(self._last["time"]) if self._last else None

    @property
    def extra_state_attributes(self) -> dict:
        last = self._last
        if not last:
            return {}
        return {
            "category": last["category_name"],
            "message": last["message"],
            "title": last["title"],
            "delivered": sum(d["status"] == "sent" for d in last["deliveries"]),
            "failed": sum(d["status"] == "failed" for d in last["deliveries"]),
        }


class ActiveNotificationsSensor(_HubSensor):
    _attr_translation_key = "active_notifications"
    _attr_unique_id = "active_notifications"
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int:
        return len(self._manager.store.active)
