"""Parameter vocabulary shared by service, overrides and admin panel.

Single source of truth: services.yaml and the service translations are
generated from this file (scripts/generate_services.py).
Every parameter can be set on a profile, a category and per call (Profile < Category < Call).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Param:
    """One notification parameter."""

    key: str
    type: str  # text | bool | select | number
    name_en: str
    name_de: str
    help_en: str
    help_de: str
    options: tuple[str, ...] = ()
    minimum: float | None = None
    maximum: float | None = None
    unit: str | None = None


PARAMS: tuple[Param, ...] = (
    Param(
        "title", "text", "Title", "Titel",
        "Title. Android: yes. LG TV: no, it is prepended to the message.",
        "Titel. Android: ja. LG TV: nein, wird der Nachricht vorangestellt.",
    ),
    Param(
        "tag", "text", "Tag", "Tag",
        "Identifier. A new message with the same tag replaces the old one, and the tag is used to clear it. "
        "Android: yes. LG TV: no (no replacing or clearing).",
        "Kennung. Eine neue Nachricht mit gleichem Tag ersetzt die alte, über den Tag wird sie auch gelöscht. "
        "Android: ja. LG TV: nein (kein Ersetzen/Löschen).",
    ),
    Param(
        "group", "text", "Group", "Gruppe",
        "Stacks notifications with the same group together. Android: yes. LG TV: no.",
        "Fasst Nachrichten mit gleicher Gruppe zusammen. Android: ja. LG TV: nein.",
    ),
    Param(
        "persistent", "bool", "Persistent", "Persistent",
        "Re-send the message after it was swiped away, until the clear action runs. "
        "Android: yes. LG TV: no.",
        "Nachricht nach dem Wegwischen erneut senden, bis die Lösch-Action läuft. "
        "Android: ja. LG TV: nein.",
    ),
    Param(
        "critical", "bool", "Critical", "Kritisch",
        "Bypass Do Not Disturb (alarm channel, high priority, no delay). Android: yes. LG TV: no.",
        "Umgeht „Nicht stören“ (Alarm-Kanal, hohe Priorität, ohne Verzögerung). Android: ja. LG TV: nein.",
    ),
    Param(
        "channel", "text", "Channel", "Kanal",
        "Android notification channel, created on first use. Ignored when critical. Android: yes. LG TV: no.",
        "Android-Benachrichtigungskanal, wird beim ersten Mal angelegt. Bei „kritisch“ ignoriert. "
        "Android: ja. LG TV: nein.",
    ),
    Param(
        "importance", "select", "Importance", "Wichtigkeit",
        "Importance of the channel (only applied when the channel is first created). Android: yes. LG TV: no.",
        "Wichtigkeit des Kanals (wirkt nur beim ersten Anlegen des Kanals). Android: ja. LG TV: nein.",
        options=("min", "low", "default", "high"),
    ),
    Param(
        "sticky", "bool", "Sticky", "Bleibt nach Tippen",
        "Keep the notification after tapping it. Android: yes. LG TV: no. Implied by persistent.",
        "Nachricht bleibt nach dem Antippen bestehen. Android: ja. LG TV: nein. Bei „persistent“ immer aktiv.",
    ),
    Param(
        "url", "text", "Tap target", "Sprungziel",
        "Opens when the notification is tapped, e.g. /lovelace/cameras or https://… Android: yes. LG TV: no.",
        "Wird beim Antippen geöffnet, z. B. /lovelace/cameras oder https://… Android: ja. LG TV: nein.",
    ),
    Param(
        "image", "text", "Image", "Bild",
        "Image URL or /local path. Android: shown in the notification. LG TV: shown as icon.",
        "Bild-URL oder /local-Pfad. Android: in der Nachricht. LG TV: als Icon.",
    ),
    Param(
        "icon", "text", "Icon", "Symbol",
        "Small status-bar icon as mdi:name, e.g. mdi:door-open. Android: yes. LG TV: no.",
        "Kleines Symbol in der Statusleiste als mdi:name, z. B. mdi:door-open. Android: ja. LG TV: nein.",
    ),
    Param(
        "color", "text", "Color", "Farbe",
        "Accent color as #RRGGBB. Android: yes. LG TV: no.",
        "Akzentfarbe als #RRGGBB. Android: ja. LG TV: nein.",
    ),
    Param(
        "tts", "bool", "Speak (TTS)", "Vorlesen (TTS)",
        "Speak the message instead of showing it. Android: yes. LG TV: no.",
        "Nachricht vorlesen statt anzeigen. Android: ja. LG TV: nein.",
    ),
    Param(
        "tts_stream", "select", "TTS volume stream", "TTS-Lautstärkekanal",
        "Audio stream for TTS. alarm_stream_max plays at full volume. Needs 'Speak'. Android: yes. LG TV: no.",
        "Audio-Kanal für TTS. alarm_stream_max spielt in voller Lautstärke. Braucht „Vorlesen“. Android: ja. LG TV: nein.",
        options=("alarm_stream", "alarm_stream_max"),
    ),
    Param(
        "auto_clear", "number", "Auto clear", "Automatisch löschen",
        "Remove the message after this many seconds. Needs a device that can clear (Android: yes, LG TV: no).",
        "Nachricht nach so vielen Sekunden löschen. Braucht ein Gerät, das löschen kann (Android: ja, LG TV: nein).",
        minimum=1, maximum=604800, unit="s",
    ),
)

PARAM_BY_KEY: dict[str, Param] = {p.key: p for p in PARAMS}


def is_empty(value: Any) -> bool:
    """Values that mean 'not set'."""
    return value is None or value == ""


def coerce(param: Param, value: Any) -> Any:
    """Coerce a (possibly templated, hence string) value to the parameter type."""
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
            raise ValueError(f"{param.key}: must be >= {param.minimum}")
        if param.maximum is not None and num > param.maximum:
            raise ValueError(f"{param.key}: must be <= {param.maximum}")
        return int(num) if num == int(num) else num
    value = str(value)
    if param.type == "select":
        value = value.strip().lower()
        if value not in param.options:
            raise ValueError(f"{param.key}: must be one of {', '.join(param.options)}")
    return value


def sanitize(values: dict[str, Any] | None, allowed: set[str] | None = None) -> dict[str, Any]:
    """Drop unknown/empty keys and coerce the rest. Raises ValueError on bad values."""
    result: dict[str, Any] = {}
    for key, value in (values or {}).items():
        param = PARAM_BY_KEY.get(key)
        if param is None or (allowed is not None and key not in allowed):
            continue
        coerced = coerce(param, value)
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
            "options": list(p.options),
            "min": p.minimum,
            "max": p.maximum,
            "unit": p.unit,
        }
        for p in PARAMS
    ]
