"""Device profile types: which parameters a device type supports and how to send them.

Add a new device type (e.g. Alexa) by adding a ProfileType to PROFILE_TYPES.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProfileType:
    """A kind of notification target."""

    key: str
    name_en: str
    name_de: str
    supported: frozenset[str]
    build: Callable[[dict[str, Any]], dict[str, Any]]
    build_clear: Callable[[str], dict[str, Any]] | None = None
    can_resend: bool = False  # can detect a swipe-away and be re-sent
    defaults: dict[str, Any] = field(default_factory=dict)

    @property
    def can_clear(self) -> bool:
        """Whether a sent message can be removed again."""
        return self.build_clear is not None


def _build_android(p: dict[str, Any]) -> dict[str, Any]:
    message = p["message"]
    data: dict[str, Any] = {}
    if p.get("tts"):
        data["tts_text"] = message
        message = "TTS"
        if p.get("tts_stream"):
            data["media_stream"] = p["tts_stream"]
    for src, dst in (
        ("tag", "tag"),
        ("group", "group"),
        ("url", "clickAction"),
        ("image", "image"),
        ("icon", "notification_icon"),
        ("color", "color"),
    ):
        if p.get(src):
            data[dst] = p[src]
    if p.get("critical"):
        data.update(channel="alarm_stream", importance="high", ttl=0, priority="high")
    else:
        if p.get("channel"):
            data["channel"] = p["channel"]
        if p.get("importance"):
            data["importance"] = p["importance"]
    if p.get("sticky") or p.get("persistent"):
        data["sticky"] = "true"
    payload: dict[str, Any] = {"message": message}
    if p.get("title"):
        payload["title"] = p["title"]
    if data:
        payload["data"] = data
    return payload


def _clear_android(tag: str) -> dict[str, Any]:
    return {"message": "clear_notification", "data": {"tag": tag}}


def _build_lg_tv(p: dict[str, Any]) -> dict[str, Any]:
    message = f"{p['title']}: {p['message']}" if p.get("title") else p["message"]
    payload: dict[str, Any] = {"message": message}
    if p.get("image"):
        payload["data"] = {"icon": p["image"]}
    return payload


PROFILE_TYPES: dict[str, ProfileType] = {
    "android": ProfileType(
        key="android",
        name_en="Android (phone/tablet)",
        name_de="Android (Handy/Tablet)",
        supported=frozenset(
            {
                "title", "tag", "group", "persistent", "critical", "channel", "importance",
                "sticky", "url", "image", "icon", "color", "tts", "tts_stream", "auto_clear",
            }
        ),
        build=_build_android,
        build_clear=_clear_android,
        can_resend=True,
    ),
    "lg_tv": ProfileType(
        key="lg_tv",
        name_en="LG TV (webOS)",
        name_de="LG TV (webOS)",
        supported=frozenset({"title", "image"}),
        build=_build_lg_tv,
    ),
}


def meta() -> list[dict[str, Any]]:
    """Serializable description for the admin panel."""
    return [
        {
            "key": t.key,
            "name": {"en": t.name_en, "de": t.name_de},
            "supported": sorted(t.supported),
            "can_clear": t.can_clear,
            "can_resend": t.can_resend,
        }
        for t in PROFILE_TYPES.values()
    ]
