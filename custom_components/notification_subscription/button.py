"""Clear button per category: removes the category's messages on all devices."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .const import CLEAR_BUTTON, SUBENTRY_CATEGORIES
from .entity import CategoryEntity, track_new


PARALLEL_UPDATES = 0  # nothing is polled; actions run in parallel

async def async_setup_entry(hass, entry, async_add_entities) -> None:
    manager = entry.runtime_data
    track_new(
        hass, entry, manager,
        lambda cid: CategoryClearButton(manager, cid),
        lambda: manager.store.categories.keys(),
        async_add_entities,
        SUBENTRY_CATEGORIES,
    )


class CategoryClearButton(CategoryEntity, ButtonEntity):
    _attr_translation_key = "clear"

    def __init__(self, manager, category_id: str) -> None:
        super().__init__(manager, category_id)
        self._attr_unique_id = f"category_{category_id}_clear"

    async def async_press(self) -> None:
        await self._manager.async_clear({self._category_id}, reason=CLEAR_BUTTON)
