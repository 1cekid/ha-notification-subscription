"""Loads the integration into a real Home Assistant core and exercises the main flow."""

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from custom_components.notification_subscription.const import DOMAIN, subscription_key
from custom_components.notification_subscription.manager import get_manager
from custom_components.notification_subscription.profiles import seed_profiles


@pytest.fixture
async def setup(hass):
    phone = async_mock_service(hass, "notify", "mobile_app_pixel")
    tv = async_mock_service(hass, "notify", "lg_tv")
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna", "device_trackers": []})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    manager = get_manager(hass)
    store = manager.store
    store.upsert("device", {"name": "Pixel", "notify_service": "notify.mobile_app_pixel", "profile_id": "android", "person_id": "person.anna"})
    store.upsert("device", {"name": "TV", "notify_service": "lg_tv", "profile_id": "lg_tv"})
    store.upsert("category", {"name": "Door", "overrides": {"importance": "high"}})
    manager.async_changed()
    await hass.async_block_till_done()
    return manager, phone, tv


async def test_entities_created_and_toggle(hass, setup):
    manager, _, _ = setup
    reg = er.async_get(hass)
    key = subscription_key("door", "person", "person.anna")
    entity_id = reg.async_get_entity_id("switch", DOMAIN, f"sub_{key}")
    assert entity_id and hass.states.get(entity_id).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": entity_id}, blocking=True)
    assert manager.store.subscriptions[key]["enabled"] is True
    assert reg.async_get_entity_id("event", DOMAIN, "category_door_event")
    assert reg.async_get_entity_id("button", DOMAIN, "category_door_clear")


async def test_send_reaches_only_subscribers_with_overrides(hass, setup):
    manager, phone, tv = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    manager.async_set_subscription(subscription_key("door", "device", next(d["id"] for d in manager.store.devices.values() if d["name"] == "TV")), True)
    event_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, "category_door_event")
    result = await hass.services.async_call(
        DOMAIN, "send",
        {"category": event_id, "message": "Open", "title": "Door", "persistent": "true", "ttl": 30, "image": "/local/x.png", "notification_profile": "critical"},
        blocking=True, return_response=True,
    )
    assert len(phone) == 1 and len(tv) == 1
    data = phone[0].data["data"]
    # category default notification profile 'Critical' (Android implementation), call ttl wins
    assert data["channel"] == "alarm_stream" and data["priority"] == "high" and data["ttl"] == 30 and data["tag"].startswith("ns-door-")
    assert tv[0].data == {"message": "Door: Open"}
    assert {d["status"] for d in result["deliveries"]} == {"sent"}
    assert any("ttl" in d["detail"] for d in result["deliveries"])  # TV ignores ttl, logged
    # persistent + clearable: tracked
    assert len(manager.store.active) == 1


async def test_clear_and_resend_on_swipe(hass, setup):
    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Open", "persistent": True}, blocking=True)
    tag = phone[0].data["data"]["tag"]
    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": tag})
    await hass.async_block_till_done()
    assert len(phone) == 2 and phone[1].data == phone[0].data  # re-sent after swipe-away
    taps = manager.store.history[-1]["taps"]
    assert [(t["type"], t["device_name"], t["person"], t["resent"]) for t in taps] == [("dismissed", "Pixel", "person.anna", True)]
    await hass.services.async_call(DOMAIN, "clear", {"category": "door"}, blocking=True)
    assert phone[-1].data == {"message": "clear_notification", "data": {"tag": tag}}
    assert not manager.store.active
    assert manager.store.history[-1]["taps"][-1]["type"] == "cleared" and manager.store.history[-1]["taps"][-1]["reason"] == "action"
    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": tag})
    await hass.async_block_till_done()
    assert phone[-1].data["message"] == "clear_notification"  # no re-send after clear


async def test_unknown_category_and_validation(hass, setup):
    from homeassistant.exceptions import ServiceValidationError
    import voluptuous as vol

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "send", {"category": "nope", "message": "x"}, blocking=True)
    # The action validates with the catalog's rules (params.coerce), like the panel does.
    for bad in ({"importance": "loud"}, {"auto_clear": "0"}, {"persistent": "maybe"}):
        with pytest.raises(vol.Invalid):
            await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", **bad}, blocking=True)


async def test_websocket_state(hass, hass_ws_client, hass_admin_user, setup):
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/get_state"})
    msg = await client.receive_json()
    assert msg["success"], msg
    assert {c["id"] for c in msg["result"]["categories"]} == {"general", "door"}
    assert len(msg["result"]["subscriptions"]) == 4  # 2 categories x (1 person + 1 standalone device)
    tv_id = next(d["id"] for d in msg["result"]["devices"] if d["name"] == "TV")
    await client.send_json({"id": 2, "type": f"{DOMAIN}/test", "category_id": "door", "message": "hi", "device_id": tv_id})
    msg = await client.receive_json()
    assert msg["success"] and [d["device_name"] for d in msg["result"]["deliveries"]] == ["TV"]  # not subscribed, still sent
    await client.send_json({"id": 3, "type": f"{DOMAIN}/delete", "kind": "profile", "item_id": "android"})
    msg = await client.receive_json()
    assert not msg["success"] and "still used" in msg["error"]["message"]


