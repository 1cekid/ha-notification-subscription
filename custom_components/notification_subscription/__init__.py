"""Notification Subscription: category-based notifications with per-person and per-device subscriptions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from types import MappingProxyType

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, PANEL_URL_PATH, STATIC_URL, SUBENTRY_CATEGORIES, SUBENTRY_SUBSCRIBERS
from .devices import async_move_devices_to_subentries, async_setup_device_cleanup, is_obsolete, wanted_identifiers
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


def _frontend_hash() -> str:
    """Short hash over the panel's files (script and translations)."""
    digest = hashlib.sha256()
    for path in sorted((Path(__file__).parent / "frontend").rglob("*")):
        if path.is_file():
            digest.update(path.name.encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    store = NotificationStore(hass)
    await store.async_load()
    manager = NotificationManager(hass, store)
    await manager.async_start()
    entry.runtime_data = manager
    manager.subentry_ids = await _async_ensure_subentries(hass, entry)
    async_move_devices_to_subentries(hass, entry, manager.subentry_ids)
    entry.async_on_unload(entry.add_update_listener(_async_entry_updated))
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
        # A hash of the panel files busts the browser and app cache after every change.
        module_url=f"{STATIC_URL}/panel.js?v={await hass.async_add_executor_job(_frontend_hash)}",
        require_admin=True,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_setup_device_cleanup(hass, entry, manager)
    await hass.async_add_executor_job(_install_blueprints, hass.config.path("blueprints", "script", DOMAIN))
    return True


def _install_blueprints(target: str) -> None:
    """Put the shipped script blueprints where Home Assistant finds them; existing files are kept."""
    source = Path(__file__).parent / "blueprints"
    folder = Path(target)
    for blueprint in source.glob("*.yaml"):
        dest = folder / blueprint.name
        if not dest.exists():
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(blueprint, dest)


def _subentry_titles(language: str) -> dict[str, str]:
    folder = Path(__file__).parent / "frontend" / "i18n"
    path = folder / f"{language.split('-')[0]}.json"
    if not path.exists():
        path = folder / "en.json"
    return json.loads(path.read_text(encoding="utf-8"))["integration"]["subentries"]


async def _async_entry_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """A grouping subentry was deleted in the UI: reload, which creates it again."""
    present = {s.unique_id for s in entry.subentries.values()}
    if not {SUBENTRY_CATEGORIES, SUBENTRY_SUBSCRIBERS} <= present:
        hass.config_entries.async_schedule_reload(entry.entry_id)


async def _async_ensure_subentries(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str]:
    """Create the subentries that group the devices (categories, subscribers) if missing."""
    titles = await hass.async_add_executor_job(_subentry_titles, hass.config.language)
    ids = {}
    for key in (SUBENTRY_CATEGORIES, SUBENTRY_SUBSCRIBERS):
        subentry = next((s for s in entry.subentries.values() if s.unique_id == key), None)
        if subentry is None:
            subentry = ConfigSubentry(data=MappingProxyType({}), subentry_type=key, title=titles[key], unique_id=key)
            hass.config_entries.async_add_subentry(entry, subentry)
        elif subentry.title != titles[key]:  # Home Assistant's language changed
            hass.config_entries.async_update_subentry(entry, subentry, title=titles[key])
        ids[key] = subentry.subentry_id
    return ids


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
