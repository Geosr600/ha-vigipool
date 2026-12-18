"""Lights (Tild VP lighting output, VigiBrio projector)."""

from __future__ import annotations

import re
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point
from .protocol import parse_number

_RGB_RE = re.compile(r"^#([0-9A-Fa-f]{6})$")


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    setup_point_platform(entry.runtime_data, "light", async_add_entities, VigipoolLight, entry)


class VigipoolLight(VigipoolPointEntity, LightEntity):
    """On/off light, with brightness (0-100 % or steps) and effects when the
    module has them (Tild VP: colours / sequences and 4 intensity steps;
    VigiBrio: free colour and sequences, both on the x3_color text point)."""

    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        dimmable = bool(point.brightness or (point.level and point.level_map))
        mode = ColorMode.BRIGHTNESS if dimmable else ColorMode.ONOFF
        if point.effect and point.rgb_text:
            mode = ColorMode.RGB
        self._attr_color_mode = mode
        self._attr_supported_color_modes = {mode}
        if point.effect and point.effect_map:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = list(point.effect_map.values())
        elif point.effect and point.effect_frames:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = list(point.effect_frames)
            # Frames are compared without regard to the case of their hex digits.
            self._frame_names = {f.upper(): n for n, f in point.effect_frames.items()}

    @staticmethod
    def _path(parts: tuple[str, str, str] | None) -> str | None:
        return "/".join(parts) if parts else None

    def _raw(self, parts: tuple[str, str, str] | None) -> float | None:
        path = self._path(parts)
        return parse_number(self.hub.get_raw(self.module.prefix, (path,))) if path else None

    def _refresh(self) -> None:
        raw = self.raw_number()
        p = self.point
        self._attr_is_on = None if raw is None else raw >= 1
        if p.brightness:
            pct = self._raw(p.brightness)
            self._attr_brightness = None if pct is None else round(max(0, min(100, pct)) * 255 / 100)
        elif p.level and p.level_map:
            code = self._raw(p.level)
            pct = None if code is None else p.level_map.get(int(code))
            self._attr_brightness = None if pct is None else round(pct * 255 / 100)
        if p.effect and p.effect_map:
            code = self._raw(p.effect)
            self._attr_effect = None if code is None else p.effect_map.get(int(code))
        elif p.effect and (p.effect_frames or p.rgb_text):
            text = (self.hub.get_raw(self.module.prefix, (self._path(p.effect),)) or "").strip()
            if p.effect_frames:
                self._attr_effect = self._frame_names.get(text.upper())
            colour = _RGB_RE.match(text) if p.rgb_text else None
            # A sequence has no single colour: the last fixed one is kept.
            if colour:
                value = int(colour.group(1), 16)
                self._attr_rgb_color = (value >> 16, (value >> 8) & 0xFF, value & 0xFF)

    async def _publish(self, parts: tuple[str, str, str], raw: int | str) -> None:
        dtype, name, qualifier = parts
        await self.hub.async_publish(
            self.module.prefix, dtype, name, qualifier, raw,
            optimistic_paths=(self._path(parts),),
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        p = self.point
        if not self.is_on:
            self.check_cover_open()
        try:
            if ATTR_EFFECT in kwargs and p.effect and p.effect_map:
                codes = {v: k for k, v in p.effect_map.items()}
                if kwargs[ATTR_EFFECT] not in codes:
                    raise ServiceValidationError(f"Effet inconnu : {kwargs[ATTR_EFFECT]}")
                await self._publish(p.effect, codes[kwargs[ATTR_EFFECT]])
            elif ATTR_EFFECT in kwargs and p.effect and p.effect_frames:
                if kwargs[ATTR_EFFECT] not in p.effect_frames:
                    raise ServiceValidationError(f"Effet inconnu : {kwargs[ATTR_EFFECT]}")
                await self._publish(p.effect, p.effect_frames[kwargs[ATTR_EFFECT]])
            elif ATTR_RGB_COLOR in kwargs and p.effect and p.rgb_text:
                # Lower case, as CCEI's Jeedom plugin writes it.
                red, green, blue = (int(c) for c in kwargs[ATTR_RGB_COLOR])
                await self._publish(p.effect, f"#{red:02x}{green:02x}{blue:02x}")
            if ATTR_BRIGHTNESS in kwargs:
                pct = max(1, round(kwargs[ATTR_BRIGHTNESS] * 100 / 255))
                if p.brightness:
                    await self._publish(p.brightness, pct)
                elif p.level and p.level_map:
                    # Nearest intensity step (25 / 50 / 75 / 100 %).
                    code = min(p.level_map, key=lambda c: abs(p.level_map[c] - pct))
                    await self._publish(p.level, code)
            if not self.is_on:
                await self.async_write_raw(1)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_off(self, **kwargs: Any) -> None:
        try:
            await self.async_write_raw(0)
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err