async def test_subscriber_pictures(hass, hass_ws_client, hass_admin_user, setup):
    """Persons show their picture; standalone devices their icon or a placeholder."""
    manager, _, _ = setup
    hass.states.async_set("person.anna", "home", {"friendly_name": "Anna", "entity_picture": "/local/anna.jpg"})
    client = await hass_ws_client(hass)

    async def subscribers(msg_id):
        await client.send_json({"id": msg_id, "type": f"{DOMAIN}/get_state"})
        return {s["name"]: s for s in (await client.receive_json())["result"]["subscribers"]}

    subs = await subscribers(1)
    assert subs["Anna"]["picture"] == "/local/anna.jpg"
    assert subs["TV"]["icon"] == "mdi:devices"
    tv = next(d for d in manager.store.devices.values() if d["name"] == "TV")
    manager.store.upsert("device", {**tv, "icon": "mdi:television"})
    assert (await subscribers(2))["TV"]["icon"] == "mdi:television"


async def test_notification_profile_of_call(hass, setup):
    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    manager.store.upsert("notification_profile", {"name": "Quiet"})
    android = manager.store.profiles["android"]
    manager.store.upsert("profile", {**android, "notification_profiles": {**android["notification_profiles"], "quiet": {"importance": "low"}}})
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "quiet"}, blocking=True)
    assert phone[-1].data["data"]["importance"] == "low" and "channel" not in phone[-1].data["data"]
    with pytest.raises(Exception, match="Unknown notification profile"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "nope"}, blocking=True)
    # deleting the profile removes it from the device profiles
    manager.store.delete("notification_profile", "critical")
    assert "critical" not in manager.store.profiles["android"]["notification_profiles"]


async def test_notification_profile_saves_implementations(hass, setup):
    manager, _, _ = setup
    store = manager.store
    np = store.upsert("notification_profile", {"name": "Quiet", "implementations": {"android": {"importance": "low", "title": "x", "persistent": True}, "lg_tv": {}}})
    assert store.profiles["android"]["notification_profiles"][np["id"]] == {"importance": "low", "persistent": True, "title": "x"}
    assert np["id"] not in store.profiles["lg_tv"]["notification_profiles"] and "implementations" not in np
    # Only options the device profile supports; nothing changes when one value is invalid.
    store.upsert("notification_profile", {**np, "implementations": {"lg_tv": {"importance": "low"}}})
    assert np["id"] not in store.profiles["lg_tv"]["notification_profiles"]
    with pytest.raises(ValueError):
        store.upsert("notification_profile", {**np, "implementations": {"android": {"importance": "loud"}}})
    assert store.profiles["android"]["notification_profiles"][np["id"]]["importance"] == "low"
    store.upsert("notification_profile", {**np, "implementations": {"android": {}}})
    assert np["id"] not in store.profiles["android"]["notification_profiles"]


async def test_notification_profile_makes_messages_persistent(hass, setup):
    manager, phone, _ = setup
    manager.store.upsert("notification_profile", {"name": "Action required", "implementations": {"android": {"persistent": True, "sticky": True}}})
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Done", "notification_profile": "Action required"}, blocking=True)
    assert phone[-1].data["data"]["sticky"] is True
    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": phone[-1].data["data"]["tag"]})
    await hass.async_block_till_done()
    assert len(phone) == 2  # sent again after the swipe-away


async def test_migrates_stored_data(hass, hass_storage):
    lg = seed_profiles()["lg_tv"]
    lg["options"]["title"]["field"] = "message:prefix"
    for key in ("title_template", "message_template"):
        lg.pop(key)
    hass_storage["notification_subscription"] = {"version": 7, "key": "notification_subscription", "data": {
        "profiles": {"lg_tv": lg},
    }}
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    store = get_manager(hass).store
    assert store.profiles["lg_tv"]["message_template"] == "{% if title %}{{ title }}: {% endif %}{{ message }}"
    await store.async_flush()
    assert hass_storage[DOMAIN]["version"] == 8  # migrated once, stored as the current version


async def test_send_action_offers_notification_profiles(hass, setup):
    # Read the registered description directly: async_get_all_descriptions would load the
    # descriptions of every loaded integration and depend on their optional libraries.
    from homeassistant.helpers.service import SERVICE_DESCRIPTION_CACHE

    manager, _, _ = setup
    manager.store.upsert("notification_profile", {"name": "Quiet"})
    manager.async_changed()
    description = hass.data[SERVICE_DESCRIPTION_CACHE][(DOMAIN, "send")]
    selector = description["fields"]["notification_profile"]["selector"]["select"]
    assert [o["label"] for o in selector["options"]] == ["Critical", "Quiet"]


