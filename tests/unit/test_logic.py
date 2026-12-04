import pytest

from custom_components.notification_subscription import params, profiles, resolver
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


def test_order_profile_preset_category_call():
    # profile default priority=high; critical preset sets channel/ttl; category and call win over both
    eff, ignored = resolver.effective_params(ANDROID, {"critical": True, "ttl": 60}, {"channel": "mine"})
    assert eff["priority"] == "high" and eff["ttl"] == 60 and eff["channel"] == "mine" and eff["importance"] == "high"
    assert ignored == []


def test_unsupported_reported_only_when_asked_for():
    eff, ignored = resolver.effective_params(LG, {"critical": True}, {"title": "t", "persistent": False, "ttl": 0})
    assert eff == {"title": "t"}
    assert ignored == ["critical", "ttl"]


def test_android_payload_generic_fields_and_tts():
    eff, _ = resolver.effective_params(ANDROID, {}, {"critical": True, "tts": True, "tts_stream": "alarm_stream_max", "tag": "t", "title": "T"})
    p = profiles.build_payload(ANDROID, eff, "hi")
    assert p == {
        "message": "TTS",
        "title": "T",
        "data": {"tts_text": "hi", "media_stream": "alarm_stream_max", "tag": "t", "channel": "alarm_stream",
                 "importance": "high", "ttl": 0, "priority": "high"},
    }


def test_persistent_preset_and_clear():
    eff, _ = resolver.effective_params(ANDROID, {}, {"persistent": True})
    assert profiles.build_payload(ANDROID, eff, "m")["data"]["sticky"] is True
    assert profiles.build_clear(ANDROID, "t") == {"message": "clear_notification", "data": {"tag": "t"}}
    assert profiles.can_resend(ANDROID) and not profiles.can_clear(LG)


def test_lg_tv_prefix_and_icon_field():
    eff, _ = resolver.effective_params(LG, {}, {"title": "T", "image": "http://x/i.png"})
    assert profiles.build_payload(LG, eff, "m") == {"message": "T: m", "data": {"icon": "http://x/i.png"}}


def test_sanitize_profile_validates_fields_and_presets():
    item = {**ANDROID, "options": {**ANDROID["options"], "ttl": {"enabled": True, "field": "data.ttl", "default": "30"}}}
    clean = profiles.sanitize_profile(item)
    assert clean["options"]["ttl"]["default"] == 30
    bad = {**ANDROID, "options": {**ANDROID["options"], "ttl": {"enabled": True, "field": "message", "default": None}}}
    with pytest.raises(ValueError):
        profiles.sanitize_profile(bad)
    lg = profiles.sanitize_profile({**LG, "presets": {"critical": {"channel": "x", "title": "Alarm"}}})
    assert lg["presets"]["critical"] == {"title": "Alarm"}  # channel not supported by LG


def test_upgrade_old_type_profile():
    up = profiles.upgrade_profile({"id": "android", "name": "Android (phone/tablet)", "type": "android", "defaults": {}})
    assert up["name"] == "Android" and "type" not in up and up["options"]["ttl"]["enabled"]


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
    out = params.sanitize({"title": "x", "bogus": 1, "critical": "", "color": "red"})
    assert list(out) == ["color", "title"]


def test_every_option_in_exactly_one_group():
    grouped = [key for _, keys in params.GROUPS for key in keys]
    assert sorted(grouped) == sorted(p.key for p in params.PARAMS)
    assert len(grouped) == len(set(grouped))
