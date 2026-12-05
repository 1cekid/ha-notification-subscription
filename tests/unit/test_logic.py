import copy

import pytest

from custom_components.notification_subscription import migrations, params, profiles, resolver
from custom_components.notification_subscription.const import subscription_key

SEED = profiles.seed_profiles()
ANDROID, LG = SEED["android"], SEED["lg_tv"]


def sub(cat, typ, sid, enabled=True):
    return {subscription_key(cat, typ, sid): {"category_id": cat, "subscriber_type": typ, "subscriber_id": sid, "enabled": enabled}}


DEVICES = {
    "a": {"id": "a", "enabled": True, "person_id": "person.anna"},
    "b": {"id": "b", "enabled": True, "person_id": "person.anna"},
    "c": {"id": "c", "enabled": False, "person_id": "person.anna"},
    "tv": {"id": "tv", "enabled": True, "person_id": None},
    "x": {"id": "x", "enabled": True, "person_id": "person.bob"},
}


def ids(devs):
    return sorted(d["id"] for d in devs)


def test_person_subscription_reaches_all_enabled_devices():
    subs = {**sub("door", "person", "person.anna"), **sub("door", "person", "person.bob", False)}
    assert ids(resolver.resolve_recipients("door", DEVICES, subs)) == ["a", "b"]


def test_standalone_device_subscription():
    subs = {**sub("door", "device", "tv"), **sub("fire", "person", "person.anna")}
    assert ids(resolver.resolve_recipients("door", DEVICES, subs)) == ["tv"]


def test_order_device_category_notification_profile_call():
    # device default priority=high < category < notification profile (critical: channel, ttl 0) < call
    eff, ignored = resolver.effective_params(ANDROID, {"ttl": 60, "channel": "cat"}, {"importance": "max"}, "critical")
    assert eff["priority"] == "high" and eff["ttl"] == 0 and eff["channel"] == "alarm_stream" and eff["importance"] == "max"
    assert ignored == []
    eff, _ = resolver.effective_params(ANDROID, {"ttl": 60}, {}, None)
    assert eff["ttl"] == 60 and "channel" not in eff


def test_unsupported_reported_only_when_asked_for():
    # LG does not implement 'critical': nothing applied, nothing reported for it
    eff, ignored = resolver.effective_params(LG, {"channel": "x"}, {"title": "t", "persistent": False, "ttl": 0}, "critical")
    assert eff == {"title": "t"}
    assert ignored == ["channel", "ttl"]


def test_android_payload_generic_fields_and_tts():
    eff, _ = resolver.effective_params(ANDROID, {}, {"tts": True, "tts_stream": "alarm_stream_max", "tag": "t", "title": "T"}, "critical")
    p = profiles.build_payload(ANDROID, eff, "hi")
    assert p == {
        "message": "TTS",
        "title": "T",
        "data": {"tts_text": "hi", "media_stream": "alarm_stream_max", "tag": "t", "channel": "alarm_stream",
                 "importance": "high", "ttl": 0, "priority": "high"},
    }


def test_persistent_and_clear():
    eff, _ = resolver.effective_params(ANDROID, {}, {"persistent": True})
    assert "sticky" not in profiles.build_payload(ANDROID, eff, "m").get("data", {})  # no implied sticky any more
    assert profiles.build_clear(ANDROID, "t") == {"message": "clear_notification", "data": {"tag": "t"}}
    assert profiles.can_resend(ANDROID) and not profiles.can_clear(LG)


def test_lg_tv_prefix_and_icon_field():
    eff, _ = resolver.effective_params(LG, {}, {"title": "T", "image": "http://x/i.png"})
    assert profiles.build_payload(LG, eff, "m") == {"message": "T: m", "data": {"icon": "http://x/i.png"}}


def test_sanitize_profile_validates_fields_and_notification_profiles():
    item = {**ANDROID, "options": {**ANDROID["options"], "ttl": {"enabled": True, "field": "data.ttl", "default": "30"}}}
    clean = profiles.sanitize_profile(item)
    assert clean["options"]["ttl"]["default"] == 30
    bad = {**ANDROID, "options": {**ANDROID["options"], "ttl": {"enabled": True, "field": "message", "default": None}}}
    with pytest.raises(ValueError):
        profiles.sanitize_profile(bad)
    lg = profiles.sanitize_profile({**LG, "notification_profiles": {"critical": {"channel": "x", "title": "Alarm"}, "gone": {"title": "x"}}}, {"critical"})
    assert lg["notification_profiles"] == {"critical": {"title": "Alarm"}}  # channel unsupported, unknown profile dropped
    assert profiles.sanitize_profile({**LG, "notification_profiles": {"critical": {"channel": "x"}}})["notification_profiles"] == {}


def test_migrate_v1_type_profile_of_0_1():
    data = migrations.migrate(1, {"profiles": {"android": {"id": "android", "name": "Android (phone/tablet)", "type": "android", "defaults": {}}}})
    up = data["profiles"]["android"]
    assert up["name"] == "Android" and "type" not in up and up["options"]["ttl"]["enabled"]
    assert data["notification_profiles"]["critical"]["name"] == "Critical"