async def test_several_notification_profiles_in_the_order_of_the_call(hass, setup):
    manager, phone, _ = setup
    store = manager.store
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    done, delegate, snooze = (store.upsert("action", {"name": n})["id"] for n in ("Done", "Delegate", "Snooze"))
    store.upsert("notification_profile", {"name": "Persist", "implementations": {"android": {"persistent": True, "importance": "low", "actions": [snooze, done]}}})
    store.upsert("notification_profile", {"name": "Chore", "implementations": {"android": {"importance": "max", "actions": [done, delegate]}}})
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": ["Persist", "chore", "persist"]}, blocking=True)
    data = phone[-1].data["data"]
    assert data["importance"] == "max"  # the later one wins, over the category's 'high' as well
    assert [b["title"] for b in data["actions"]] == ["Snooze", "Done", "Delegate"]  # combined, no duplicates
    assert store.history[-1]["notification_profiles"] == ["Persist", "Chore"]
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": ["chore", "persist"]}, blocking=True)
    assert phone[-1].data["data"]["importance"] == "low"
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Done", "Delegate", "Snooze"]


async def test_empty_notification_profile_means_none(hass, setup):
    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": ""}, blocking=True)
    assert "channel" not in phone[-1].data["data"]  # an empty value is accepted and means none


async def test_changes_survive_immediate_reload(hass, hass_storage, setup):
    """Pending delayed saves are written when the entry is unloaded."""
    manager, _, _ = setup
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    manager.store.upsert("category", {"name": "Garage"})
    manager.store.add_history({"id": "x", "message": "m"})
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert "garage" in hass_storage[DOMAIN]["data"]["categories"]
    assert get_manager(hass).store.history[-1]["id"] == "x"


async def test_deleting_category_clears_its_messages_and_timers(hass, setup):
    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Open", "auto_clear": 60}, blocking=True)
    tag = phone[-1].data["data"]["tag"]
    assert manager.store.active and manager._timers
    await manager.async_delete("category", "door")
    assert phone[-1].data == {"message": "clear_notification", "data": {"tag": tag}}  # removed from the phone
    assert not manager.store.active and not manager._timers
    assert manager.store.history[-1]["taps"][-1]["reason"] == "category_deleted"


async def test_deleting_last_device_stops_auto_clear_timer(hass, setup):
    manager, _, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Open", "auto_clear": 60}, blocking=True)
    pixel = next(d["id"] for d in manager.store.devices.values() if d["name"] == "Pixel")
    await manager.async_delete("device", pixel)
    assert not manager.store.active and not manager._timers


async def test_failing_resend_is_logged(hass, setup, caplog):
    from homeassistant.exceptions import HomeAssistantError

    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Open", "persistent": True}, blocking=True)
    tag = phone[0].data["data"]["tag"]

    async def broken(call):
        raise HomeAssistantError("phone offline")

    hass.services.async_register("notify", "mobile_app_pixel", broken)
    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": tag})
    await hass.async_block_till_done()
    assert "Re-sending to 'Pixel' failed: phone offline" in caplog.text


async def test_devices_are_notified_concurrently(hass, setup):
    """A slow device does not delay the others; deliveries keep the recipient order."""
    import asyncio

    manager, _, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    manager.async_set_subscription(subscription_key("door", "device", next(d["id"] for d in manager.store.devices.values() if d["name"] == "TV")), True)
    started, release = [], asyncio.Event()

    async def slow(call):
        started.append(call.service)
        await release.wait()

    hass.services.async_register("notify", "mobile_app_pixel", slow)
    hass.services.async_register("notify", "lg_tv", slow)
    task = hass.async_create_task(manager.async_send("door", "x", {}))
    await asyncio.sleep(0.05)
    assert sorted(started) == ["lg_tv", "mobile_app_pixel"]  # both started before either finished
    release.set()
    record = await task
    assert [d["device_name"] for d in record["deliveries"]] == [d["name"] for d in manager.store.devices.values()]


async def test_panel_url_carries_content_hash(hass, setup):
    from homeassistant.components.frontend import DATA_PANELS

    from custom_components.notification_subscription import _frontend_hash

    panel = hass.data[DATA_PANELS]["notification-subscription"]
    assert panel.config["_panel_custom"]["module_url"].endswith(f"panel.js?v={_frontend_hash()}")


async def test_actions_report_when_not_loaded(hass, setup):
    from homeassistant.exceptions import ServiceValidationError

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert get_manager(hass) is None
    with pytest.raises(ServiceValidationError, match="not set up"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x"}, blocking=True)


async def test_log_level_setting_controls_the_integration_logger(hass, setup, caplog):
    import logging

    manager, _, _ = setup
    package_logger = logging.getLogger("custom_components.notification_subscription")
    for level, expected in (("error", logging.ERROR), ("debug", logging.DEBUG), ("info", logging.INFO)):
        manager.store.update_settings({"log_level": level})
        manager.apply_log_level()
        assert package_logger.level == expected
    caplog.clear()
    await manager.async_send("door", "x", {})
    assert any(r.levelno == logging.INFO and "Notification" in r.getMessage() for r in caplog.records)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert package_logger.level == logging.NOTSET  # no leftover after unloading


async def test_websocket_test_reports_unknown_category(hass, hass_ws_client, hass_admin_user, setup):
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/test", "category_id": "nope", "message": "x"})
    msg = await client.receive_json()
    assert not msg["success"] and "Unknown notification category" in msg["error"]["message"]


# ---- manager: send, clear, auto clear, re-send ------------------------------------------


async def _subscribe_anna(manager):
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)


