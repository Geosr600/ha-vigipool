"""Selects (enumerated settings)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "select", async_add_entities, VigipoolSelect, entry)


class VigipoolSelect(VigipoolPointEntity, SelectEntity):
    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        # Several codes may share a label (Antea VS: 2 and 130 = "Normale");
        # the last one listed is the one written.
        self._attr_options = list(dict.fromkeys(point.value_map.values()))
        self._reverse = {label: code for code, label in point.value_map.items()}

    def _refresh(self) -> None:
        raw = self.raw_number()
        self._attr_current_option = None if raw is None else self.point.value_map.get(int(raw))

    async def async_select_option(self, option: str) -> None:
        try:
            await self.async_write_raw(self._reverse[option])
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err
