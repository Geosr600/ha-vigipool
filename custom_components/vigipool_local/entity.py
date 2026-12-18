"""Base entity and platform setup helpers."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
import time

from homeassistant.const import EntityCategory
from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_EXCLUDED,
    DOMAIN,
    MANUFACTURER,
    SIGNAL_AVAILABILITY,
    SIGNAL_NEW_MODULE,
    SIGNAL_UPDATE,
)
from .hub import Module, VigipoolHub
from .i18n import localize
from .points import Point, points_for
from .protocol import is_sentinel, parse_number, to_signed

_CATEGORIES = {"diagnostic": EntityCategory.DIAGNOSTIC, "config": EntityCategory.CONFIG}


def device_info(hub: VigipoolHub, module: Module) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, module.prefix)},
        connections={(CONNECTION_NETWORK_MAC, module.mac_formatted)},
        manufacturer=MANUFACTURER,
        model=module.model,
        name=module.model,
        serial_number=module.mac,
        sw_version=module.sw_version,
        hw_version=module.hw_version,
    )


class VigipoolEntity(Entity):
    """Entity bound to one module of the hub."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, hub: VigipoolHub, module: Module, unique_suffix: str) -> None:
        self.hub = hub
        self.module = module
        self._attr_unique_id = f"{module.prefix}_{unique_suffix}"
        self._attr_device_info = device_info(hub, module)
        # Name fixed on the class ("Bidon restant"...): shown in the user's language.
        fixed = getattr(self, "_attr_name", None)
        if isinstance(fixed, str):
            self._attr_name = self.localized(fixed)

    def localized(self, name: str) -> str:
        """French name of the tables, or its English form (see i18n.py)."""
        return localize(name, self.hub.hass.config.language)

    @property
    def available(self) -> bool:
        return self.hub.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_UPDATE.format(entry_id=self.hub.entry_id, prefix=self.module.prefix),
                self._handle_update,
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_AVAILABILITY.format(entry_id=self.hub.entry_id),
                self._handle_update,
            )
        )
        self._handle_update()

    @callback
    def _handle_update(self) -> None:
        self._refresh()
        if self.hass is not None:
            self.async_write_ha_state()

    def _refresh(self) -> None:
        """Recompute cached state from hub data (override)."""

    async def async_set_schedule(self, **kwargs) -> None:
        """Service vigipool_local.set_schedule (programme sensors override)."""
        raise ServiceValidationError(
            "Cette entité n'est pas un programme hebdomadaire Vigipool"
        )