async def test_auto_clear_fires_after_its_time(hass, setup):
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed
    from homeassistant.util import dt as dt_util

    manager, phone, _ = setup
    await _subscribe_anna(manager)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "auto_clear": 30}, blocking=True)
    tag = phone[-1].data["data"]["tag"]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert phone[-1].data == {"message": "clear_notification", "data": {"tag": tag}}
    assert not manager.store.active


async def test_auto_clear_timer_restored_after_reload(hass, setup):
    from datetime import timedelta

    from pytest_homeassistant_custom_component.common import async_fire_time_changed
    from homeassistant.util import dt as dt_util

    manager, phone, _ = setup
    await _subscribe_anna(manager)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "auto_clear": 30}, blocking=True)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert phone[-1].data["message"] == "clear_notification"
    assert not get_manager(hass).store.active


async def test_same_tag_replaces_older_message(hass, setup):
    manager, _, _ = setup
    await _subscribe_anna(manager)
    for text in ("first", "second"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": text, "tag": "door", "persistent": True}, blocking=True)
    assert len(manager.store.active) == 1
    only = next(iter(manager.store.active.values()))
    assert next(iter(only["devices"].values()))["payload"]["message"] == "second"


async def test_clear_by_tag_keeps_other_messages(hass, setup):
    manager, _, _ = setup
    await _subscribe_anna(manager)
    for tag in ("a", "b"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": tag, "tag": tag, "persistent": True}, blocking=True)
    await hass.services.async_call(DOMAIN, "clear", {"category": "door", "tag": "a"}, blocking=True)
    assert [a["tag"] for a in manager.store.active.values()] == ["b"]


async def test_failed_delivery_is_recorded(hass, setup):
    from homeassistant.exceptions import HomeAssistantError

    manager, _, _ = setup
    await _subscribe_anna(manager)

    async def broken(call):
        raise HomeAssistantError("offline")

    hass.services.async_register("notify", "mobile_app_pixel", broken)
    record = await manager.async_send("door", "x", {"persistent": True})
    assert record["deliveries"][0]["status"] == "failed" and record["deliveries"][0]["detail"] == "offline"
    assert not manager.store.active  # nothing to clear or re-send
    assert manager.store.history[-1]["id"] == record["id"]


def _app_device(hass, app_id):
    """A companion app device: the app reports app_id, its mobile_app registry identifier."""
    from homeassistant.helpers import device_registry as dr

    entry = MockConfigEntry(domain="mobile_app", data={"device_id": app_id})
    entry.add_to_hass(hass)
    return dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={("mobile_app", app_id)}).id


async def test_resend_goes_only_to_the_device_that_dismissed(hass, setup):
    manager, phone, _ = setup
    tablet = async_mock_service(hass, "notify", "mobile_app_tablet")
    pixel = next(d for d in manager.store.devices.values() if d["name"] == "Pixel")
    manager.store.upsert("device", {**pixel, "ha_device_id": _app_device(hass, "app-pixel")})
    manager.store.upsert("device", {"name": "Tablet", "notify_service": "mobile_app_tablet", "profile_id": "android", "person_id": "person.anna", "ha_device_id": _app_device(hass, "app-tablet")})
    manager.async_changed()
    await _subscribe_anna(manager)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "persistent": True}, blocking=True)
    tag = phone[-1].data["data"]["tag"]
    assert len(phone) == 1 and len(tablet) == 1

    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": tag, "device_id": "app-tablet"})
    await hass.async_block_till_done()
    assert len(phone) == 1 and len(tablet) == 2

    # Unknown dismissing device with several recipients: no guessing, nothing re-sent.
    hass.bus.async_fire("mobile_app_notification_cleared", {"tag": tag})
    await hass.async_block_till_done()
    assert len(phone) == 1 and len(tablet) == 2
    taps = manager.store.history[-1]["taps"]
    assert [(t["device_name"], t["resent"]) for t in taps] == [("Tablet", True), ("", False)]


# ---- device registry ---------------------------------------------------------------------


def _our_devices(hass):
    from homeassistant.helpers import device_registry as dr

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    return {ident for d in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id) for _, ident in d.identifiers}


