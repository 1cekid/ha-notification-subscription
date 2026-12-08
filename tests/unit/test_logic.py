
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
    eff, ignored = resolver.effective_params(ANDROID, {"ttl": 60, "channel": "cat"}, {"importance": "max"}, ["critical"])
    assert eff["priority"] == "high" and eff["ttl"] == 0 and eff["channel"] == "alarm_stream" and eff["importance"] == "max"
    assert ignored == []
    eff, _ = resolver.effective_params(ANDROID, {"ttl": 60}, {}, None)
    assert eff["ttl"] == 60 and "channel" not in eff


def test_unsupported_reported_only_when_asked_for():
    # LG does not implement 'critical': nothing applied, nothing reported for it
    eff, ignored = resolver.effective_params(LG, {"channel": "x"}, {"title": "t", "persistent": False, "ttl": 0}, ["critical"])
    assert eff == {"title": "t"}
    assert ignored == ["channel", "ttl"]


def test_android_payload_generic_fields_and_tts():
    eff, _ = resolver.effective_params(ANDROID, {}, {"tts": True, "tts_stream": "alarm_stream_max", "tag": "t", "title": "T"}, ["critical"])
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


def test_basic_title_prefix_and_no_image():
    eff, ignored = resolver.effective_params(LG, {}, {"title": "T", "image": "http://x/i.png"})
    assert profiles.build_payload(LG, eff, "m") == {"message": "T: m"} and ignored == ["image"]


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


def test_ios_payload():
    ios = SEED["ios"]
    eff, ignored = resolver.effective_params(ios, {}, {"title": "T", "url": "/lovelace/x", "tag": "door", "priority": "high", "persistent": True})
    assert profiles.build_payload(ios, eff, "Hi") == {"message": "Hi", "title": "T", "data": {"url": "/lovelace/x", "tag": "door"}}
    assert ignored == ["persistent", "priority"] and not profiles.can_resend(ios) and profiles.can_clear(ios)


def test_migrate_v4_renames_lg_tv_to_basic():
    old = {"name": "LG TV", "options": {"image": {"enabled": True, "field": "data.icon", "default": None}}}
    up = migrations.migrate(4, {"profiles": {"lg_tv": old}})["profiles"]["lg_tv"]
    assert up["name"] == "Basic" and not up["options"]["image"]["enabled"]
    assert migrations.migrate(4, {"profiles": {"lg_tv": {"name": "Wohnzimmer"}}})["profiles"]["lg_tv"]["name"] == "Wohnzimmer"


def test_migrate_v4_restores_critical():
    data = migrations.migrate(4, {"notification_profiles": {}, "profiles": {
        "android": {"options": {}, "notification_profiles": {}}, "ios": {"options": {}, "notification_profiles": {}},
    }})
    assert data["notification_profiles"]["critical"]["name"] == "Critical"
    assert data["profiles"]["android"]["notification_profiles"]["critical"]["channel"] == "alarm_stream"
    ios = data["profiles"]["ios"]
    assert ios["notification_profiles"]["critical"]["interruption_level"] == "critical"
    assert ios["options"]["volume"] == {"enabled": True, "field": "data.push.sound.volume", "default": None}


def test_ios_critical_payload():
    ios = SEED["ios"]
    eff, ignored = resolver.effective_params(ios, {}, {}, ["critical"])
    assert profiles.build_payload(ios, eff, "Fire") == {"message": "Fire", "data": {"push": {
        "interruption-level": "critical", "sound": {"name": "default", "critical": 1, "volume": 1},
    }}}
    assert ignored == []


def test_auto_clear_by_integration_or_on_the_device():
    eff, _ = resolver.effective_params(ANDROID, {}, {"auto_clear": 60})
    assert "timeout" not in profiles.build_payload(ANDROID, eff, "m")["data"] and not profiles.on_device(ANDROID, "auto_clear")
    device = profiles.sanitize_profile({**ANDROID, "options": {**ANDROID["options"], "auto_clear": {"enabled": True, "field": "data.timeout"}}})
    assert profiles.on_device(device, "auto_clear")
    assert profiles.build_payload(device, eff, "m")["data"]["timeout"] == 60


def test_migrate_v4_moves_device_timeout_to_auto_clear():
    data = migrations.migrate(4, {
        "profiles": {"tv": {"options": {"timeout": {"enabled": True, "field": "data.timeout", "default": 30}, "auto_clear": {"enabled": False}}}},
        "categories": {"door": {"overrides": {"timeout": 5}}},
    })
    assert data["profiles"]["tv"]["options"]["auto_clear"] == {"enabled": True, "field": "data.timeout", "default": 30}
    assert "timeout" not in data["profiles"]["tv"]["options"] and data["categories"]["door"]["overrides"] == {"auto_clear": 5}


