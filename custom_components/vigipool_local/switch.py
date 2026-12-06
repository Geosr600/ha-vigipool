"""On/off settings (raw 1/0)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform
from .protocol import parse_number


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "switch", async_add_entities, VigipoolSwitch, entry)


class VigipoolSwitch(VigipoolPointEntity, SwitchEntity):
    def _refresh(self) -> None:
        raw = self.raw_number()
        if raw is None:
            self._attr_is_on = None
        elif self.point.bit is not None:
            self._attr_is_on = bool(int(raw) & (1 << self.point.bit))
        else:
            self._attr_is_on = raw >= 1

    async def _write(self, on: bool) -> None:
        bit = self.point.bit
        if self.point.switch_raw is not None:
            raw = self.point.switch_raw[1 if on else 0]
        elif bit is None:
            raw = 1 if on else 0
        else:
            # Bit field: change one bit, keep the rest of the configuration.
            current = self.hub.get_raw(self.module.prefix, (self.write_path_str(),))
            value = parse_number(current)
            if value is None:
                raise HomeAssistantError(
                    f"{self.point.mqtt_name}: valeur actuelle inconnue, commande annulée "
                    "pour ne pas écraser la configuration"
                )
            raw = int(value) | (1 << bit) if on else int(value) & ~(1 << bit)
        try:
            await self.async_write_raw(raw)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._write(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._write(False)