async def test_devices_of_deleted_category_and_subscriber_are_removed(hass, setup):
    """Issue #5: deleting a category (or the last device of a subscriber) removes its HA device."""
    manager, _, _ = setup
    assert {"category:door", "device:" + next(d["id"] for d in manager.store.devices.values() if d["name"] == "TV")} <= _our_devices(hass)
    await manager.async_delete("category", "door")
    await hass.async_block_till_done()
    assert "category:door" not in _our_devices(hass)
    tv = next(d["id"] for d in manager.store.devices.values() if d["name"] == "TV")
    await manager.async_delete("device", tv)
    await hass.async_block_till_done()
    assert f"device:{tv}" not in _our_devices(hass)
    assert {"hub", "category:general", "person:person.anna"} <= _our_devices(hass)


async def test_leftover_devices_removed_on_start_and_deletable(hass, setup):
    from homeassistant.helpers import device_registry as dr
    from custom_components.notification_subscription import async_remove_config_entry_device

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    registry = dr.async_get(hass)
    stale = registry.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, "category:old")})
    hub = registry.async_get_device_by_identifier((DOMAIN, "hub"), entry.entry_id)
    assert await async_remove_config_entry_device(hass, entry, stale)  # may be deleted in the UI
    assert not await async_remove_config_entry_device(hass, entry, hub)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(stale.id) is None  # removed when loading


async def test_devices_grouped_in_subentries(hass, setup):
    """Issue #6: categories and subscribers are separate subentries on the integration page."""
    from homeassistant.helpers import device_registry as dr

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    subentries = {s.unique_id: s.subentry_id for s in entry.subentries.values()}
    assert set(subentries) == {"categories", "subscribers"}
    registry = dr.async_get(hass)

    def subentry_of(identifier):
        return registry.async_get_device_by_identifier((DOMAIN, identifier), entry.entry_id).config_subentry_id

    assert subentry_of("category:door") == subentries["categories"]
    assert subentry_of("person:person.anna") == subentries["subscribers"]
    assert subentry_of("hub") is None


async def test_existing_devices_moved_into_subentries(hass, setup):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    dev_reg, ent_reg = dr.async_get(hass), er.async_get(hass)
    old = dev_reg.async_get_device_by_identifier((DOMAIN, "category:general"), entry.entry_id)
    target = next(s.subentry_id for s in entry.subentries.values() if s.unique_id == "categories")
    # Simulate 0.4: entity and device without subentry.
    event_id = ent_reg.async_get_entity_id("event", DOMAIN, "category_general_event")
    ent_reg.async_update_entity(event_id, config_subentry_id=None)
    dev_reg.async_update_device(old.id, new_config_subentry_id=None)
    assert dev_reg.async_get(old.id).config_subentry_id is None
    ent_reg.async_update_entity(event_id, name="My door event")  # user customization must survive
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert dev_reg.async_get(old.id).config_subentry_id == target
    moved = ent_reg.async_get(event_id)
    assert moved.config_subentry_id == target and moved.name == "My door event"


async def test_deleted_subentry_is_recreated(hass, setup):
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    categories = next(s for s in entry.subentries.values() if s.unique_id == "categories")
    hass.config_entries.async_remove_subentry(entry, categories.subentry_id)
    await hass.async_block_till_done()
    assert {s.unique_id for s in entry.subentries.values()} == {"categories", "subscribers"}
    assert er.async_get(hass).async_get_entity_id("event", DOMAIN, "category_door_event")


async def test_action_crud_and_validation(hass, setup):
    manager, _, _ = setup
    store = manager.store
    action = store.upsert("action", {"name": "Open door", "type": "event", "clear": True,
                                     "ha_action": [{"action": "light.turn_on"}], "visible_to": ["person.anna"]})
    assert action["id"] == "open_door" and action["uri"] is None and action["clear"] is True
    with pytest.raises(ValueError, match="uri"):
        store.upsert("action", {"name": "Camera", "type": "uri"})
    with pytest.raises(ValueError, match="invalid action"):
        store.upsert("action", {"name": "Broken", "ha_action": [{"no_such_key": 1}]})
    with pytest.raises(ValueError, match="type"):
        store.upsert("action", {"name": "Odd", "type": "sms"})
    store.upsert("notification_profile", {"id": "critical", "name": "Critical", "implementations": {"android": {"actions": ["open_door"]}}})
    store.delete("action", "open_door")
    assert "actions" not in store.profiles["android"]["notification_profiles"]["critical"]
    with pytest.raises(ValueError, match="nope"):
        store.upsert("notification_profile", {"id": "critical", "name": "Critical", "implementations": {"android": {"actions": ["nope"]}}})


def _actions(store, *specs):
    return [store.upsert("action", spec)["id"] for spec in specs]