def test_migrate_v1_presets_and_critical_of_0_2():
    old = {**profiles.seed_profiles()["android"]}
    old.pop("notification_profiles")
    old["presets"] = {"critical": {"channel": "alarm_stream", "ttl": 0}, "persistent": {"sticky": True}}
    old["options"] = {**old["options"], "critical": {"enabled": True, "field": None, "default": None}}
    data = migrations.migrate(1, {
        "profiles": {"android": old},
        "categories": {"door": {"id": "door", "overrides": {"critical": "on", "ttl": 5}}, "info": {"id": "info", "overrides": {}}},
    })
    up = data["profiles"]["android"]
    assert up["notification_profiles"] == {"critical": {"channel": "alarm_stream", "ttl": 0}}
    assert "presets" not in up and "critical" not in up["options"]
    assert data["categories"]["door"] == {"id": "door", "overrides": {"ttl": 5}, "notification_profile_id": "critical", "actions": []}
    assert data["categories"]["info"]["notification_profile_id"] is None


def test_migrate_v1_data_of_0_3_is_unchanged():
    """0.3 stored its new format still as version 1."""
    current = {
        "profiles": profiles.seed_profiles(),
        "notification_profiles": {"critical": {"id": "critical", "name": "Kritisch", "icon": "mdi:alert"}},
        "categories": {"door": {"id": "door", "overrides": {"ttl": 5}, "notification_profile_id": "critical"}},
    }
    assert migrations.migrate(1, copy.deepcopy(current)) == migrations.migrate(2, copy.deepcopy(current))


def test_migrate_v2_adds_action_buttons():
    old = {"profiles": {"android": {"id": "android"}, "tv": {"id": "tv"}}, "categories": {"door": {"id": "door"}}}
    data = migrations.migrate(2, old)
    assert data["profiles"]["android"]["actions"] is True and data["profiles"]["tv"]["actions"] is False
    assert data["categories"]["door"]["actions"] == [] and data["actions"] == {}


def test_migrate_v3_adds_ios_profile_once():
    data = migrations.migrate(3, {"profiles": {"android": {"id": "android"}}})
    assert data["profiles"]["ios"]["name"] == "iOS" and data["profiles"]["ios"]["actions"] is True
    own = {"id": "ios", "name": "My iPhone profile"}
    assert migrations.migrate(3, {"profiles": {"ios": own}})["profiles"]["ios"] is own


def test_ios_payload():
    ios = SEED["ios"]
    eff, ignored = resolver.effective_params(ios, {}, {"title": "T", "url": "/lovelace/x", "tag": "door", "priority": "high", "persistent": True})
    assert profiles.build_payload(ios, eff, "Hi") == {"message": "Hi", "title": "T", "data": {"url": "/lovelace/x", "tag": "door"}}
    assert ignored == ["persistent", "priority"] and not profiles.can_resend(ios) and profiles.can_clear(ios)


def test_migrate_v4_renames_lg_tv_to_basic():
    assert migrations.migrate(4, {"profiles": {"lg_tv": {"name": "LG TV"}}})["profiles"]["lg_tv"]["name"] == "Basic"
    assert migrations.migrate(4, {"profiles": {"lg_tv": {"name": "Wohnzimmer"}}})["profiles"]["lg_tv"]["name"] == "Wohnzimmer"


def test_migrate_current_version_does_nothing():
    data = {"profiles": {}}
    assert migrations.migrate(5, data) is data


def test_normalize_profile_follows_the_catalog():
    profile = {"options": {"gone": {"enabled": True}, "ttl": {"enabled": True, "field": "data.ttl", "default": 1}}}
    out = profiles.normalize_profile(profile)
    assert "gone" not in out["options"] and out["options"]["ttl"]["default"] == 1
    assert set(out["options"]) == set(params.PARAM_BY_KEY) and not out["options"]["title"]["enabled"]


@pytest.mark.parametrize(
    "key,value,expected",
    [("persistent", "true", True), ("persistent", "off", False), ("auto_clear", "30", 30), ("importance", "HIGH", "high"), ("ttl", "0", 0), ("title", "", None)],
)
def test_coerce_template_values(key, value, expected):
    assert params.coerce(params.PARAM_BY_KEY[key], value) == expected


@pytest.mark.parametrize("key,value", [("importance", "loud"), ("auto_clear", "0"), ("persistent", "maybe")])
def test_coerce_rejects_invalid(key, value):
    with pytest.raises(ValueError):
        params.coerce(params.PARAM_BY_KEY[key], value)


def test_sanitize_sorts_and_drops():
    out = params.sanitize({"title": "x", "bogus": 1, "ttl": "", "color": "red"})
    assert list(out) == ["color", "title"]


def test_every_option_in_exactly_one_group():
    grouped = [key for _, keys in params.GROUPS for key in keys]
    assert sorted(grouped) == sorted(p.key for p in params.PARAMS)
    assert len(grouped) == len(set(grouped))


def test_select_buttons_visibility_order_and_limit():
    anna_phone = {"id": "p1", "person_id": "person.anna"}
    tv = {"id": "tv", "person_id": None}
    actions = [{"name": n, "visible_to": v} for n, v in
               (("a", []), ("parents", ["person.bob"]), ("tv only", ["tv"]), ("b", []), ("c", []), ("d", []))]
    shown, hidden, over = resolver.select_buttons(anna_phone, {"actions": True}, actions)
    assert [a["name"] for a in shown] == ["a", "b", "c"] and [a["name"] for a in over] == ["d"]
    assert [a["name"] for a in hidden] == ["parents", "tv only"]
    assert [a["name"] for a in resolver.select_buttons(tv, {"actions": True}, actions)[0]] == ["a", "tv only", "b"]
    assert resolver.select_buttons(tv, {"actions": False}, actions) == ([], actions, [])