def test_migrate_v4_moves_actions_to_the_implementations():
    data = migrations.migrate(4, {
        "profiles": {"android": {"actions": True, "options": {}}, "lg_tv": {"actions": False, "options": {}},
                     "ios": {"options": {}, "notification_profiles": {"info": {"actions": ["z", "x"]}}}},
        "notification_profiles": {"critical": {"id": "critical"}, "info": {"id": "info", "actions": ["x"]}},
        "categories": {"door": {"notification_profile_id": "critical", "actions": ["open"]}, "bell": {"notification_profile_id": "info", "actions": ["y"]}},
    })
    profiles = data["profiles"]
    assert profiles["android"]["options"]["actions"] == {"enabled": True, "field": "data.actions", "default": None}
    assert profiles["lg_tv"]["options"]["actions"]["enabled"] is False and "actions" not in profiles["lg_tv"]
    assert profiles["android"]["notification_profiles"]["critical"]["actions"] == ["open"]
    assert profiles["android"]["notification_profiles"]["info"]["actions"] == ["x"]  # it already had actions
    assert profiles["ios"]["notification_profiles"]["info"]["actions"] == ["z", "x"]  # combined
    assert "critical" not in profiles["lg_tv"].get("notification_profiles", {})
    assert all("actions" not in np for np in data["notification_profiles"].values())
    assert "actions" not in data["categories"]["door"]


def test_migrate_v4_drops_the_category_default_notification_profile(caplog):
    data = migrations.migrate(4, {"notification_profiles": {"critical": {"name": "Critical"}}, "categories": {"door": {"name": "Door", "notification_profile_id": "critical"}}})
    assert data["categories"]["door"] == {"name": "Door", "overrides": {}}
    assert "Category 'Door' no longer has the default notification profile 'Critical'" in caplog.text


def test_migrate_interim_builds_repeat_the_step():
    own = {"enabled": False, "field": "data.push.sound.volume", "default": None}
    data = migrations.migrate(6, {"profiles": {"ios": {"options": {"volume": own}, "notification_profiles": {}}}, "categories": {"door": {"notification_profile_ids": ["critical"]}}})
    assert data["profiles"]["ios"]["options"]["volume"] is own  # the user's choice stays
    assert data["categories"]["door"] == {"overrides": {}} and "actions" not in data["notification_profiles"]["critical"]
    assert data["profiles"]["ios"]["options"]["actions"]["enabled"] is True


def test_migrate_current_version_does_nothing():
    data = {"profiles": {}}
    assert migrations.migrate(7, data) is data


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
    shown, hidden, over = resolver.select_buttons(anna_phone, actions)
    assert [a["name"] for a in shown] == ["a", "b", "c"] and [a["name"] for a in over] == ["d"]
    assert [a["name"] for a in hidden] == ["parents", "tv only"]
    assert [a["name"] for a in resolver.select_buttons(tv, actions)[0]] == ["a", "tv only", "b"]


def test_actions_are_combined_over_all_layers():
    merged = resolver.merge_params({"actions": ["snooze"], "title": "A"}, {"actions": ["done", "snooze"]}, {"actions": []}, {"title": "B"})
    assert merged == {"actions": ["snooze", "done"], "title": "B"}
    assert params.coerce(params.PARAM_BY_KEY["actions"], " a, b ,a") == ["a", "b"]
    assert params.coerce(params.PARAM_BY_KEY["actions"], []) is None


def test_device_profiles_only_say_whether_they_show_action_buttons():
    item = {"options": {"actions": {"enabled": True, "default": ["snooze"]}}}
    assert profiles.sanitize_profile(item)["options"]["actions"] == {"enabled": True, "field": "data.actions", "default": None}
    stored = profiles.normalize_profile({"options": {"actions": {"enabled": True, "field": "data.actions", "default": ["snooze"]}}})
    assert stored["options"]["actions"]["default"] is None


def test_picker_values_become_option_values():
    assert params.coerce(params.PARAM_BY_KEY["color"], [255, 0, 16]) == "#ff0010"
    media = {"media_content_id": "media-source://media_source/local/door.jpg", "media_content_type": "image/jpeg"}
    assert params.coerce(params.PARAM_BY_KEY["image"], media) == "media-source://media_source/local/door.jpg"
    assert params.coerce(params.PARAM_BY_KEY["image"], "/local/door.jpg") == "/local/door.jpg"
