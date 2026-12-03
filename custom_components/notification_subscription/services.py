"""Actions: notification_subscription.send and notification_subscription.clear."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .manager import NotificationManager
from .params import PARAMS, Param


def _validator(param: Param) -> Any:
    """Lenient validators: values arrive as rendered template output, i.e. often as strings."""
    if param.type == "bool":
        return cv.boolean
    if param.type == "number":
        return vol.All(vol.Coerce(float), vol.Range(min=param.minimum, max=param.maximum))
    if param.type == "select":
        return vol.All(cv.string, vol.Lower, vol.In(param.options))
    return cv.string


SEND_SCHEMA = vol.Schema(
    {
        vol.Required("category"): cv.string,
        vol.Required("message"): cv.string,
        **{vol.Optional(p.key): _validator(p) for p in PARAMS},
    }
)

CLEAR_SCHEMA = vol.Schema(
    {
        vol.Required("category"): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional("tag"): cv.string,
    }
)


def _manager(hass: HomeAssistant) -> NotificationManager:
    manager = hass.data.get(DOMAIN)
    if manager is None:
        raise ServiceValidationError("Notification Subscription is not set up")
    return manager


def async_register_services(hass: HomeAssistant) -> None:
    async def handle_send(call: ServiceCall) -> ServiceResponse:
        data = dict(call.data)
        record = await _manager(hass).async_send(data.pop("category"), data.pop("message"), data)
        if not call.return_response:
            return None
        return {
            "notification_id": record["id"],
            "category": record["category_id"],
            "tag": record["tag"],
            "deliveries": record["deliveries"],
        }

    async def handle_clear(call: ServiceCall) -> None:
        manager = _manager(hass)
        categories = manager.expand_categories(call.data["category"])
        await manager.async_clear({c["id"] for c in categories}, tag=call.data.get("tag"))

    hass.services.async_register(
        DOMAIN, "send", handle_send, schema=SEND_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(DOMAIN, "clear", handle_clear, schema=CLEAR_SCHEMA)
