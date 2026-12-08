"""Versioned migrations of the stored data, run once by Home Assistant's Store.

Each step takes the data of one version and returns the data of the next. Only steps from the
last released version are kept; older steps are removed (see CLAUDE.md).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

PREFIX = "message:prefix"


def migrate_7_to_8(data: dict[str, Any]) -> dict[str, Any]:
    """Templates replace "message:prefix"; device profiles and categories keep no action buttons; actions
    lose their script field (call the script from the Home Assistant action)."""
    for profile in data.get("profiles", {}).values():
        options = profile.get("options", {})
        prefixed = [key for key, option in options.items() if option.get("field") == PREFIX]
        for key in prefixed:
            options[key]["field"] = None  # still available to the template
        template = "".join(f"{{% if {key} %}}{{{{ {key} }}}}: {{% endif %}}" for key in prefixed)
        profile.setdefault("title_template", "")
        profile.setdefault("message_template", f"{template}{{{{ message }}}}" if prefixed else "")
        if isinstance(options.get("actions"), dict):
            options["actions"]["default"] = None
    for category in data.get("categories", {}).values():
        category.get("overrides", {}).pop("actions", None)
    for action in data.get("actions", {}).values():
        action.pop("script", None)
    return data


MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    7: migrate_7_to_8,
}


def migrate(version: int, data: dict[str, Any]) -> dict[str, Any]:
    """Run every step from the stored version to the current one."""
    while version in MIGRATIONS:
        data = MIGRATIONS[version](data)
        version += 1
    return data
