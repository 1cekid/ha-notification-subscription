"""Catalog of all documented notification options.

Single source of truth: services.yaml and the service translations are generated from this file
(scripts/generate_services.py). Which option a device supports, the field it is sent in and its
default live in the device profile (profiles.py), not here.

Every option can be set on a device profile (default), a category, a notification profile and per
call (device profile < category < notification profile < call).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Param:
    """One notification option. Texts are English; translations live in frontend/i18n/*.json."""

    key: str
    type: str  # text | bool | select | number | actions (ordered action ids)
    name: str
    help: str
    field: str | None = None  # suggested target field; None = handled by the integration itself
    options: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None
    step: float | None = None  # number step; None = whole numbers
    as_int: bool = False  # send a bool as 1/0 (the receiving app expects a number)
    device_field: str | None = None  # integration option a device can do itself, in this field
    ui: str | None = None  # input aid of the send action: icon | color | image | video (text when templated)


def _p(key, type_, name, help_, field=None, **kw) -> Param:
    return Param(key, type_, name, help_, field, **kw)


PARAMS: tuple[Param, ...] = (
    _p('persistent', 'bool', 'Persistent', "Send the message again after it was swiped away, until it is cleared. Needs a profile with clear command and tag. Together with 'Not dismissible' (from Android 14 only on the lock screen) and 'Sticky' (stays after tapping) the message cannot get lost."),
    _p('auto_clear', 'number', 'Auto clear', "Remove the message after this many seconds. The device profile decides how: by the integration (clear command; needs clear command and tag, noted in the history) or by the device itself (also offline, not noted).", minimum=1, maximum=604800, unit='s', device_field='data.timeout'),
    _p('actions', 'actions', 'Action buttons', "Buttons in the notification (admin panel: Actions), in this order. Combined over all layers without duplicates: device profile, category, notification profiles, call. Each device shows only those it may see, at most 3; the rest is noted in the history. ID or name.", 'data.actions'),
    _p('title', 'text', 'Title', 'Title of the notification.', 'title'),
    _p('tag', 'text', 'Tag', 'Identifier. A new message with the same tag replaces the old one; also used to clear it.', 'data.tag'),
    _p('group', 'text', 'Group', 'Stacks notifications of the same group.', 'data.group'),
    _p('subject', 'text', 'Subject (long text)', 'Longer text shown when the notification is expanded.', 'data.subject'),
    _p('channel', 'text', 'Channel', 'Notification channel; created on first use with the given importance.', 'data.channel'),
    _p('importance', 'select', 'Importance', 'Importance of the channel (only applied when the channel is created).', 'data.importance', options=('min', 'low', 'default', 'high', 'max')),
    _p('priority', 'select', 'Priority', "Delivery priority. 'high' wakes the device immediately, also in power saving.", 'data.priority', options=('normal', 'high')),
    _p('ttl', 'number', 'Time to live', "How long delivery is attempted. 0 = deliver now or drop; together with priority 'high' the fastest delivery.", 'data.ttl', minimum=0, maximum=2419200, unit='s'),
    _p('visibility', 'select', 'Lock screen visibility', "What the lock screen shows. public: everything; private: as set in the system settings (sensitive content shown or hidden); secret: nothing.", 'data.visibility', options=('public', 'private', 'secret')),
    _p('sticky', 'bool', 'Sticky', 'Keep the notification after tapping it.', 'data.sticky'),
    _p('ongoing', 'bool', 'Not dismissible', "The message cannot be swiped away (needs a tag). From Android 14 only while the device is locked; a tap still removes it unless 'Sticky' is on.", 'data.persistent'),
    _p('alert_once', 'bool', 'Alert once', 'Sound/vibrate only for the first message with this tag, not for updates.', 'data.alert_once'),
    _p('url', 'text', 'Tap target', 'Opens when tapped, e.g. /lovelace/cameras, https://… or app://…', 'data.clickAction'),
    _p('image', 'text', 'Image', 'Image URL or /local path.', 'data.image', ui='image'),
    _p('video', 'text', 'Video', 'Video URL or /local path.', 'data.video', ui='video'),
    _p('icon', 'text', 'Status bar icon', 'Small icon as mdi:name, e.g. mdi:door-open.', 'data.notification_icon', ui='icon'),
    _p('icon_url', 'text', 'Large icon', "Image for the large icon: a public URL or a /local path. Not shown when an image is attached; the image takes its place.", 'data.icon_url', ui='image'),
    _p('color', 'text', 'Color', "Accent color as #RRGGBB or name. Newer Android versions only tint the small icon and app name.", 'data.color', ui='color'),
    _p('led_color', 'text', 'LED color', "Color of the notification LED (devices with an LED only). Only applied when the channel is created.", 'data.ledColor', ui='color'),
    _p('vibration_pattern', 'text', 'Vibration pattern', "Milliseconds pause/vibrate, comma separated, e.g. 100, 1000, 100. Only applied when the channel is created.", 'data.vibrationPattern'),
    _p('tts', 'bool', 'Speak (TTS)', "Speak the message instead of showing it. The text goes into this field, the message is replaced by the profile's TTS placeholder.", 'data.tts_text'),
    _p('tts_stream', 'select', 'TTS audio stream', 'Audio stream for TTS; alarm_stream_max plays at full volume.', 'data.media_stream', options=('alarm_stream', 'alarm_stream_max')),
    _p('when', 'number', 'Timestamp', 'Unix timestamp shown as notification time (and chronometer target).', 'data.when', minimum=0),
    _p('when_relative', 'bool', 'Timestamp relative', 'Treat the timestamp as seconds from now.', 'data.when_relative'),
    _p('chronometer', 'bool', 'Chronometer', 'Show a count-down/up timer to the timestamp.', 'data.chronometer'),
    _p('progress', 'number', 'Progress', 'Current progress value.', 'data.progress', minimum=0),
    _p('progress_max', 'number', 'Progress max', 'Maximum progress value.', 'data.progress_max', minimum=0),
    _p('progress_indeterminate', 'bool', 'Progress indeterminate', "Show a running animation instead of a specific progress. Only together with 'Progress' (any value); ignored for styled progress bars.", 'data.progress_indeterminate'),
    _p('interruption_level', 'select', 'Interruption level', "How strongly the notification interrupts: 'time-sensitive' breaks through Focus, 'critical' also through mute and Do Not Disturb (needs the critical alerts permission).", 'data.push.interruption-level', options=('passive', 'active', 'time-sensitive', 'critical')),
    _p('sound', 'text', 'Sound', "Name of the sound, e.g. default or none.", 'data.push.sound.name'),
    _p('critical_sound', 'bool', 'Critical sound', 'Play the sound even when muted or in Do Not Disturb (needs the critical alerts permission).', 'data.push.sound.critical', as_int=True),
    _p('volume', 'number', 'Sound volume', 'Volume of a critical sound, from 0 to 1.', 'data.push.sound.volume', minimum=0, maximum=1, step=0.1),
    _p('car_ui', 'bool', 'Android Auto', 'Also show the notification in the car.', 'data.car_ui'),
)

PARAM_BY_KEY: dict[str, Param] = {p.key: p for p in PARAMS}

# Groups for the admin panel, in display order. Every option belongs to exactly one group.
GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("content", ("title", "subject", "tag", "group", "url")),
    ("actions", ("actions",)),
    ("delivery", ("priority", "ttl", "channel", "importance", "visibility", "interruption_level")),
    ("behaviour", ("persistent", "auto_clear", "sticky", "ongoing", "alert_once")),
    ("appearance", ("icon", "icon_url", "image", "video", "color", "led_color", "vibration_pattern")),
    ("sound", ("sound", "critical_sound", "volume")),
    ("speech", ("tts", "tts_stream")),
    ("time", ("when", "when_relative", "chronometer")),
    ("progress", ("progress", "progress_max", "progress_indeterminate")),
    ("car", ("car_ui",)),
)
MEDIA_KEYS = frozenset(p.key for p in PARAMS if p.ui in ("image", "video"))
GROUP_OF: dict[str, str] = {key: group for group, keys in GROUPS for key in keys}

# Options with integration behaviour; they have no target field.
INTEGRATION_KEYS = frozenset(p.key for p in PARAMS if p.field is None)
# List options: every layer adds to them (without duplicates) instead of replacing them.
COMBINED_KEYS = frozenset(p.key for p in PARAMS if p.type == "actions")


def is_empty(value: Any) -> bool:
    """Values that mean 'not set'."""
    return value is None or value == "" or value == []


def coerce(param: Param, value: Any) -> Any:
    """Coerce a (possibly templated, hence string) value to the option type."""
    if is_empty(value):
        return None
    if param.type == "bool":
        if isinstance(value, str):
            low = value.strip().lower()
            if low in ("true", "on", "yes", "1"):
                return True
            if low in ("false", "off", "no", "0"):
                return False
            raise ValueError(f"{param.key}: not a boolean: {value!r}")
        return bool(value)
    if param.type == "actions":
        refs = value.split(",") if isinstance(value, str) else value
        if not isinstance(refs, (list, tuple)):
            raise ValueError(f"{param.key}: not a list: {value!r}")
        return list(dict.fromkeys(str(r).strip() for r in refs if str(r).strip())) or None
    if param.type == "number":
        num = float(value)
        if param.minimum is not None and num < param.minimum:
            raise ValueError(f"{param.key}: must be >= {param.minimum:g}")
        if param.maximum is not None and num > param.maximum:
            raise ValueError(f"{param.key}: must be <= {param.maximum:g}")
        return int(num) if num == int(num) else num
    if isinstance(value, dict) and "media_content_id" in value:  # media picker
        value = value["media_content_id"]
    elif param.ui == "color" and isinstance(value, (list, tuple)) and len(value) == 3:  # color picker
        value = "#{:02x}{:02x}{:02x}".format(*(int(c) for c in value))
    value = str(value)
    if param.type == "select":
        value = value.strip().lower()
        if value not in param.options:
            raise ValueError(f"{param.key}: must be one of {', '.join(param.options)}")
    return value


def sanitize(values: dict[str, Any] | None, allowed: set[str] | frozenset[str] | None = None) -> dict[str, Any]:
    """Drop unknown/empty keys, coerce the rest, sort by key. Raises ValueError on bad values."""
    result: dict[str, Any] = {}
    for key in sorted(values or {}):
        param = PARAM_BY_KEY.get(key)
        if param is None or (allowed is not None and key not in allowed):
            continue
        coerced = coerce(param, values[key])
        if coerced is not None:
            result[key] = coerced
    return result


def meta() -> list[dict[str, Any]]:
    """Serializable description for the admin panel."""
    return [
        {
            "key": p.key,
            "type": p.type,
            "name": p.name,
            "help": p.help,
            "field": p.field,
            "integration": p.field is None,
            "options": list(p.options),
            "min": p.minimum,
            "max": p.maximum,
            "unit": p.unit,
            "step": p.step,
            "device_field": p.device_field,
            "ui": p.ui,
            "group": GROUP_OF[p.key],
        }
        for p in PARAMS
    ]