class VigipoolPointEntity(VigipoolEntity):
    """Entity driven by a declarative Point."""

    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point.key)
        self.point = point
        self._attr_name = self.localized(point.name)
        # Stable key the Lovelace card uses to find entities (name stays explicit).
        self._attr_translation_key = point.key
        if point.icon:
            self._attr_icon = point.icon
        if point.category:
            self._attr_entity_category = _CATEGORIES[point.category]
        self._attr_entity_registry_enabled_default = point.enabled_default
        self._last_valid_raw: float | None = None

    @callback
    def _handle_update(self) -> None:
        self._update_label()
        super()._handle_update()

    def _update_label(self) -> None:
        """Append the configured type to the name, e.g. "Auxiliaire (Chauffage)"."""
        p = self.point
        if not p.label_paths:
            return
        raw = parse_number(self.hub.get_raw(self.module.prefix, p.label_paths))
        label = None if raw is None else p.label_map.get(int(raw))
        name = self.localized(p.name)
        self._attr_name = f"{name} ({self.localized(label)})" if label else name

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self.point.timer_state:
            # Timers count down without any MQTT message: refresh every 30 s.
            self.async_on_remove(async_track_time_interval(
                self.hass, self._handle_tick, timedelta(seconds=30)
            ))

    @callback
    def _handle_tick(self, _now: datetime) -> None:
        """Periodic refresh, in the event loop (a lambda would run in a thread)."""
        self._handle_update()

    def timer_end(self) -> int | None:
        """Unix end of a running timer, else None (timer points only)."""
        p = self.point
        if not p.timer_state:
            return None
        state = parse_number(self.hub.get_raw(self.module.prefix, ("/".join(p.timer_state),)))
        end = parse_number(self.raw_text())
        if state != 3 or not end or end <= time.time():
            return None
        return int(end)

    def check_cover_open(self) -> None:
        """Refuse a command the module ignores while the pool cover is closed
        (Tild VP lighting, as in the CCEI app). Unknown cover state: allowed."""
        paths = self.point.cover_lock
        if paths and parse_number(self.hub.get_raw(self.module.prefix, paths)) == 1:
            raise ServiceValidationError(
                "Ouvrez la couverture : le Tild n'allume pas l'éclairage "
                "quand elle est fermée"
            )

    def raw_text(self) -> str | None:
        return self.hub.get_raw(self.module.prefix, self.point.read_paths)

    def raw_number(self) -> float | None:
        """Latest valid numeric raw value (sentinels keep the previous value)."""
        raw = to_signed(parse_number(self.raw_text()), self.point.dtype)
        if raw is None:
            return self._last_valid_raw
        if self.point.filter_sentinel and is_sentinel(raw):
            return self._last_valid_raw
        self._last_valid_raw = raw
        return raw

    def scaled(self) -> float | int | None:
        raw = self.raw_number()
        if raw is None:
            return None
        if self.point.kind == "auto_temp":
            return round(raw / 10, 1) if raw > 60 else raw
        if self.point.divisor != 1:
            return raw / self.point.divisor
        return int(raw) if float(raw).is_integer() else raw

    def _optimistic_path(self) -> str:
        """Read path to update optimistically: the one currently in use.

        Never invents a path the module does not publish (a Tild VP without
        flow_on must keep reading filt_state).
        """
        paths = self.point.read_paths
        values = self.module.values
        for path in paths:
            if path in values:
                return path
        write = self.write_path_str()
        return write if write in paths else paths[0]

    def write_path_str(self) -> str:
        """Write path: the data type the module actually publishes, if seen."""
        values = self.module.values
        for path in self.point.write_candidates:
            if path in values:
                return path
        return self.point.write_path_str

    async def async_write_raw(self, raw: int) -> None:
        dtype, name, qualifier = self.write_path_str().split("/")
        await self.hub.async_publish(
            self.module.prefix, dtype, name, qualifier, raw,
            optimistic_paths=(self._optimistic_path(),),
        )
        for x_dtype, x_name, x_qual, x_raw in self.point.extra_writes:
            await self.hub.async_publish(
                self.module.prefix, x_dtype, x_name, x_qual, x_raw,
                optimistic_paths=(f"{x_dtype}/{x_name}/{x_qual}",),
            )


def excluded_ids(entry) -> set[str]:
    """Unique ids the user chose not to create (options flow)."""
    return set(entry.options.get(CONF_EXCLUDED, ()))


def setup_point_platform(
    hub: VigipoolHub,
    platform: str,
    async_add_entities: AddEntitiesCallback,
    entity_cls: Callable[[VigipoolHub, Module, Point], Entity],
    entry,
) -> None:
    """Create entities for known modules now and for modules that appear later."""
    done: set[str] = set()
    excluded = excluded_ids(entry)

    @callback
    def _add_module(module: Module) -> None:
        if module.prefix in done:
            return
        done.add(module.prefix)
        entities = [
            entity_cls(hub, module, p)
            for p in points_for(module.module_type, platform)
            if f"{module.prefix}_{p.key}" not in excluded
        ]
        if entities:
            async_add_entities(entities)

    entry.async_on_unload(
        async_dispatcher_connect(
            hub.hass, SIGNAL_NEW_MODULE.format(entry_id=hub.entry_id), _add_module
        )
    )
    for module in list(hub.modules.values()):
        _add_module(module)
