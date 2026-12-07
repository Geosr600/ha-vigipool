"""Sensors: declarative points + raw sensors for unknown modules (e.g. Antea)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_platform
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util
import voluptuous as vol

from .const import SIGNAL_NEW_MODULE, SIGNAL_NEW_TOPIC, SIGNAL_TANK_REFILL
from .entity import VigipoolEntity, VigipoolPointEntity, setup_point_platform
from .hub import Module, VigipoolHub
from .points import (
    LIGHT_BRIGHT_MAP,
    LIGHT_CODE_MAP,
    POINTS_BY_TYPE,
    Point,
    generic_point,
    has_tank,
    is_known_type,
)
from .protocol import (
    decode_flags,
    decode_schedule,
    decode_light_schedule,
    error_bits,
    format_version,
    parse_number,
    schedule_summary,
    update_schedule,
)

_ERROR_BIT_LABELS = {31: "dose max journalière atteinte (E24)"}

SERVICE_SET_SCHEDULE = "set_schedule"
SET_SCHEDULE_SCHEMA = {
    vol.Required("program"): vol.All(vol.Coerce(int), vol.Range(min=1, max=8)),
    vol.Optional("enabled"): cv.boolean,
    vol.Optional("days"): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("slots"): vol.All(cv.ensure_list, [dict]),
    vol.Optional("speed"): cv.string,
    vol.Optional("thermoregulated"): cv.boolean,
}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    hub: VigipoolHub = entry.runtime_data
    setup_point_platform(hub, "sensor", async_add_entities, VigipoolSensor, entry)
    entity_platform.async_get_current_platform().async_register_entity_service(
        SERVICE_SET_SCHEDULE, SET_SCHEDULE_SCHEMA, "async_set_schedule"
    )

    # Modules without a table (e.g. Tild RC, or a new CCEI product): typed
    # sensors for fields of the generic catalogue, raw sensors for the rest,
    # so their data is visible and can be mapped later.
    created: set[tuple[str, str]] = set()

    @callback
    def _add_raw(module: Module, path: str) -> None:
        if is_known_type(module.module_type):
            return
        point = generic_point(path)
        if point is not None:
            if point.platform != "sensor":
                return  # handled by binary_sensor platform
            key = (module.prefix, "gen_" + point.mqtt_name)
            entity: SensorEntity = VigipoolSensor(hub, module, point)
        else:
            key = (module.prefix, path)
            entity = VigipoolRawSensor(hub, module, path)
        if key in created:
            return
        created.add(key)
        async_add_entities([entity])

    @callback
    def _add_module(module: Module) -> None:
        for path in list(module.values):
            _add_raw(module, path)
        key = (module.prefix, "tank_remaining")
        if has_tank(module.module_type) and key not in created:
            created.add(key)
            async_add_entities([VigipoolTankSensor(hub, module)])

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_TOPIC.format(entry_id=hub.entry_id), _add_raw)
    )
    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_NEW_MODULE.format(entry_id=hub.entry_id), _add_module)
    )
    for module in list(hub.modules.values()):
        _add_module(module)


class VigipoolSensor(VigipoolPointEntity, SensorEntity):
    """Sensor described by a Point."""

    def __init__(self, hub: VigipoolHub, module: Module, point: Point) -> None:
        super().__init__(hub, module, point)
        if point.unit:
            self._attr_native_unit_of_measurement = point.unit
        if point.device_class:
            self._attr_device_class = SensorDeviceClass(point.device_class)
        if point.state_class:
            self._attr_state_class = SensorStateClass(point.state_class)
        if point.precision is not None:
            self._attr_suggested_display_precision = point.precision
        if point.kind == "enum":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = list(dict.fromkeys(point.value_map.values()))
        self._attr_extra_state_attributes = {}

    async def async_set_schedule(
        self, program: int, enabled: bool | None = None,
        days: list[str] | None = None, slots: list[dict] | None = None,
        speed: str | None = None, thermoregulated: bool | None = None,
    ) -> None:
        """Change one programme of a weekly schedule; the rest is kept."""
        point = self.point
        if point.kind != "schedule":
            await super().async_set_schedule()
        if point.mqtt_name != "filt_sched" and (
            speed is not None or thermoregulated is not None
        ):
            raise ServiceValidationError(
                "La vitesse et la thermorégulation ne concernent que le "
                "programme de filtration"
            )
        current = self.raw_text()
        # "s44_w" holds at most 43 characters, "s128_w" 127.
        size = parse_number(point.dtype[1:].split("_")[0])
        try:
            frame = update_schedule(
                current, program, enabled=enabled, days=days, slots=slots,
                speed=speed, thermoregulated=thermoregulated,
                max_chars=None if size is None else int(size) - 1,
            )
        except ValueError as err:
            raise ServiceValidationError(f"{point.name} : {err}") from err
        if frame == current.strip().upper():
            return
        dtype, name, qualifier = self.write_path_str().split("/")
        try:
            await self.hub.async_publish(
                self.module.prefix, dtype, name, qualifier, frame,
                optimistic_paths=(self._optimistic_path(),),
            )
        except ConnectionError as err:
            raise HomeAssistantError(str(err)) from err

    def _refresh(self) -> None:
        kind = self.point.kind
        if kind == "text":
            raw = self.raw_text()
            self._attr_native_value = raw.strip()[:255] if raw and raw.strip() else None
            return
        if kind == "timer_end":
            end = self.timer_end()
            if end is None:
                self._attr_native_value = "Aucune"
                self._attr_extra_state_attributes = {"fin": None}
            else:
                local = dt_util.as_local(datetime.fromtimestamp(end, tz=UTC))
                day = "" if local.date() == dt_util.now().date() else "demain "
                self._attr_native_value = f"{day}{local:%H:%M}"
                self._attr_extra_state_attributes = {"fin": local.isoformat()}
            return
        if kind == "version":
            self._attr_native_value = format_version(self.raw_text())
            return
        if kind in ("schedule", "light_schedule"):
            raw = self.raw_text()
            text = raw.strip() if raw else ""
            if kind == "light_schedule":
                programmes = decode_light_schedule(
                    text, LIGHT_CODE_MAP, LIGHT_BRIGHT_MAP,
                    {1: "Lente", 2: "Normale", 3: "Rapide"},
                ) if text else None
            else:
                programmes = decode_schedule(text) if text else None
            if not text:
                self._attr_native_value = None
                self._attr_extra_state_attributes = {}
            elif programmes is None:
                self._attr_native_value = "Format inconnu"
                self._attr_extra_state_attributes = {"trame": text}
            else:
                self._attr_native_value = schedule_summary(programmes)
                self._attr_extra_state_attributes = {
                    "programmes": programmes, "trame": text,
                }
            return
        raw = self.raw_number()
        if kind == "timestamp":
            self._attr_native_value = (
                datetime.fromtimestamp(int(raw), tz=UTC) if raw and raw > 0 else None
            )
            return
        if kind == "enum":
            self._attr_native_value = (
                None if raw is None else self.point.value_map.get(int(raw))
            )
            attrs = {"code": None if raw is None else int(raw)}
            if self.point.mqtt_name == "filt_speed" and raw is not None:
                attrs["forcee"] = bool(int(raw) & 0x80)
            self._attr_extra_state_attributes = attrs
        elif kind == "flags":
            labels = decode_flags(raw, self.point.value_map, self.point.flag_off_labels)
            if labels is None:
                self._attr_native_value = None
                return
            self._attr_native_value = ", ".join(labels)[:255] or self.point.zero_label
            self._attr_extra_state_attributes = {
                "code": int(raw), "bits": error_bits(raw),
            }
        elif kind in ("error_codes", "error_bits"):
            bits = error_bits(raw)
            if bits is None:
                self._attr_native_value = None
                return
            if not bits:
                self._attr_native_value = "OK"
            elif kind == "error_codes":
                self._attr_native_value = "+".join(f"E{b}" for b in bits)
            else:
                self._attr_native_value = ", ".join(
                    _ERROR_BIT_LABELS.get(b, f"bit {b}") for b in bits
                )
            self._attr_extra_state_attributes = {
                "raw": int(raw), "hex": f"0x{int(raw) & 0xFFFFFFFF:08X}", "bits": bits,
            }
        else:
            self._attr_native_value = self.scaled()


class VigipoolRawSensor(VigipoolEntity, SensorEntity):
    """One raw topic of an unmapped module."""

    def __init__(self, hub: VigipoolHub, module: Module, path: str) -> None:
        super().__init__(hub, module, "raw_" + path.replace("/", "_"))
        self.path = path
        dtype, name, qualifier = path.split("/")
        self._attr_name = f"{name} ({qualifier})"
        self._numeric = not dtype.startswith("s")
        if dtype.endswith("_w") or name in ("rssi", "sw_vers", "hw_vers", "serial_num"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        self._attr_extra_state_attributes: dict[str, Any] = {"mqtt_path": path, "dtype": dtype}

    def _refresh(self) -> None:
        raw = self.hub.get_raw(self.module.prefix, (self.path,))
        if raw is None:
            self._attr_native_value = None
            return
        value = parse_number(raw) if self._numeric else None
        if value is None:
            text = raw.strip()
            self._attr_native_value = text[:255] if text else None
        else:
            self._attr_native_value = int(value) if value.is_integer() else value


class VigipoolTankSensor(VigipoolEntity, SensorEntity, RestoreEntity):
    """Litres left in the dosing tank since the last refill.

    remaining = tank size (vol_bac, set on the device) - (total injected now -
    total injected at the last refill). The refill baseline survives restarts.
    """

    _attr_name = "Bidon restant"
    _attr_translation_key = "tank_remaining"
    _attr_native_unit_of_measurement = "L"
    _attr_device_class = SensorDeviceClass.VOLUME_STORAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 1
    _attr_icon = "mdi:bottle-tonic-outline"

    def __init__(self, hub: VigipoolHub, module: Module) -> None:
        super().__init__(hub, module, "tank_remaining")
        pts = {p.key: p for p in POINTS_BY_TYPE[module.module_type]}
        self._bac = pts["vol_bac"]
        self._total = pts["vol_total"]
        self._baseline: float | None = None
        self._refilled_at: datetime | None = None

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None:
            base = last.attributes.get("baseline_total")
            if isinstance(base, (int, float)):
                # The baseline is stored in litres: rescale it when the scale
                # of the total changed since it was saved (Phileo / Oxeo
                # total read in centilitres until 0.7.3).
                saved = last.attributes.get("baseline_divisor", 100)
                if not isinstance(saved, (int, float)) or saved <= 0:
                    saved = 100
                self._baseline = float(base) * saved / self._total.divisor
            when = last.attributes.get("refilled_at")
            if isinstance(when, str):
                self._refilled_at = dt_util.parse_datetime(when)
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass,
                SIGNAL_TANK_REFILL.format(entry_id=self.hub.entry_id, prefix=self.module.prefix),
                self.async_refill,
            )
        )
        await super().async_added_to_hass()

    def _litres(self, point: Point) -> float | None:
        value = parse_number(self.hub.get_raw(self.module.prefix, point.read_paths))
        if value is None or (point.filter_sentinel and int(value) in (65534, 65535)):
            return None
        return value / point.divisor

    @callback
    def async_refill(self) -> None:
        """Tank replaced: start counting from the current total."""
        self._baseline = self._litres(self._total)
        self._refilled_at = dt_util.utcnow()
        self._handle_update()

    def _refresh(self) -> None:
        capacity = self._litres(self._bac)
        total = self._litres(self._total)
        if total is not None and self._baseline is None:
            # First run: assume a full tank from now on.
            self._baseline = total
            self._refilled_at = dt_util.utcnow()
        used = None if total is None or self._baseline is None else max(0.0, total - self._baseline)
        if total is not None and self._baseline is not None and total < self._baseline:
            self._baseline = total  # counter reset on the device
            used = 0.0
        remaining = None if capacity is None or used is None else max(0.0, capacity - used)
        self._attr_native_value = None if remaining is None else round(remaining, 2)
        days_left = None
        if remaining is not None and used and self._refilled_at is not None:
            days = (dt_util.utcnow() - self._refilled_at).total_seconds() / 86400
            if days >= 1:
                per_day = used / days
                days_left = round(remaining / per_day) if per_day > 0 else None
        self._attr_extra_state_attributes = {
            "capacity": capacity,
            "used_since_refill": None if used is None else round(used, 2),
            "percent": None if remaining is None or not capacity else round(100 * remaining / capacity),
            "days_left": days_left,
            "baseline_total": self._baseline,
            "baseline_divisor": self._total.divisor,
            "refilled_at": self._refilled_at.isoformat() if self._refilled_at else None,
        }
