"""Actions: notification_subscription.send and notification_subscription.clear."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.util.yaml import load_yaml_dict

from .const import DOMAIN, SIGNAL_CHANGED
from .manager import NotificationManager, get_manager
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
        vol.Optional("notification_profile"): cv.string,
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
    manager = get_manager(hass)
    if manager is None:
        raise ServiceValidationError("Notification Subscription is not set up")
    return manager


def async_register_services(hass: HomeAssistant) -> None:
    async def handle_send(call: ServiceCall) -> ServiceResponse:
        data = dict(call.data)
        record = await _manager(hass).async_send(
            data.pop("category"),
            data.pop("message"),
            data,
            notification_profile=data.pop("notification_profile", None),
        )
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


async def async_setup_send_schema(hass: HomeAssistant, manager: NotificationManager) -> Callable[[], None]:
    """Offer the configured notification profiles as choices of the send action; kept up to date."""
    services = await hass.async_add_executor_job(load_yaml_dict, str(Path(__file__).parent / "services.yaml"))

    @callback
    def update() -> None:
        description = copy.deepcopy(services["send"])
        options = [{"value": np["id"], "label": np["name"]} for np in manager.store.notification_profiles.values()]
        description["fields"]["notification_profile"]["selector"] = {
            "select": {"mode": "dropdown", "custom_value": True, "options": options}
        }
        async_set_service_schema(hass, DOMAIN, "send", description)

    update()
    return async_dispatcher_connect(hass, SIGNAL_CHANGED, update)
