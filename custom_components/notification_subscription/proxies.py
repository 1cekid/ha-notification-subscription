"""Proxy notify services: other integrations send to notify.<name>; we pass it on.

Every call fires EVENT_PROXY with everything that came in (message, title, target, data) and runs
the proxy's Home Assistant action with the same values, so they can map it.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, EVENT_PROXY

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
        variables = {
            "proxy": proxy["id"],
            "name": proxy["name"],
            "service": f"{NOTIFY}.{call.service}",
            "message": data.pop("message"),
            "title": data.pop("title", None),
            "target": data.pop("target", None),
            "data": data.pop("data", None) or {},
            **({"extra": data} if data else {}),
        }
        _LOGGER.info("Proxy notify.%s received: %s", call.service, dict(call.data))
        self.hass.bus.async_fire(EVENT_PROXY, variables, context=call.context)
        try:
            await self.manager.async_run_ha_action(proxy, variables, call.context)
        except (vol.Invalid, HomeAssistantError) as err:
            _LOGGER.error("Proxy notify.%s: action failed: %s", call.service, err)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="proxy_action_failed",
                translation_placeholders={"service": call.service, "error": str(err)},
            ) from err
