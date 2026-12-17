"""Config flow, diagnostics and translated entity names (Home Assistant quality scale)."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError

from custom_components.notification_subscription.const import DOMAIN, subscription_key
from custom_components.notification_subscription.diagnostics import async_get_config_entry_diagnostics
from custom_components.notification_subscription.manager import get_manager


async def test_config_flow_creates_one_entry(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["data"] == {}
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "single_instance_allowed"


@pytest.fixture
async def entry(hass):
    async_mock_service(hass, "notify", "mobile_app_pixel")
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna", "device_trackers": []})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    store = get_manager(hass).store
    store.upsert("device", {"name": "Pixel", "notify_service": "notify.mobile_app_pixel", "profile_id": "android", "person_id": "person.anna"})
    store.upsert("category", {"name": "Door"})
    get_manager(hass).async_changed()
    await hass.async_block_till_done()
    return entry


async def test_diagnostics_leave_out_message_texts(hass, entry):
    get_manager(hass).async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "secret", "title": "private"}, blocking=True)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "door" in diag["configuration"]["categories"] and diag["history_size"] == 1
    assert "secret" not in str(diag) and "private" not in str(diag)


async def test_entity_names_are_translated(hass, entry):
    assert hass.states.get("event.category_door_notification").name == "Category Door Notification"
    assert hass.states.get("button.category_door_clear").name == "Category Door Clear"
    assert hass.states.get("sensor.notification_subscription_last_notification")


async def test_errors_are_translated(hass, entry):
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "send", {"category": "nope", "message": "x"}, blocking=True)
    assert err.value.translation_key == "unknown_category" and str(err.value) == "Unknown notification category: nope"


async def test_unloading_removes_the_panel_and_stops(hass, entry):
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED
    with pytest.raises(ServiceValidationError, match="not set up"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x"}, blocking=True)


async def test_clear_button_and_failing_proxy(hass, entry):
    from homeassistant.exceptions import HomeAssistantError

    manager = get_manager(hass)
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "persistent": True}, blocking=True)
    assert manager.store.active
    await hass.services.async_call("button", "press", {"entity_id": "button.category_door_clear"}, blocking=True)
    assert not manager.store.active
    manager.store.upsert("proxy", {"name": "Kid", "service": "kid_proxy", "ha_action": [{"action": "test.missing"}]})
    manager.async_changed()
    with pytest.raises(HomeAssistantError, match="notify.kid_proxy"):
        await hass.services.async_call("notify", "kid_proxy", {"message": "m"}, blocking=True)
    await manager.async_delete("proxy", "kid")
    manager.async_changed()
    assert not hass.services.has_service("notify", "kid_proxy")


async def test_panel_settings_and_errors(hass, hass_ws_client, hass_admin_user, entry):
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/update_settings", "settings": {"log_level": "debug"}})
    assert (await client.receive_json())["result"]["log_level"] == "debug"
    await client.send_json({"id": 2, "type": f"{DOMAIN}/upsert", "kind": "device", "item": {"name": "X"}})
    response = await client.receive_json()
    assert not response["success"] and "notify_service" in response["error"]["message"]


async def test_debug_log_follows_a_message(hass, entry, caplog):
    import logging

    caplog.set_level(logging.DEBUG, logger="custom_components.notification_subscription")
    manager = get_manager(hass)
    pixel = next(iter(manager.store.devices))
    manager.store.profiles["android"]["title_template"] = "! {{ title }}"
    await manager.async_send("door", "hi", {"title": "T"}, only_device=pixel)
    text = caplog.text
    assert "Send requested: category='door' message='hi'" in text and "test to device" in text
    assert "Test " in text and "-> notify.mobile_app_pixel" in text and "delivered to 'Pixel'" in text
    assert "Template '! {{ title }}' -> '! T'" in text
