"""Catalog of all documented notification options.

Single source of truth: services.yaml and the service translations are generated from this file
(scripts/generate_services.py). Which option a device supports, the field it is sent in and its
default live in the device profile (profiles.py), not here.

Every option can be set on a profile (default), a category and per call (Profile < Category < Call).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Param:
    """One notification option."""

    key: str
    type: str  # text | bool | select | number
    name_en: str
    name_de: str
    help_en: str
    help_de: str
    field: str | None = None  # suggested target field; None = handled by the integration itself
    options: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None


def _p(key, type_, name_en, name_de, help_en, help_de, field=None, **kw) -> Param:
    return Param(key, type_, name_en, name_de, help_en, help_de, field, **kw)


PARAMS: tuple[Param, ...] = (
    # ---- handled by the integration (no target field) ----
    _p("critical", "bool", "Critical", "Kritisch",
       "Bypass Do Not Disturb. Applies the profile's 'critical' preset (e.g. alarm channel, high priority, TTL 0).",
       "Umgeht „Nicht stören“. Wendet die Voreinstellung „kritisch“ des Profils an (z. B. Alarm-Kanal, hohe Priorität, TTL 0)."),
    _p("persistent", "bool", "Persistent", "Persistent",
       "Send the message again after it was dismissed, until the clear action runs. Applies the profile's 'persistent' preset.",
       "Nachricht nach dem Wegwischen erneut senden, bis die Lösch-Action läuft. Wendet die Voreinstellung „persistent“ des Profils an."),
    _p("auto_clear", "number", "Auto clear", "Automatisch löschen",
       "Remove the message after this many seconds. Needs a profile with clear command and tag.",
       "Nachricht nach so vielen Sekunden löschen. Braucht ein Profil mit Löschbefehl und Tag.",
       minimum=1, maximum=604800, unit="s"),
    # ---- sent to the device ----
    _p("title", "text", "Title", "Titel", "Title of the notification.", "Titel der Nachricht.", "title"),
    _p("tag", "text", "Tag", "Tag",
       "Identifier. A new message with the same tag replaces the old one; also used to clear it.",
       "Kennung. Eine neue Nachricht mit gleichem Tag ersetzt die alte; darüber wird sie auch gelöscht.", "data.tag"),
    _p("group", "text", "Group", "Gruppe", "Stacks notifications of the same group.",
       "Fasst Nachrichten der gleichen Gruppe zusammen.", "data.group"),
    _p("subject", "text", "Subject (long text)", "Langtext",
       "Longer text shown when the notification is expanded.", "Längerer Text, sichtbar beim Aufklappen.", "data.subject"),
    _p("channel", "text", "Channel", "Kanal",
       "Notification channel; created on first use with the given importance.",
       "Benachrichtigungskanal; wird beim ersten Gebrauch mit der angegebenen Wichtigkeit angelegt.", "data.channel"),
    _p("importance", "select", "Importance", "Wichtigkeit",
       "Importance of the channel (only applied when the channel is created).",
       "Wichtigkeit des Kanals (wirkt nur beim Anlegen des Kanals).", "data.importance",
       options=("min", "low", "default", "high", "max")),
    _p("priority", "select", "Priority", "Priorität",
       "Delivery priority. 'high' wakes the device immediately, also in power saving.",
       "Zustell-Priorität. „high“ weckt das Gerät sofort, auch im Energiesparmodus.", "data.priority",
       options=("normal", "high")),
    _p("ttl", "number", "Time to live", "Lebensdauer (TTL)",
       "How long delivery is attempted. 0 = deliver now or drop; together with priority 'high' the fastest delivery.",
       "Wie lange die Zustellung versucht wird. 0 = sofort oder gar nicht; mit Priorität „high“ die schnellste Zustellung.",
       "data.ttl", minimum=0, maximum=2419200, unit="s"),
    _p("visibility", "select", "Lock screen visibility", "Sichtbarkeit Sperrbildschirm",
       "What the lock screen shows.", "Was der Sperrbildschirm anzeigt.", "data.visibility",
       options=("public", "private", "secret")),
    _p("sticky", "bool", "Sticky", "Bleibt nach Tippen",
       "Keep the notification after tapping it.", "Nachricht bleibt nach dem Antippen bestehen.", "data.sticky"),
    _p("ongoing", "bool", "Not dismissible", "Nicht wegwischbar",
       "The device does not allow swiping it away (needs tag and sticky).",
       "Das Gerät lässt kein Wegwischen zu (braucht Tag und „Bleibt nach Tippen“).", "data.persistent"),
    _p("timeout", "number", "Device timeout", "Geräte-Timeout",
       "The device itself removes the notification after this many seconds.",
       "Das Gerät entfernt die Nachricht selbst nach so vielen Sekunden.", "data.timeout",
       minimum=1, maximum=604800, unit="s"),
    _p("alert_once", "bool", "Alert once", "Nur einmal melden",
       "Sound/vibrate only for the first message with this tag, not for updates.",
       "Ton/Vibration nur bei der ersten Nachricht mit diesem Tag, nicht bei Aktualisierungen.", "data.alert_once"),
    _p("url", "text", "Tap target", "Sprungziel",
       "Opens when tapped, e.g. /lovelace/cameras, https://… or app://…",
       "Wird beim Antippen geöffnet, z. B. /lovelace/cameras, https://… oder app://…", "data.clickAction"),
    _p("image", "text", "Image", "Bild", "Image URL or /local path.", "Bild-URL oder /local-Pfad.", "data.image"),
    _p("video", "text", "Video", "Video", "Video URL or /local path.", "Video-URL oder /local-Pfad.", "data.video"),
    _p("icon", "text", "Status bar icon", "Statusleisten-Symbol",
       "Small icon as mdi:name, e.g. mdi:door-open.", "Kleines Symbol als mdi:name, z. B. mdi:door-open.",
       "data.notification_icon"),
    _p("icon_url", "text", "Large icon", "Großes Symbol", "Image URL for the large icon.",
       "Bild-URL für das große Symbol.", "data.icon_url"),
    _p("color", "text", "Color", "Farbe", "Accent color as #RRGGBB or name.", "Akzentfarbe als #RRGGBB oder Name.",
       "data.color"),
    _p("led_color", "text", "LED color", "LED-Farbe", "Notification LED color.", "Farbe der Benachrichtigungs-LED.",
       "data.ledColor"),
    _p("vibration_pattern", "text", "Vibration pattern", "Vibrationsmuster",
       "Milliseconds pause/vibrate, comma separated, e.g. 100, 1000, 100.",
       "Millisekunden Pause/Vibration, kommagetrennt, z. B. 100, 1000, 100.", "data.vibrationPattern"),
    _p("tts", "bool", "Speak (TTS)", "Vorlesen (TTS)",
       "Speak the message instead of showing it. The text goes into this field, the message is replaced by the profile's TTS placeholder.",
       "Nachricht vorlesen statt anzeigen. Der Text kommt in dieses Feld, die Nachricht wird durch den TTS-Platzhalter des Profils ersetzt.",
       "data.tts_text"),
    _p("tts_stream", "select", "TTS audio stream", "TTS-Audiokanal",
       "Audio stream for TTS; alarm_stream_max plays at full volume.",
       "Audio-Kanal für TTS; alarm_stream_max spielt in voller Lautstärke.", "data.media_stream",
       options=("alarm_stream", "alarm_stream_max")),
    _p("when", "number", "Timestamp", "Zeitstempel",
       "Unix timestamp shown as notification time (and chronometer target).",
       "Unix-Zeitstempel als angezeigte Zeit (und Ziel der Stoppuhr).", "data.when", minimum=0),
    _p("when_relative", "bool", "Timestamp relative", "Zeitstempel relativ",
       "Treat the timestamp as seconds from now.", "Zeitstempel als Sekunden ab jetzt verstehen.", "data.when_relative"),
    _p("chronometer", "bool", "Chronometer", "Stoppuhr",
       "Show a count-down/up timer to the timestamp.", "Zeigt einen Countdown/-up zum Zeitstempel.", "data.chronometer"),
    _p("progress", "number", "Progress", "Fortschritt", "Current progress value.", "Aktueller Fortschrittswert.",
       "data.progress", minimum=0),
    _p("progress_max", "number", "Progress max", "Fortschritt Maximum", "Maximum progress value.",
       "Maximaler Fortschrittswert.", "data.progress_max", minimum=0),
    _p("progress_indeterminate", "bool", "Progress indeterminate", "Fortschritt unbestimmt",
       "Show an indeterminate progress bar.", "Zeigt einen unbestimmten Fortschrittsbalken.", "data.progress_indeterminate"),
    _p("car_ui", "bool", "Android Auto", "Android Auto",
       "Also show the notification in the car.", "Nachricht auch im Auto anzeigen.", "data.car_ui"),
)

PARAM_BY_KEY: dict[str, Param] = {p.key: p for p in PARAMS}

# Options with integration behaviour; they have no target field.
INTEGRATION_KEYS = frozenset(p.key for p in PARAMS if p.field is None)


def is_empty(value: Any) -> bool:
    """Values that mean 'not set'."""
    return value is None or value == ""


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
    if param.type == "number":
        num = float(value)
        if param.minimum is not None and num < param.minimum:
            raise ValueError(f"{param.key}: must be >= {param.minimum:g}")
        if param.maximum is not None and num > param.maximum:
            raise ValueError(f"{param.key}: must be <= {param.maximum:g}")
        return int(num) if num == int(num) else num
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
            "name": {"en": p.name_en, "de": p.name_de},
            "help": {"en": p.help_en, "de": p.help_de},
            "field": p.field,
            "integration": p.field is None,
            "options": list(p.options),
            "min": p.minimum,
            "max": p.maximum,
            "unit": p.unit,
        }
        for p in PARAMS
    ]
