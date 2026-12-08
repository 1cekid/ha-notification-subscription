"""Generic device profiles.

A profile lists every option of the catalog with
  - enabled: does the device support it?
  - field:    where it is sent ("title", "data.ttl", ...); none = only available to templates
  - default:  profile default value
  - template: optional template for the sent value (instead of the given value)
plus
  - title_template / message_template: optional templates for title and message, e.g. to show
    options the device cannot do itself ("🚨 {{ message }} 🚨", "{{ message }} ({{ progress }} %)")
  - clear_message: message that removes a notification by tag ("" = device cannot clear)
  - tts_message:   placeholder that replaces the message when the 'tts' option is used
  - notification_profiles: {notification profile id: option values} = how this device type
                           implements a notification profile such as "Critical" (may be missing)
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from .params import COMBINED_KEYS, INTEGRATION_KEYS, PARAM_BY_KEY, PARAMS, coerce, is_empty, sanitize

CRITICAL = "critical"
IOS_ONLY = frozenset({"interruption_level", "sound", "critical_sound", "volume"})
MAX_BUTTONS = 3  # Android companion app limit
_FIELD_RE = re.compile(r"^(title|data(\.[A-Za-z_][A-Za-z0-9_-]*)+)$")
BASIC_MESSAGE = "{% if title %}{{ title }}: {% endif %}{{ message }}"  # title in front of the message


def _options(enabled: set[str], fields: dict[str, str | None] | None = None) -> dict[str, dict[str, Any]]:
    fields = fields or {}
    return {
        p.key: {"enabled": p.key in enabled, "field": fields.get(p.key, p.field), "default": None, "template": None}
        for p in PARAMS
    }


def seed_profiles() -> dict[str, dict[str, Any]]:
    """Profiles created on first start."""
    android = {
        "id": "android",
        "name": "Android",
        "options": _options({p.key for p in PARAMS} - IOS_ONLY),
        "clear_message": "clear_notification",
        "tts_message": "TTS",
        "title_template": "",
        "message_template": "",
        "notification_profiles": {
            CRITICAL: android_critical(),
        },
    }
    android["options"]["priority"]["default"] = "high"
    lg_tv = {
        "id": "lg_tv",
        "name": "Basic",
        "options": _options({"title"}, {"title": None}),
        "clear_message": "",
        "tts_message": "",
        "title_template": "",
        "message_template": BASIC_MESSAGE,
        "notification_profiles": {},
    }
    return {"android": android, "lg_tv": lg_tv, "ios": seed_ios()}


def android_critical() -> dict[str, Any]:
    """Alarm channel (bypasses Do Not Disturb), immediate delivery; priority is high by default."""
    return {"channel": "alarm_stream", "importance": "high", "ttl": 0}


def ios_critical() -> dict[str, Any]:
    """Critical alert: breaks through mute and Do Not Disturb at full volume."""
    return {"interruption_level": "critical", "sound": "default", "critical_sound": True, "volume": 1}


def seed_ios() -> dict[str, Any]:
    """iOS companion app: no channels, priorities or TTS, and no dismiss events (so no persistent)."""
    return {
        "id": "ios",
        "name": "iOS",
        "options": _options({"title", "tag", "group", "url", "image", "video", "auto_clear", "actions"} | IOS_ONLY, {"url": "data.url"}),
        "clear_message": "clear_notification",
        "tts_message": "",
        "title_template": "",
        "message_template": "",
        "notification_profiles": {CRITICAL: ios_critical()},
    }


def seed_notification_profiles() -> dict[str, dict[str, Any]]:
    return {CRITICAL: {"id": CRITICAL, "name": "Critical", "icon": "mdi:alert"}}


def sanitize_profile(item: dict[str, Any], notification_profile_ids: set[str] | None = None) -> dict[str, Any]:
    """Validate a profile coming from the panel. Raises ValueError.

    Implementations of unknown notification profiles and empty implementations are dropped.
    """
    options: dict[str, dict[str, Any]] = {}
    given = item.get("options") or {}
    for param in PARAMS:
        raw = given.get(param.key) or {}
        enabled = bool(raw.get("enabled"))
        field = None
        if param.key in COMBINED_KEYS:
            field = param.field
        elif param.key not in INTEGRATION_KEYS or (param.device_field and raw.get("field")):
            # Empty: the value is only available to templates.
            field = str(raw.get("field", param.field) or "").strip() or None
            if field is not None and not _FIELD_RE.match(field):
                raise ValueError(f"{param.key}: invalid field {field!r} (use title or data.<name>)")
        # Action buttons: the profile only says whether the device can show them.
        default = None if param.key in COMBINED_KEYS else coerce(param, raw.get("default"))
        template = None
        if param.key not in INTEGRATION_KEYS | COMBINED_KEYS:
            template = str(raw.get("template") or "").strip() or None
        options[param.key] = {"enabled": enabled, "field": field, "default": default, "template": template}
    allowed = implementable({"options": options})
    implementations = {}
    for np_id, values in sorted((item.get("notification_profiles") or {}).items()):
        if notification_profile_ids is not None and np_id not in notification_profile_ids:
            continue
        if values := sanitize(values, allowed):
            implementations[np_id] = values
    return {
        "options": options,
        "clear_message": str(item.get("clear_message") or "").strip(),
        "tts_message": str(item.get("tts_message") or "").strip(),
        "title_template": str(item.get("title_template") or "").strip(),
        "message_template": str(item.get("message_template") or "").strip(),
        "notification_profiles": implementations,
    }


def supports(profile: dict[str, Any], key: str) -> bool:
    option = profile["options"].get(key)
    return bool(option and option["enabled"])


def implementable(profile: dict[str, Any]) -> set[str]:
    """Options a notification profile can set for this device profile: every supported option."""
    return {k for k, o in profile["options"].items() if o["enabled"]}


def on_device(profile: dict[str, Any], key: str) -> bool:
    """Whether the device itself does an integration option (e.g. auto clear as device timeout)."""
    return key in INTEGRATION_KEYS and supports(profile, key) and profile["options"][key]["field"] is not None


def can_clear(profile: dict[str, Any]) -> bool:
    return bool(profile.get("clear_message")) and supports(profile, "tag")


def can_resend(profile: dict[str, Any]) -> bool:
    """Persistent re-send needs dismiss events (companion app) and the ability to clear."""
    return supports(profile, "persistent") and can_clear(profile)


def defaults(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        key: option["default"]
        for key, option in profile["options"].items()
        if option["enabled"] and not is_empty(option["default"])
    }


def _set_path(payload: dict[str, Any], path: str, value: Any) -> None:
    parts = path.split(".")
    node = payload
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


def build_payload(
    profile: dict[str, Any],
    values: dict[str, Any],
    message: str,
    render: Callable[[str], Any] | None = None,
) -> dict[str, Any]:
    """Turn the effective option values into notify service data according to the profile.

    render(template) renders the profile's templates (None: templates are not used); it returns None
    when a template fails, which keeps the plain value. Option templates replace the value; the title
    and message templates replace title and message.
    """
    payload: dict[str, Any] = {"message": message}
    tts_field = None
    for key, option in profile["options"].items():
        if not option["enabled"] or key in COMBINED_KEYS or key in INTEGRATION_KEYS:
            continue  # action buttons: built by the manager; integration options: done by the manager
        value = values.get(key)
        if option.get("template") and render is not None and (rendered := render(option["template"])) is not None:
            try:
                value = coerce(PARAM_BY_KEY[key], rendered)
            except (TypeError, ValueError):
                value = None
        if option["field"] is None or is_empty(value):
            continue
        if key == "tts":
            if value:
                tts_field = option["field"]
            continue
        _set_path(payload, option["field"], int(value) if PARAM_BY_KEY[key].as_int else value)
    for key in INTEGRATION_KEYS:  # done by the device itself, e.g. auto clear as device timeout
        option = profile["options"].get(key)
        if option and option["enabled"] and option["field"] and not is_empty(values.get(key)):
            _set_path(payload, option["field"], values[key])
    if render is not None:
        if profile.get("message_template") and (text := render(profile["message_template"])) is not None:
            payload["message"] = str(text)
        if profile.get("title_template") and (title := render(profile["title_template"])) is not None:
            if title := str(title).strip():
                payload["title"] = title
            else:
                payload.pop("title", None)
    if tts_field:
        _set_path(payload, tts_field, payload["message"])
        payload["message"] = profile.get("tts_message") or payload["message"]
    return payload


def build_buttons(buttons: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Android action buttons from (key, action) pairs. URL buttons use the app's fixed key 'URI'."""
    result = []
    for key, action in buttons:
        if action["type"] == "uri":
            result.append({"action": "URI", "title": action.get("title") or action["name"], "uri": action["uri"]})
        elif action["type"] == "reply":
            result.append({"action": key, "title": action.get("title") or action["name"], "behavior": "textInput"})
        else:
            result.append({"action": key, "title": action.get("title") or action["name"]})
    return result


def build_clear(profile: dict[str, Any], tag: str) -> dict[str, Any] | None:
    if not can_clear(profile):
        return None
    payload: dict[str, Any] = {"message": profile["clear_message"]}
    _set_path(payload, profile["options"]["tag"]["field"], tag)
    return payload


def normalize_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Match the profile to the option catalog: add new options (disabled), drop removed ones.

    Runs on every load, as the catalog can change without a storage version bump.
    """
    profile["options"] = {k: v for k, v in profile["options"].items() if k in PARAM_BY_KEY}
    for param in PARAMS:
        profile["options"].setdefault(param.key, {"enabled": False, "field": param.field, "default": None})
        profile["options"][param.key].setdefault("template", None)
    return profile
