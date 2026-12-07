"""Binary sensors."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SIGNAL_NEW_MODULE, SIGNAL_NEW_TOPIC
from .entity import VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import Point, generic_point, is_known_type
from .protocol import parse_number


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub: VigipoolHub = entry.runtime_data
    setup_point_platform(hub, "binary_sensor", async_add_entities, VigipoolBinarySensor, entry)

    # Generic binary fields (flow_on, inject_on, ...) of unmapped modules.
    created: set[tuple[str, str]] = set()

    @callback
    def _add_generic(module: Module, path: str) -> None:
        if is_known_type(module.module_type):
            return
        point = generic_point(path)
        if point is None or point.platform != "binary_sensor":
            return
        key = (module.prefix, point.mqtt_name)
        if key in created:
            return
        created.add(key)
        async_add_entities([VigipoolBinarySensor(hub, module, point)])

    @callback
    def _add_module(module: Module) -> None:
        for path in list(module.values):
            _add_generic(module, path)

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_TOPIC.format(entry_id=hub.entry_id), _add_generic)
    )
    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_MODULE.format(entry_id=hub.entry_id), _add_module)
    )
    for module in list(hub.modules.values()):
        _add_module(module)


class VigipoolBinarySensor(VigipoolPointEntity, BinarySensorEntity):
    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        if point.device_class:
            self._attr_device_class = BinarySensorDeviceClass(point.device_class)

    def _refresh(self) -> None:
        raw = self.raw_number()
        p = self.point
        if raw is None:
            self._attr_is_on = None
        elif p.bit is not None:
            self._attr_is_on = bool(int(raw) & (1 << p.bit))
        elif p.on_outside is not None:
            self._attr_is_on = not p.on_outside[0] <= raw <= p.on_outside[1]
        elif p.on_if_gt is not None:
            self._attr_is_on = raw > p.on_if_gt
        else:
            self._attr_is_on = raw == p.on_value
        if p.or_flags is not None:
            paths, causes, blocked = p.or_flags
            flags = parse_number(self.hub.get_raw(self.module.prefix, paths))
            if flags is not None:
                run = bool(int(flags) & causes) and not int(flags) & blocked
                self._attr_is_on = bool(self._attr_is_on) or run
