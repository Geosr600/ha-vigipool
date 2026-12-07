"""Buttons: "Bidon remplacé" on dosing modules (refills the tank counter)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SIGNAL_NEW_MODULE, SIGNAL_TANK_REFILL
from .entity import VigipoolEntity
from .hub import Module, VigipoolHub
from .points import has_tank, tank_point
from .protocol import scale_write


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub: VigipoolHub = entry.runtime_data
    done: set[str] = set()

    @callback
    def _add_module(module: Module) -> None:
        if module.prefix in done or not has_tank(module.module_type):
            return
        done.add(module.prefix)
        async_add_entities([VigipoolTankRefillButton(hub, module)])

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_MODULE.format(entry_id=hub.entry_id), _add_module)
    )
    for module in list(hub.modules.values()):
        _add_module(module)


class VigipoolTankRefillButton(VigipoolEntity, ButtonEntity):
    _attr_name = "Bidon remplacé"
    _attr_translation_key = "tank_refilled"
    _attr_icon = "mdi:bottle-tonic-plus-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, hub: VigipoolHub, module: Module) -> None:
        super().__init__(hub, module, "tank_refilled")

    async def async_press(self) -> None:
        """New tank: vol_bac (litres left, counted down by the module) is set
        back to the tank size entered in Home Assistant."""
        capacity = self.hub.tank_capacity.get(self.module.prefix)
        if not capacity:
            raise ServiceValidationError(
                "Renseignez d'abord « Volume du bidon » pour ce module"
            )
        point = tank_point(self.module.module_type)
        try:
            await self.hub.async_publish(
                self.module.prefix, point.dtype, point.mqtt_name,
                point.write_qualifier or point.qualifiers[0],
                scale_write(capacity, point.divisor),
                optimistic_paths=point.read_paths,
            )
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err
        async_dispatcher_send(
            self.hass,
            SIGNAL_TANK_REFILL.format(entry_id=self.hub.entry_id, prefix=self.module.prefix),
        )