async def test_send_with_profile_actions_filtered_and_limited(hass, setup):
    manager, phone, tv = setup
    store = manager.store
    tv_id = next(d["id"] for d in store.devices.values() if d["name"] == "TV")
    ids = _actions(
        store,
        {"name": "Open", "clear": True},
        {"name": "Admin only", "visible_to": ["person.bob"]},
        {"name": "Camera", "type": "uri", "uri": "/lovelace/cam"},
        {"name": "Answer", "type": "reply"},
        {"name": "Snooze"},
    )
    store.profiles["android"]["notification_profiles"]["critical"]["actions"] = ids
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    manager.async_set_subscription(subscription_key("door", "device", tv_id), True)
    result = await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Bell", "notification_profile": "critical"}, blocking=True, return_response=True)
    buttons = phone[0].data["data"]["actions"]
    assert [b["title"] for b in buttons] == ["Open", "Camera", "Answer"]
    assert buttons[1] == {"action": "URI", "title": "Camera", "uri": "/lovelace/cam"}
    assert buttons[2]["behavior"] == "textInput" and buttons[0]["action"].startswith("NS_")
    assert phone[0].data["data"]["tag"].startswith("ns-door-")  # 'clear everywhere' needs the tag
    pixel, tv_delivery = sorted(result["deliveries"], key=lambda d: d["device_name"])
    assert "Admin only" in pixel["detail"] and "limit of 3: Snooze" in pixel["detail"]
    assert "actions" not in tv[0].data.get("data", {}) and "actions" not in tv_delivery["detail"]  # Basic has none
    # URL buttons report nothing back, so only the other two are tracked
    assert len(store.buttons) == 2


async def test_actions_of_call_add_to_the_other_layers(hass, setup):
    manager, phone, _ = setup
    store = manager.store
    open_, snooze, done = _actions(store, {"name": "Open"}, {"name": "Snooze"}, {"name": "Done"})
    store.categories["door"]["overrides"]["actions"] = [done]  # old data: categories add no buttons
    store.profiles["android"]["notification_profiles"]["critical"]["actions"] = [snooze, open_]
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "critical", "actions": ["Done", "open"]}, blocking=True)
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Snooze", "Open", "Done"]
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "critical", "actions": []}, blocking=True)
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Snooze", "Open"]
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x"}, blocking=True)
    assert "actions" not in phone[-1].data["data"]
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "critical", "actions": ["Done"], "actions_mode": "replace"}, blocking=True)
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Done"]
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "notification_profile": "critical", "actions_mode": "replace"}, blocking=True)
    assert "actions" not in phone[-1].data["data"]
    with pytest.raises(ServiceValidationError, match="Unknown action"):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "actions": ["nope"]}, blocking=True)


async def test_send_action_offers_actions_in_order(hass, setup):
    manager, _, _ = setup
    _actions(manager.store, {"name": "Open"})
    manager.async_changed()
    from homeassistant.helpers.service import SERVICE_DESCRIPTION_CACHE

    selector = hass.data[SERVICE_DESCRIPTION_CACHE][(DOMAIN, "send")]["fields"]["actions_options"]["fields"]["actions"]["selector"]["select"]
    assert selector["reorder"] and selector["multiple"] and selector["options"] == [{"value": "open", "label": "Open"}]


async def _send_with_button(hass, manager, phone, **action):
    store = manager.store
    store.devices[next(iter(store.devices))]["ha_device_id"] = _app_device(hass, "app-pixel")
    action_id = store.upsert("action", {"name": "Open", **action})["id"]
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Bell", "actions": [action_id]}, blocking=True)
    return phone[-1].data["data"]["actions"][0]["action"]


async def test_tapping_a_button_fires_event_runs_action_and_clears(hass, setup):
    manager, phone, _ = setup
    calls = async_mock_service(hass, "test", "opened")
    key = await _send_with_button(hass, manager, phone, type="reply", clear=True, ha_action=[
        {"action": "test.opened", "data": {"who": "{{ person }}", "text": "{{ reply_text }}", "msg": "{{ message }}"}}])
    tag = phone[-1].data["data"]["tag"]
    event_id = er.async_get(hass).async_get_entity_id("event", DOMAIN, "category_door_event")
    fired = []
    async_track_state_change_event(hass, event_id, callback(lambda ev: fired.append(ev.data["new_state"])))
    hass.bus.async_fire("mobile_app_notification_action", {"action": key, "tag": tag, "reply_text": "on my way", "device_id": "app-pixel"})
    await hass.async_block_till_done()
    assert [x.attributes["event_type"] for x in fired] == ["action", "cleared"]
    state = fired[0]
    assert state.attributes["action"] == "open" and state.attributes["person"] == "person.anna"
    assert state.attributes["reply_text"] == "on my way" and state.attributes["device"] == "Pixel"
    assert calls[0].data == {"who": "person.anna", "text": "on my way", "msg": "Bell"}
    assert phone[-1].data == {"message": "clear_notification", "data": {"tag": tag}}
    assert not manager.store.active and not manager.store.buttons
    tap = manager.store.history[-1]["taps"][0]
    assert tap["action_name"] == "Open" and tap["device_name"] == "Pixel" and tap["person"] == "person.anna"
    assert tap["status"] == "ok" and tap["cleared"] is True and tap["reply_text"] == "on my way"


