import pytest

from custom_components.notification_subscription import params, profiles, resolver
from custom_components.notification_subscription.const import subscription_key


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


def test_no_subscription_no_recipient():
    assert resolver.resolve_recipients("door", DEVICES, {}) == []


def test_override_order_profile_category_call():
    merged = resolver.merge_params({"importance": "low", "group": "p"}, {"importance": "high", "group": ""}, {"group": "call"})
    assert merged == {"importance": "high", "group": "call"}


def test_unsupported_reported_only_when_asked_for():
    tv = profiles.PROFILE_TYPES["lg_tv"]
    merged = resolver.merge_params({"channel": "from-profile"}, {"critical": True}, {"title": "t", "persistent": False})
    assert resolver.unsupported_params(tv, merged, {"critical": True}, {"title": "t", "persistent": False}) == ["critical"]


def test_android_critical_and_tts():
    p = profiles.PROFILE_TYPES["android"].build({"message": "hi", "critical": True, "tts": True, "tts_stream": "alarm_stream_max", "tag": "t"})
    assert p["message"] == "TTS"
    assert p["data"] == {"tts_text": "hi", "media_stream": "alarm_stream_max", "tag": "t", "channel": "alarm_stream", "importance": "high", "ttl": 0, "priority": "high"}


def test_android_persistent_is_sticky_and_clear_payload():
    android = profiles.PROFILE_TYPES["android"]
    assert android.build({"message": "m", "persistent": True})["data"]["sticky"] == "true"
    assert android.build_clear("t") == {"message": "clear_notification", "data": {"tag": "t"}}


def test_lg_tv_merges_title_and_cannot_clear():
    tv = profiles.PROFILE_TYPES["lg_tv"]
    assert tv.build({"message": "m", "title": "T", "image": "http://x/i.png"}) == {"message": "T: m", "data": {"icon": "http://x/i.png"}}
    assert not tv.can_clear


@pytest.mark.parametrize(
    "key,value,expected",
    [("persistent", "true", True), ("persistent", "off", False), ("auto_clear", "30", 30), ("importance", "HIGH", "high"), ("title", "", None)],
)
def test_coerce_template_values(key, value, expected):
    assert params.coerce(params.PARAM_BY_KEY[key], value) == expected


@pytest.mark.parametrize("key,value", [("importance", "loud"), ("auto_clear", "0"), ("persistent", "maybe")])
def test_coerce_rejects_invalid(key, value):
    with pytest.raises(ValueError):
        params.coerce(params.PARAM_BY_KEY[key], value)


def test_sanitize_drops_unknown_and_unsupported():
    assert params.sanitize({"title": "x", "bogus": 1, "critical": ""}, allowed={"title"}) == {"title": "x"}
