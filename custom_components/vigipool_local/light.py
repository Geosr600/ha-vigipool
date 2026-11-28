"""Lights (Tild VP lighting output, VigiBrio projector)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point
from .protocol import parse_number


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "light", async_add_entities, VigipoolLight, entry)


class VigipoolLight(VigipoolPointEntity, LightEntity):
    """On/off light, with 0-100 % brightness when the module has one."""

    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        mode = ColorMode.BRIGHTNESS if point.brightness else ColorMode.ONOFF
        self._attr_color_mode = mode
        self._attr_supported_color_modes = {mode}

    def _brightness_path(self) -> str | None:
        if not self.point.brightness:
            return None
        return "/".join(self.point.brightness)

    def _refresh(self) -> None:
        raw = self.raw_number()
        self._attr_is_on = None if raw is None else raw >= 1
        path = self._brightness_path()
        if path:
            pct = parse_number(self.hub.get_raw(self.module.prefix, (path,)))
            self._attr_brightness = None if pct is None else round(max(0, min(100, pct)) * 255 / 100)

    async def async_turn_on(self, **kwargs: Any) -> None:
        try:
            if ATTR_BRIGHTNESS in kwargs and self.point.brightness:
                dtype, name, qualifier = self.point.brightness
                pct = max(1, round(kwargs[ATTR_BRIGHTNESS] * 100 / 255))
                await self.hub.async_publish(
                    self.module.prefix, dtype, name, qualifier, pct,
                    optimistic_paths=(self._brightness_path(),),
                )
            await self.async_write_raw(1)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        try:
            await self.async_write_raw(0)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err
