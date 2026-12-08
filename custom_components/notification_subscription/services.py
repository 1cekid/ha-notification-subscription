"""Actions: notification_subscription.send and notification_subscription.clear."""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.const import ATTR_DOMAIN, ATTR_SERVICE, EVENT_SERVICE_REGISTERED
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.util.yaml import load_yaml_dict

from .const import CLEAR_ACTION, DOMAIN, SIGNAL_CHANGED
from .manager import NotificationManager, get_manager
from .params import PARAMS, Param, coerce


def _validator(param: Param) -> Callable[[Any], Any]:
    """Validate with the catalog's own rules (params.coerce). Values often arrive as rendered
    template output, i.e. as strings."""

    def validate(value: Any) -> Any:
        try:
            return coerce(param, value)
        except (TypeError, ValueError) as err:
            raise vol.Invalid(str(err)) from err

    return validate


SEND_SCHEMA = vol.Schema(
    {
        vol.Required("category"): cv.string,
        vol.Required("message"): cv.string,
        vol.Optional("notification_profile"): vol.All(cv.ensure_list, [vol.Any(None, cv.string)]),
        vol.Optional("actions_mode", default="combine"): vol.In(["combine", "replace"]),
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
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_set_up")
    return manager


def async_register_services(hass: HomeAssistant) -> None:
    async def handle_send(call: ServiceCall) -> ServiceResponse:
        data = dict(call.data)
        record = await _manager(hass).async_send(
            data.pop("category"),
            data.pop("message"),
            data,
            notification_profiles=data.pop("notification_profile", None),
            replace_actions=data.pop("actions_mode") == "replace",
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
        await manager.async_clear({c["id"] for c in categories}, tag=call.data.get("tag"), reason=CLEAR_ACTION)

    hass.services.async_register(
        DOMAIN, "send", handle_send, schema=SEND_SCHEMA, supports_response=SupportsResponse.OPTIONAL
    )
    hass.services.async_register(DOMAIN, "clear", handle_clear, schema=CLEAR_SCHEMA)


async def async_setup_send_schema(hass: HomeAssistant, manager: NotificationManager) -> Callable[[], None]:
    """Offer the configured notification profiles and actions as choices of the send action; kept up to date."""
    services = await hass.async_add_executor_job(load_yaml_dict, str(Path(__file__).parent / "services.yaml"))

    last: list[Any] = []

    @callback
    def update() -> None:
        description = copy.deepcopy(services["send"])
        options = [{"value": np["id"], "label": np["name"]} for np in manager.store.notification_profiles.values()]
        description["fields"]["notification_profile"]["selector"] = {
            "select": {"mode": "dropdown", "multiple": True, "reorder": True, "custom_value": True, "options": options}
        }
        actions = [{"value": a["id"], "label": a["name"]} for a in manager.store.actions.values()]
        description["fields"]["actions_options"]["fields"]["actions"]["selector"] = {
            "select": {"mode": "dropdown", "multiple": True, "reorder": True, "custom_value": True, "options": actions}
        }
        if description == (last[0] if last else None):
            return
        first = not last
        last[:] = [description]
        async_set_service_schema(hass, DOMAIN, "send", description)
        if not first:
            # The frontend reloads service descriptions only when a service is (re)registered.
            hass.bus.async_fire(EVENT_SERVICE_REGISTERED, {ATTR_DOMAIN: DOMAIN, ATTR_SERVICE: "send"})

    update()
    return async_dispatcher_connect(hass, SIGNAL_CHANGED, update)
