"""Keep the device registry in step with categories and subscribers."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_CHANGED
from .manager import NotificationManager

HUB = "hub"


def category_identifier(category_id: str) -> str:
    return f"category:{category_id}"


def subscriber_identifier(subscriber_type: str, subscriber_id: str) -> str:
    return f"{subscriber_type}:{subscriber_id}"


def wanted_identifiers(manager: NotificationManager) -> set[str]:
    store = manager.store
    return (
        {HUB}
        | {category_identifier(cid) for cid in store.categories}
        | {subscriber_identifier(s["type"], s["id"]) for s in store.subscribers()}
    )


def is_obsolete(device: dr.DeviceEntry, wanted: set[str]) -> bool:
    ours = {ident for domain, ident in device.identifiers if domain == DOMAIN}
    return bool(ours) and not ours & wanted


@callback
def async_remove_obsolete_devices(hass: HomeAssistant, entry: ConfigEntry, manager: NotificationManager) -> None:
    """Remove devices of deleted categories and subscribers."""
    registry = dr.async_get(hass)
    wanted = wanted_identifiers(manager)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        if is_obsolete(device, wanted):
            registry.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


@callback
def async_setup_device_cleanup(hass: HomeAssistant, entry: ConfigEntry, manager: NotificationManager) -> None:
    """Clean up now (devices left over from earlier versions) and after every change."""

    @callback
    def _changed() -> None:
        async_remove_obsolete_devices(hass, entry, manager)

    _changed()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CHANGED, _changed))
