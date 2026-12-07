"""Writable numeric settings."""

from __future__ import annotations

import math
import time

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point
from .protocol import scale_write


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "number", async_add_entities, VigipoolNumber, entry)


class VigipoolNumber(VigipoolPointEntity, NumberEntity):
    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        self._attr_native_min_value = point.min_value if point.min_value is not None else 0
        self._attr_native_max_value = point.max_value if point.max_value is not None else 65535
        self._attr_native_step = point.step or 1
        self._attr_mode = NumberMode(point.number_mode)
        if point.unit:
            self._attr_native_unit_of_measurement = point.unit
        if point.device_class:
            self._attr_device_class = NumberDeviceClass(point.device_class)

    def _refresh(self) -> None:
        if self.point.kind == "timer_minutes":
            end = self.timer_end()
            self._attr_native_value = 0 if end is None else math.ceil((end - time.time()) / 60)
            return
        self._attr_native_value = self.scaled()

    async def async_set_native_value(self, value: float) -> None:
        if self.point.kind == "timer_minutes":
            await self._set_timer(int(value))
            return
        try:
            await self.async_write_raw(scale_write(value, self.point.divisor))
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    async def _set_timer(self, minutes: int) -> None:
        """Light timer as in the CCEI app: end time, then light_state = 3
        (switches the light on). 0 cancels it and leaves the light on."""
        dtype, name, qualifier = self.point.timer_state
        state_path = "/".join(self.point.timer_state)
        try:
            if minutes > 0:
                await self.async_write_raw(int(time.time()) + minutes * 60)
                await self.hub.async_publish(
                    self.module.prefix, dtype, name, qualifier, 3,
                    optimistic_paths=(state_path,),
                )
            elif self.timer_end() is not None:
                await self.hub.async_publish(
                    self.module.prefix, dtype, name, qualifier, 1,
                    optimistic_paths=(state_path,),
                )
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err
