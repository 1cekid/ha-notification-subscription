"""Proxy notify services: other integrations send to notify.<name>; we pass it on.

Every call fires EVENT_PROXY with everything that came in (message, title, target, data), so
automations can map it. A proxy can also forward message and title to a category.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv

from .const import EVENT_PROXY

if TYPE_CHECKING:
    from .manager import NotificationManager

_LOGGER = logging.getLogger(__name__)
NOTIFY = "notify"

PROXY_SCHEMA = vol.Schema(
    {
        vol.Required("message"): cv.string,
        vol.Optional("title"): cv.string,
        vol.Optional("target"): vol.Any(cv.string, [cv.string]),
        vol.Optional("data"): dict,
    },
    extra=vol.ALLOW_EXTRA,
)


class ProxyServices:
    """Keeps one notify service per configured proxy registered."""

    def __init__(self, hass: HomeAssistant, manager: NotificationManager) -> None:
        self.hass = hass
        self.manager = manager
        self.registered: set[str] = set()

    @callback
    def sync(self) -> None:
        wanted = self.manager.store.proxy_services()
        for service in self.registered - wanted:
            self.hass.services.async_remove(NOTIFY, service)
        self.registered &= wanted
        for service in wanted - self.registered:
            if self.hass.services.has_service(NOTIFY, service):
                _LOGGER.warning("notify.%s already exists; the proxy is not registered", service)
                continue
            self.hass.services.async_register(NOTIFY, service, self._handle, schema=PROXY_SCHEMA)
            self.registered.add(service)

    @callback
    def stop(self) -> None:
        for service in self.registered:
            self.hass.services.async_remove(NOTIFY, service)
        self.registered.clear()

    async def _handle(self, call: ServiceCall) -> None:
        proxy = next((p for p in self.manager.store.proxies.values() if p["service"] == call.service), None)
        if proxy is None:
            return
        data = dict(call.data)
        message, title = data.pop("message"), data.pop("title", None)
        _LOGGER.info("Proxy notify.%s received: %s", call.service, call.data)
        self.hass.bus.async_fire(
            EVENT_PROXY,
            {
                "proxy": proxy["id"],
                "name": proxy["name"],
                "service": f"{NOTIFY}.{call.service}",
                "message": message,
                "title": title,
                "target": data.pop("target", None),
                "data": data.pop("data", None) or {},
                **({"extra": data} if data else {}),
            },
            context=call.context,
        )
        if proxy["category_id"]:
            params: dict[str, Any] = {"title": title} if title else {}
            await self.manager.async_send(
                proxy["category_id"], message, params, notification_profiles=proxy["notification_profiles"]
            )
