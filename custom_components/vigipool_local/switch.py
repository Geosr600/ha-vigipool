"""On/off settings (raw 1/0)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "switch", async_add_entities, VigipoolSwitch, entry)


class VigipoolSwitch(VigipoolPointEntity, SwitchEntity):
    def _refresh(self) -> None:
        raw = self.raw_number()
        self._attr_is_on = None if raw is None else raw >= 1

    async def _write(self, raw: int) -> None:
        try:
            await self.async_write_raw(raw)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(0)
