"""Keep the device registry in step with categories and subscribers."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_CHANGED, SUBENTRY_CATEGORIES, SUBENTRY_SUBSCRIBERS
from .manager import NotificationManager

HUB = "hub"


def category_identifier(category_id: str) -> str:
    return f"category:{category_id}"


def subscriber_identifier(subscriber_type: str, subscriber_id: str) -> str:
    return f"{subscriber_type}:{subscriber_id}"


def subentry_of(identifier: str) -> str | None:
    """The subentry (SUBENTRY_*) a device belongs to; None = directly to the entry (hub)."""
    if identifier == HUB:
        return None
    return SUBENTRY_CATEGORIES if identifier.startswith("category:") else SUBENTRY_SUBSCRIBERS


@callback
def async_move_devices_to_subentries(hass: HomeAssistant, entry: ConfigEntry, subentry_ids: dict[str, str]) -> None:
    """Assign devices (and their entities) created before the subentries existed (<= 0.4)."""
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    for device in dr.async_entries_for_config_entry(dev_reg, entry.entry_id):
        ours = [ident for domain, ident in device.identifiers if domain == DOMAIN]
        key = subentry_of(ours[0]) if ours else None
        if key is None:
            continue
        target = subentry_ids[key]
        if device.config_entries_subentries.get(entry.entry_id) == {target}:
            continue
        # Order matters: removing a subentry from a device also removes its entities, so the
        # entities move first (keeping their names, areas etc.), then the device drops "no subentry".
        dev_reg.async_update_device(device.id, add_config_entry_id=entry.entry_id, add_config_subentry_id=target)
        for entity in er.async_entries_for_device(ent_reg, device.id, include_disabled_entities=True):
            if entity.config_entry_id == entry.entry_id and entity.config_subentry_id != target:
                ent_reg.async_update_entity(entity.entity_id, config_subentry_id=target)
        dev_reg.async_update_device(device.id, remove_config_entry_id=entry.entry_id, remove_config_subentry_id=None)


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
