"""Diagnostics: the configuration and the latest messages, without message texts."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .manager import NotificationManager

# Message contents and replies can be private; the structure is what helps when debugging.
TO_REDACT = {"message", "title", "reply_text", "uri"}
RECENT = 20


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    manager: NotificationManager = entry.runtime_data
    store = manager.store
    return {
        "configuration": {key: getattr(store, key) for key in (
            "settings", "profiles", "notification_profiles", "categories", "devices", "actions", "proxies", "subscriptions",
        )},
        "active": async_redact_data(store.active, TO_REDACT),
        "sent_buttons": len(store.buttons),
        "history_size": len(store.history),
        "recent_history": async_redact_data(store.history[-RECENT:], TO_REDACT),
    }