async def test_foreign_or_unknown_buttons_are_rejected(hass, setup, caplog):
    manager, phone, _ = setup
    calls = async_mock_service(hass, "test", "opened")
    key = await _send_with_button(hass, manager, phone, ha_action=[{"action": "test.opened"}])
    hass.bus.async_fire("mobile_app_notification_action", {"action": key, "device_id": "someone-else"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "NS_guessed"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "OTHER_INTEGRATION"})
    await hass.async_block_till_done()
    assert not calls
    assert "reported by another device" in caplog.text and "unknown or expired action button NS_guessed" in caplog.text
    assert "OTHER_INTEGRATION" not in caplog.text
    # permission withdrawn after sending
    manager.store.actions["open"]["visible_to"] = ["person.bob"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": key, "device_id": "app-pixel"})
    await hass.async_block_till_done()
    assert not calls and "may no longer use it" in caplog.text
    taps = manager.store.history[-1]["taps"]
    assert [t["status"] for t in taps] == ["rejected", "rejected"]  # unknown tokens have no message
    assert "someone-else" in taps[0]["detail"]


async def test_failing_ha_action_is_noted_on_the_tap(hass, setup):
    manager, phone, _ = setup
    key = await _send_with_button(hass, manager, phone, ha_action=[{"action": "test.missing"}])
    hass.bus.async_fire("mobile_app_notification_action", {"action": key, "device_id": "app-pixel"})
    await hass.async_block_till_done()
    tap = manager.store.history[-1]["taps"][0]
    assert tap["status"] == "failed" and "test.missing" in tap["detail"]


async def test_frontend_told_when_send_choices_change(hass, setup):
    from pytest_homeassistant_custom_component.common import async_capture_events

    manager, _, _ = setup
    events = async_capture_events(hass, "service_registered")
    manager.async_changed()  # nothing changed for the send action
    await hass.async_block_till_done()
    assert not events
    manager.store.upsert("action", {"name": "Open"})
    manager.async_changed()
    await hass.async_block_till_done()
    assert [e.data for e in events] == [{"domain": DOMAIN, "service": "send"}]


async def test_script_from_the_blueprint_gets_the_values_of_the_notification(hass, setup):
    from pathlib import Path

    from homeassistant.setup import async_setup_component

    manager, phone, _ = setup
    blueprint = Path(hass.config.path("blueprints", "script", DOMAIN, "notification_action.yaml"))
    assert blueprint.is_file()  # installed when the integration is set up
    assert await async_setup_component(hass, "script", {"script": {"delegate": {"use_blueprint": {
        "path": f"{DOMAIN}/notification_action.yaml",
        "input": {"actions": [{"event": "delegated", "event_data": {"m": "{{ message }}", "p": "{{ person }}", "r": "{{ reply_text }}"}}]},
    }}}})
    fired = []
    hass.bus.async_listen("delegated", lambda ev: fired.append(ev.data))
    manager.store.devices[next(iter(manager.store.devices))]["ha_device_id"] = _app_device(hass, "app-pixel")
    action_id = manager.store.upsert("action", {"name": "Delegate to the kids", "title": "Delegate", "type": "reply", "ha_action": [
        {"action": "script.delegate", "data": {"message": "{{ message }}", "person": "{{ person }}", "reply_text": "{{ reply_text }}"}}]})["id"]
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "Laundry {{ done }}", "actions": [action_id]}, blocking=True)
    button = phone[-1].data["data"]["actions"][0]
    assert button["title"] == "Delegate"  # the button text, not the name
    key = button["action"]
    hass.bus.async_fire("mobile_app_notification_action", {"action": key, "reply_text": "ok", "device_id": "app-pixel"})
    await hass.async_block_till_done()
    assert fired == [{"m": "Laundry {{ done }}", "p": "person.anna", "r": "ok"}]  # the message is not rendered twice
    assert manager.store.history[-1]["taps"][0]["status"] == "ok"


async def test_panel_test_message_can_replace_the_action_buttons(hass, hass_ws_client, hass_admin_user, setup):
    manager, phone, _ = setup
    store = manager.store
    snooze, done = _actions(store, {"name": "Snooze"}, {"name": "Done"})
    store.profiles["android"]["notification_profiles"]["critical"]["actions"] = [snooze]
    pixel = next(d["id"] for d in store.devices.values() if d["name"] == "Pixel")
    client = await hass_ws_client(hass)
    base = {"type": f"{DOMAIN}/test", "category_id": "door", "message": "hi", "device_id": pixel, "notification_profiles": ["critical"]}
    await client.send_json({"id": 1, **base, "params": {"actions": [done]}})
    assert (await client.receive_json())["success"]
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Snooze", "Done"]
    await client.send_json({"id": 2, **base, "params": {"actions": [done]}, "replace_actions": True})
    assert (await client.receive_json())["success"]
    assert [b["title"] for b in phone[-1].data["data"]["actions"]] == ["Done"]
    await client.send_json({"id": 3, **base, "replace_actions": True})
    assert (await client.receive_json())["success"]
    assert "actions" not in phone[-1].data["data"]


