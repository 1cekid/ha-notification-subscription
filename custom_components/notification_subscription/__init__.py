"""Notification Subscription: category-based notifications with per-person and per-device subscriptions."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PANEL_URL_PATH, STATIC_URL
from .devices import async_setup_device_cleanup, is_obsolete, wanted_identifiers
from .manager import NotificationManager
from .services import async_register_services, async_setup_send_schema
from .store import NotificationStore
from .websocket_api import async_register_websocket

PLATFORMS = [Platform.BUTTON, Platform.EVENT, Platform.SENSOR, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register services and websocket commands once (they report a clear error when not set up)."""
    async_register_services(hass)
    async_register_websocket(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = NotificationStore(hass)
    await store.async_load()
    manager = NotificationManager(hass, store)
    await manager.async_start()
    entry.runtime_data = manager
    entry.async_on_unload(await async_setup_send_schema(hass, manager))

    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), cache_headers=False)]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name="notification-subscription-panel",
        sidebar_title="Notifications",
        sidebar_icon="mdi:bell-cog",
        # The version from manifest.json busts the browser cache after an update.
        module_url=f"{STATIC_URL}/panel.js?v={(await async_get_integration(hass, DOMAIN)).version}",
        require_admin=True,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_setup_device_cleanup(hass, entry, manager)
    return True


async def async_remove_config_entry_device(hass: HomeAssistant, entry: ConfigEntry, device: DeviceEntry) -> bool:
    """Allow deleting a device in the UI only when its category or subscriber no longer exists."""
    return is_obsolete(device, wanted_identifiers(entry.runtime_data))


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, PANEL_URL_PATH)
    entry.runtime_data.async_stop()
    await entry.runtime_data.store.async_flush()
    return True
