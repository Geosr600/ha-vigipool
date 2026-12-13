"""Writable numeric settings."""

from __future__ import annotations

import math
import time

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from homeassistant.const import EntityCategory

from .const import SIGNAL_NEW_MODULE, SIGNAL_UPDATE
from .entity import VigipoolEntity, VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point, has_tank, tank_point
from .protocol import parse_number, scale_write


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub: VigipoolHub = entry.runtime_data
    setup_point_platform(hub, "number", async_add_entities, VigipoolNumber, entry)
    done: set[str] = set()

    @callback
    def _add_module(module: Module) -> None:
        if module.prefix in done or not has_tank(module.module_type):
            return
        done.add(module.prefix)
        async_add_entities(
            [VigipoolTankCapacity(hub, module), VigipoolTankRemaining(hub, module)]
        )

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_MODULE.format(entry_id=hub.entry_id), _add_module)
    )
    for module in list(hub.modules.values()):
        _add_module(module)


class VigipoolTankCapacity(VigipoolEntity, NumberEntity, RestoreEntity):
    """Size of the dosing tank, kept in Home Assistant (not sent to the module).

    The module only knows what is left (vol_bac) and counts it down; the
    "Bidon remplacé" button writes this size back into vol_bac.
    Same unique id as the former vol_bac number: the entity is kept.
    """

    _attr_name = "Volume du bidon"
    _attr_translation_key = "vol_bac"
    _attr_native_unit_of_measurement = "L"
    _attr_native_min_value = 0.5
    _attr_native_max_value = 60
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:bottle-tonic"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub: VigipoolHub, module: Module) -> None:
        super().__init__(hub, module, "vol_bac")
        self._point = tank_point(module.module_type)

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        value = parse_number(last.state) if last is not None else None
        if value is not None and value > 0:
            self.hub.tank_capacity[self.module.prefix] = value
        await super().async_added_to_hass()
        # The "Bidon restant" sensor shows the size in its attributes.
        async_dispatcher_send(
            self.hass,
            SIGNAL_UPDATE.format(entry_id=self.hub.entry_id, prefix=self.module.prefix),
        )

    def _refresh(self) -> None:
        capacity = self.hub.tank_capacity.get(self.module.prefix)
        if capacity is None:
            # Never set: start from what the module reports as left.
            raw = parse_number(self.hub.get_raw(self.module.prefix, self._point.read_paths))
            if raw is not None and int(raw) not in (65534, 65535) and raw > 0:
                capacity = raw / self._point.divisor
                self.hub.tank_capacity[self.module.prefix] = capacity
        self._attr_native_value = capacity

    async def async_set_native_value(self, value: float) -> None:
        self.hub.tank_capacity[self.module.prefix] = value
        async_dispatcher_send(
            self.hass,
            SIGNAL_UPDATE.format(entry_id=self.hub.entry_id, prefix=self.module.prefix),
        )


class VigipoolTankRemaining(VigipoolEntity, NumberEntity):
    """Litres left in the dosing tank, writable (vol_bac of the module).

    For a tank that is not full: the "Bidon remplacé" button only writes the
    whole tank size. The "Bidon restant" sensor keeps showing the same value.
    """

    _attr_name = "Bidon restant (réglage)"
    _attr_translation_key = "tank_remaining_set"
    _attr_native_unit_of_measurement = "L"
    _attr_native_min_value = 0
    _attr_native_max_value = 60
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:bottle-tonic-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub: VigipoolHub, module: Module) -> None:
        super().__init__(hub, module, "tank_remaining_set")
        self._point = tank_point(module.module_type)

    def _refresh(self) -> None:
        raw = parse_number(self.hub.get_raw(self.module.prefix, self._point.read_paths))
        if raw is None or int(raw) in (65534, 65535):
            self._attr_native_value = None
        else:
            self._attr_native_value = round(raw / self._point.divisor, 2)

    async def async_set_native_value(self, value: float) -> None:
        point = self._point
        try:
            await self.hub.async_publish(
                self.module.prefix, point.dtype, point.mqtt_name,
                point.write_qualifier or point.qualifiers[0],
                scale_write(value, point.divisor),
                optimistic_paths=point.read_paths,
            )
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err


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
        if minutes > 0:
            self.check_cover_open()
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