async def test_proxy_notify_service_fires_event_and_runs_the_action(hass, setup):
    manager, phone, _ = setup
    store = manager.store
    events, ran = [], async_mock_service(hass, "test", "ran")
    hass.bus.async_listen(f"{DOMAIN}_proxy", lambda ev: events.append(ev.data))
    store.upsert("proxy", {"name": "Kid 1", "service": "notify.kid1_proxy"})
    manager.async_changed()
    assert hass.services.has_service("notify", "kid1_proxy")
    sent = {"message": "Chore", "title": "TaskMate", "data": {"tag": "x", "actions": [{"action": "A"}]}}
    await hass.services.async_call("notify", "kid1_proxy", sent, blocking=True)
    assert events == [{"proxy": "kid_1", "name": "Kid 1", "service": "notify.kid1_proxy", "target": None, **sent}]
    assert not phone  # only the event
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "script", {"script": {"map_kid": {"use_blueprint": {
        "path": f"{DOMAIN}/notification_proxy.yaml",
        "input": {"actions": [{"action": "notification_subscription.send", "data": {
            "category": "door", "message": "{{ message }}", "title": "{{ title }}", "tag": "{{ data.tag }}"}}]},
    }}}})
    store.upsert("proxy", {"id": "kid_1", "name": "Kid 1", "service": "kid1_proxy", "ha_action": [
        {"action": "script.map_kid", "data": {"message": "{{ message }}", "title": "{{ title }}", "data": "{{ data }}"}},
        {"action": "test.ran", "data": {"tag": "{{ data.tag }}"}}]})
    await hass.services.async_call("notify", "kid1_proxy", sent, blocking=True)
    assert phone[-1].data["message"] == "Chore" and phone[-1].data["title"] == "TaskMate"
    assert phone[-1].data["data"]["tag"] == "x" and ran[-1].data == {"tag": "x"}
    with pytest.raises(ValueError, match="proxy"):
        store.upsert("device", {"name": "Loop", "notify_service": "kid1_proxy", "profile_id": "android"})
    with pytest.raises(ValueError, match="device"):
        store.upsert("proxy", {"name": "Taken", "service": "mobile_app_pixel"})
    await manager.async_delete("proxy", "kid_1")
    assert not hass.services.has_service("notify", "kid1_proxy")


async def test_media_picker_values_are_sent_as_urls(hass, setup):
    from unittest.mock import AsyncMock, patch

    from homeassistant.components.media_source import PlayMedia

    manager, phone, _ = setup
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    picked = {"media_content_id": "media-source://media_source/local/door.jpg", "media_content_type": "image/jpeg"}
    with patch("homeassistant.components.media_source.async_resolve_media",
               AsyncMock(return_value=PlayMedia("/media/local/door.jpg?authSig=x", "image/jpeg"))):
        await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "x", "image": picked, "color": [0, 128, 255]}, blocking=True)
    assert phone[-1].data["data"]["image"] == "/media/local/door.jpg?authSig=x"
    assert phone[-1].data["data"]["color"] == "#0080ff"


async def test_shipped_device_profile_can_be_reset(hass, hass_ws_client, hass_admin_user, setup):
    manager, _, _ = setup
    store = manager.store
    store.upsert("notification_profile", {"name": "Quiet", "implementations": {"android": {"importance": "low"}}})
    android = store.profiles["android"]
    android["name"] = "Fiddled"
    android["options"]["title"]["enabled"] = False
    android["notification_profiles"]["critical"] = {"ttl": 5}
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/reset_profile", "profile_id": "android"})
    msg = await client.receive_json()
    assert msg["success"], msg
    android = store.profiles["android"]
    assert android["name"] == "Android" and android["options"]["title"]["enabled"]
    assert android["notification_profiles"]["critical"]["channel"] == "alarm_stream"  # shipped implementation
    assert android["notification_profiles"]["quiet"] == {"importance": "low"}  # own ones are kept
    with pytest.raises(ValueError, match="shipped"):
        store.reset_profile(store.upsert("profile", {"name": "Mine", "options": {}})["id"])


async def test_device_profile_templates(hass, setup):
    manager, phone, tv = setup
    store = manager.store
    tv_id = next(d["id"] for d in store.devices.values() if d["name"] == "TV")
    manager.async_set_subscription(subscription_key("door", "person", "person.anna"), True)
    manager.async_set_subscription(subscription_key("door", "device", tv_id), True)
    store.profiles["android"]["title_template"] = "{{ category }} · {{ title }}"
    store.profiles["android"]["message_template"] = "{{ broken"
    await hass.services.async_call(DOMAIN, "send", {"category": "door", "message": "open", "title": "Front"}, blocking=True)
    assert phone[-1].data["title"] == "Door · Front" and phone[-1].data["message"] == "open"  # failed template: plain message
    assert tv[-1].data["message"] == "Front: open"  # Basic puts the title in front
    pixel = next(d for d in store.history[-1]["deliveries"] if d["device_name"] == "Pixel")
    assert "template error" in pixel["detail"]
