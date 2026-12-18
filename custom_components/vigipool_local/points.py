"""Declarative data-point tables per Vigipool module type.

Kept free of Home Assistant imports so it can be unit-tested on its own.
Device classes, units, etc. are plain strings and converted by the platforms.

Sources (MIT licensed, adapted):
- Phileo VP: TomTuTHub/tomtut-pool-dosing-vigipool (PHILEO_POINTS)
- Zelia VP:  echavet/vigipool (models.py, docs/ENTITIES.md)
- Other CCEI modules (Tild, Ofix, Daisy, AnteaM/OX/VS, Lynx, VigiBrio,
  VigiW@tt) and the generic field catalogue: CCEI's own
  developer-ccei-pool/home-assistant-vigipool(-installer) templates.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Point:
    """One Home Assistant entity backed by one (or more) MQTT data points."""

    key: str
    name: str
    platform: str  # sensor | binary_sensor | number | switch | select
    dtype: str  # e.g. "u16_r"
    mqtt_name: str  # e.g. "value_ph"
    # Read qualifiers, by priority. The first one that has a value wins.
    # (Phileo setpoints: "info" carries changes, "consigne" the retained
    # snapshot that can go stale after a change.)
    qualifiers: tuple[str, ...] = ("info",)
    write_qualifier: str | None = None  # defaults to qualifiers[0]
    divisor: float = 1.0  # user value = raw / divisor
    filter_sentinel: bool = False  # drop 65534/65535 raw values
    # Rendering
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    category: str | None = None  # "diagnostic" | "config" | None
    icon: str | None = None
    precision: int | None = None
    enabled_default: bool = True
    # sensor: "number" | "enum" | "text" | "timestamp" (unix s, 0 = none)
    #         | "auto_temp" (raw > 60 -> /10, as CCEI does)
    #         | "error_codes" (bit n = En, Zelia)
    #         | "error_bits" (bit list; bit 31 = daily max dose, Phileo/Oxeo)
    #         | "version" (sw_vers read in hex: 1328 = 0x530 -> "5.30")
    #         | "flags" (bit field: labels of value_map / flag_off_labels)
    #         | "schedule" (weekly programme frame, decoded in attributes)
    #         | "light_schedule" (lighting programme frame, read-only)
    #         | "timer_end" (unix end of a timer: "21:30", or "Aucune")
    # number: "timer_minutes" (minutes left on a unix end time; writing
    #         sets the end time and the timer state)
    kind: str = "number"
    value_map: dict[int, str] = field(default_factory=dict)  # enum/select
    # binary_sensor
    on_if_gt: float | None = None
    on_value: float | None = 1.0
    bit: int | None = None  # binary sensor on a single bit of the raw value
    on_outside: tuple[float, float] | None = None  # on below min or above max
    # Also on when a bit field read on `paths` has a bit of `causes` set and
    # none of `blocked`: (paths, causes, blocked).
    or_flags: tuple[tuple[str, ...], int, int] | None = None
    # Light timer (kind "timer_end" / "timer_minutes"): lighting state data
    # point, 3 = on with the timer running (Tild VP).
    timer_state: tuple[str, str, str] | None = None
    # switch: fixed raw values written for (off, on), instead of 0/1 or of
    # changing `bit` in the current value
    switch_raw: tuple[int, int] | None = None
    # number
    min_value: float | None = None
    max_value: float | None = None
    step: float | None = None
    number_mode: str = "box"
    # light: optional brightness data point (0-100 %), same prefix
    brightness: tuple[str, str, str] | None = None
    # light: colour / sequence data point shown as the light's effects
    # (raw code -> name), and stepped intensity (raw code -> %), same prefix
    effect: tuple[str, str, str] | None = None
    effect_map: dict[int, str] = field(default_factory=dict)
    level: tuple[str, str, str] | None = None
    level_map: dict[int, int] = field(default_factory=dict)
    # light: the `effect` data point is a text one (VigiBrio x3_color). It
    # holds either a sequence frame (effect name -> frame) or, with
    # `rgb_text`, a fixed colour written "#rrggbb".
    effect_frames: dict[str, str] = field(default_factory=dict)
    rgb_text: bool = False
    # sensor "text": label shown for a known raw text (e.g. a sequence frame)
    text_labels: dict[str, str] = field(default_factory=dict)
    # Pool cover contact (read paths, 1 = closed) that locks this command: the
    # Tild VP does not switch its lighting on while the cover is closed.
    cover_lock: tuple[str, ...] = ()
    # Extra raw writes sent after the main one: (dtype, name, qualifier, raw)
    extra_writes: tuple[tuple[str, str, str, int], ...] = ()
    # Full read paths ("dtype/name/qualifier"), by priority, when the state is
    # read from another data point than the one written (Tild VP filtration:
    # written on filt_state, actual pump state on flow_on).
    state_paths: tuple[str, ...] = ()
    # Dynamic name suffix: label of the raw value found on label_paths
    # (e.g. the configured type of an auxiliary output).
    label_paths: tuple[str, ...] = ()
    label_map: dict[int, str] = field(default_factory=dict)
    # Other data types the same point may be published with (Tild VP:
    # filt_state is u8_w in CCEI's templates, u16_w on live boxes). Read on
    # all of them; written on the one actually seen (dtype by default).
    alt_dtypes: tuple[str, ...] = ()
    # flags: labels for clear bits, and state when no label applies
    flag_off_labels: dict[int, str] = field(default_factory=dict)
    zero_label: str = "Aucun"

    @property
    def read_paths(self) -> tuple[str, ...]:
        if self.state_paths:
            return self.state_paths
        return tuple(
            f"{d}/{self.mqtt_name}/{q}"
            for q in self.qualifiers
            for d in (self.dtype, *self.alt_dtypes)
        )

    @property
    def write_candidates(self) -> tuple[str, ...]:
        """Write paths by priority: the one already reported is used."""
        _, name, qualifier = self.write_path
        return tuple(f"{d}/{name}/{qualifier}" for d in (self.dtype, *self.alt_dtypes))

    @property
    def write_path_str(self) -> str:
        return "/".join(self.write_path)

    @property
    def write_path(self) -> tuple[str, str, str]:
        return (self.dtype, self.mqtt_name, self.write_qualifier or self.qualifiers[0])


# ---------------------------------------------------------------------------
# Common diagnostics shared by every module
# ---------------------------------------------------------------------------
def _common(*, rssi: bool = True, firmware: bool = True) -> tuple[Point, ...]:
    pts: list[Point] = []
    if rssi:
        pts.append(Point("rssi", "Signal", "sensor", "i8_r", "rssi", ("info",),
                         unit="dBm", device_class="signal_strength",
                         state_class="measurement", category="diagnostic"))
    if firmware:
        pts.append(Point("sw_vers", "Firmware", "sensor", "u16_r", "sw_vers",
                         ("info",), kind="version", category="diagnostic"))
    pts.append(Point("serial_num", "Numéro de série", "sensor", "s33_r",
                     "serial_num", ("info",), kind="text", category="diagnostic",
                     enabled_default=False))
    return tuple(pts)


# Seen on live Phileo VP / Zelia VP / Antea OX units (not in CCEI's templates
# for the other modules, so kept out of _common).
_HW_VERS = Point("hw_vers", "Version matérielle", "sensor", "u8_r", "hw_vers",
                 ("info",), kind="text", category="diagnostic")
_SERIAL = Point("serial_num", "Numéro de série", "sensor", "s33_r", "serial_num",
                ("info",), kind="text", category="diagnostic",
                enabled_default=False)
# 1 while the module is linked to the Vigipool cloud server.
_SERVER_ON = Point("server_on", "Cloud Vigipool", "binary_sensor", "u8_r",
                   "server_on", ("info",), device_class="connectivity",
                   category="diagnostic")
# Unix date stored by the module (same value as the probe date on a Phileo).
# Seen on every live module (CCEI Tild VP, Antea VS, Phileo VP, Oxeo VP,
# Zelia VP). model_id is also the first byte of serial_num.
_MODEL_ID = Point("model_id", "Identifiant de modèle", "sensor", "u8_r",
                  "model_id", ("info",), category="diagnostic", precision=0,
                  enabled_default=False)
_MQTT_CONNECTED = Point("mqtt_connected", "Liaison MQTT", "binary_sensor",
                        "u8_r", "mqtt_connected", ("info",),
                        device_class="connectivity", category="diagnostic",
                        enabled_default=False)


def _source(name: str, label: str) -> Point:
    """Module whose measurement a setting uses (own prefix, another one or "+").

    Qualifier "source" on live Tild/Phileo/Oxeo boxes, "info" on the Zelia.
    """
    return Point(name, label, "sensor", "s44_w", name, ("source", "info"),
                 kind="text", category="diagnostic", enabled_default=False)


_DATE_MES = Point("commissioning_date", "Mise en service", "sensor", "u32_w",
                  "date_mes", ("info",), kind="timestamp",
                  device_class="timestamp", category="diagnostic")

# ---------------------------------------------------------------------------
# Phileo VP (pH regulation) — prefix "phileox_"
# ---------------------------------------------------------------------------
PHILEO_POINTS: tuple[Point, ...] = (
    Point("ph", "pH", "sensor", "u16_r", "value_ph", ("value",), divisor=100,
          filter_sentinel=True, device_class="ph", state_class="measurement",
          precision=2),
    Point("ph_setpoint", "Consigne pH", "number", "u16_w", "consigne_ph",
          ("info", "consigne"), write_qualifier="consigne", divisor=100,
          filter_sentinel=True, min_value=6.8, max_value=7.6, step=0.05,
          icon="mdi:target", category="config"),
    Point("inject_on", "Pompe doseuse", "binary_sensor", "u8_r", "inject_on",
          ("value",), device_class="running", icon="mdi:pump"),
    Point("flow_on", "Débit", "binary_sensor", "u8_r", "flow_on", ("value",),
          device_class="moving", icon="mdi:waves"),
    Point("vol_24h", "Injecté aujourd'hui", "sensor", "u16_r", "vol_24h_inject",
          ("info", "value"), divisor=100, unit="L", device_class="volume",
          state_class="total_increasing", precision=2),
    # Whole litres on live Phileo VP / Oxeo VP (67 = 67 L), unlike the daily
    # volume and the tank settings, which are in centilitres.
    Point("vol_total", "Injecté total", "sensor", "u16_r", "vol_tot_inject",
          ("value",), unit="L", device_class="volume",
          state_class="total_increasing", precision=0),
    Point("vol_bac", "Bidon restant", "tank", "u16_w", "vol_bac", ("info",),
          divisor=100, filter_sentinel=True, unit="L", min_value=1,
          max_value=60, step=1, category="config", icon="mdi:bottle-tonic"),
    Point("vol_max_24h", "Dose max par jour", "number", "u16_w", "vol_max_24h",
          ("info",), divisor=100, filter_sentinel=True, unit="L", min_value=0,
          max_value=3, step=0.1, category="config", icon="mdi:cup-water"),
    Point("max_dose_reached", "Dose max journalière atteinte", "binary_sensor",
          "u32_r", "error", ("info",), bit=31, device_class="problem",
          category="diagnostic"),
    Point("fault", "Défaut", "binary_sensor", "u32_r", "error", ("info",),
          on_if_gt=0, on_value=None, device_class="problem",
          category="diagnostic"),
    Point("error", "Registre d'erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_bits", category="diagnostic"),
    Point("mode", "Mode pH", "sensor", "u8_r", "mode_ph", ("info",),
          kind="enum", value_map={0: "pH-", 1: "pH+"}, category="diagnostic"),
    Point("spa_mode", "Mode spa", "switch", "u8_w", "spa_mode", ("info",),
          category="config", icon="mdi:hot-tub"),
    Point("winter_mode", "Mode hivernage", "switch", "u8_w", "winter_mode",
          ("info",), category="config", icon="mdi:snowflake"),
    Point("rssi", "Signal Wi-Fi", "sensor", "i8_r", "rssi", ("info",),
          unit="dBm", device_class="signal_strength", state_class="measurement",
          category="diagnostic"),
    Point("sw_vers", "Firmware", "sensor", "u16_r", "sw_vers", ("info",),
          kind="version", category="diagnostic"),
    # Probe calibration. The pH offset is read-only: its raw scale is not
    # confirmed, and a wrong write would skew acid dosing.
    Point("ph_calibration_target", "Cible de calibration pH", "number", "u16_w",
          "ph_calibration_target", ("info",), divisor=100, filter_sentinel=True,
          min_value=4, max_value=10, step=0.01, category="config",
          enabled_default=False),
    Point("ph_adjust", "Correction pH (brut)", "sensor", "i8_w", "ph_adjust",
          ("info",), category="diagnostic", precision=0, enabled_default=False),
    Point("probe_date", "Mise en service de la sonde", "sensor", "u32_w",
          "date_mes_ph", ("info", "value"), kind="timestamp",
          device_class="timestamp", category="diagnostic"),
    _source("source_ph", "Source pH"),
    _DATE_MES, _SERVER_ON, _HW_VERS, _SERIAL, _MODEL_ID, _MQTT_CONNECTED,
)

# ---------------------------------------------------------------------------
# Oxeo VP (liquid chlorine dosing, relayed by a Phileo) — prefix "oxeox_"
# ---------------------------------------------------------------------------
OXEO_POINTS: tuple[Point, ...] = (
    Point("orp", "Redox (ORP)", "sensor", "u16_r", "value_orp", ("value",),
          filter_sentinel=True, unit="mV", device_class="voltage",
          state_class="measurement", precision=0),
    Point("orp_setpoint", "Consigne redox", "number", "u16_w", "consigne_orp",
          ("info", "consigne"), write_qualifier="consigne",
          filter_sentinel=True, unit="mV", min_value=500, max_value=750,
          step=10, category="config", icon="mdi:target"),
    # The Oxeo stops dosing outside 100-900 mV: it takes it as a probe fault
    # (CCEI manual, MPNT0466).
    Point("orp_invalid", "Mesure redox invalide", "binary_sensor", "u16_r",
          "value_orp", ("value",), filter_sentinel=True, on_outside=(100, 900),
          device_class="problem", category="diagnostic"),
    Point("inject_on", "Pompe doseuse", "binary_sensor", "u8_r", "inject_on",
          ("value",), device_class="running", icon="mdi:pump"),
    Point("vol_24h", "Injecté aujourd'hui", "sensor", "u16_r", "vol_24h_inject",
          ("info", "value"), divisor=100, unit="L", device_class="volume",
          state_class="total_increasing", precision=2),
    # Whole litres on live Phileo VP / Oxeo VP (67 = 67 L), unlike the daily
    # volume and the tank settings, which are in centilitres.
    Point("vol_total", "Injecté total", "sensor", "u16_r", "vol_tot_inject",
          ("value",), unit="L", device_class="volume",
          state_class="total_increasing", precision=0),
    Point("vol_bac", "Bidon restant", "tank", "u16_w", "vol_bac", ("info",),
          divisor=100, filter_sentinel=True, unit="L", min_value=0,
          max_value=50, step=1, category="config"),
    Point("vol_max_24h", "Dose max par jour", "number", "u16_w", "vol_max_24h",
          ("info",), divisor=100, filter_sentinel=True, unit="L", min_value=0,
          max_value=5, step=0.1, category="config"),
    Point("max_dose_reached", "Dose max journalière atteinte", "binary_sensor",
          "u32_r", "error", ("info",), bit=31, device_class="problem",
          category="diagnostic"),
    Point("fault", "Défaut", "binary_sensor", "u32_r", "error", ("info",),
          on_if_gt=0, on_value=None, device_class="problem",
          category="diagnostic"),
    Point("error", "Registre d'erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_bits", category="diagnostic"),
    Point("rssi", "Signal", "sensor", "i8_r", "rssi", ("info",), unit="dBm",
          device_class="signal_strength", state_class="measurement",
          category="diagnostic"),
    Point("sw_vers", "Firmware", "sensor", "u16_r", "sw_vers", ("info",),
          kind="version", category="diagnostic"),
    # Seen on a live Oxeo VP (kalhimeo/ha-tild-vp). Each module has its own
    # switch; the others follow through their own firmware.
    # Priority: chlorine dosing only while the pH is correct (CCEI app).
    Point("priority", "Priorité pH", "switch", "u8_w", "priority", ("info",),
          category="config", icon="mdi:priority-high"),
    Point("winter_mode", "Mode hivernage", "switch", "u8_w", "winter_mode",
          ("info",), category="config", icon="mdi:snowflake"),
    Point("probe_date", "Mise en service de la sonde", "sensor", "u32_w",
          "date_mes_orp", ("info", "value"), kind="timestamp",
          device_class="timestamp", category="diagnostic",
          enabled_default=False),
    # Seen on a live Oxeo VP (December 2026 capture).
    Point("spa_mode", "Mode spa", "switch", "u8_w", "spa_mode", ("info",),
          category="config", icon="mdi:hot-tub"),
    Point("mode", "Mode redox (code)", "sensor", "u8_r", "mode_orp", ("info",),
          category="diagnostic", precision=0, enabled_default=False),
    # Probe calibration. As on the Phileo, the offset stays read-only: a wrong
    # write would skew chlorine dosing.
    Point("orp_calibration_target", "Cible de calibration redox", "number",
          "u16_w", "orp_calibration_target", ("info",), filter_sentinel=True,
          unit="mV", min_value=550, max_value=750, step=10, category="config",
          enabled_default=False),
    # Manual offset, ±200 mV in 20 mV steps in the app. Read-only.
    Point("orp_adjust", "Correction redox", "sensor", "i16_w",
          "orp_adjust", ("info",), unit="mV", category="diagnostic",
          precision=0, enabled_default=False),
    _source("source_orp", "Source redox"),
    replace(_HW_VERS, enabled_default=False), _SERIAL, _SERVER_ON, _DATE_MES,
    _MODEL_ID, _MQTT_CONNECTED,
)

# ---------------------------------------------------------------------------
# Zelia VP (salt electrolyser) — prefix "zelix_"
# ---------------------------------------------------------------------------
ZELIA_MODE_MAP = {0: "Arrêt", 1: "Programmé", 2: "Auto", 3: "Régulé"}
ZELIA_PROD_MAP = {0: "Arrêt", 1: "Production", 2: "Inversion de polarité"}
ZELIA_HARDNESS_MAP = {0: "Très douce", 1: "Douce", 2: "Plutôt douce", 3: "Plutôt dure",
                      4: "Dure", 5: "Très dure"}

ZELIA_POINTS: tuple[Point, ...] = (
    Point("water_temp", "Température de l'eau", "sensor", "u16_r", "value_temp",
          ("value",), divisor=10, filter_sentinel=True, unit="°C",
          device_class="temperature", state_class="measurement", precision=1),
    Point("prod_chlore", "Production de chlore", "sensor", "u8_r", "prod_chlore",
          ("value",), unit="g/h", state_class="measurement", precision=0,
          icon="mdi:flask"),
    Point("prod_state", "État production", "sensor", "u8_r", "prod_on",
          ("value",), kind="enum", value_map=ZELIA_PROD_MAP),
    Point("production", "Production active", "binary_sensor", "u8_r", "prod_on",
          ("value",), on_if_gt=0, on_value=None, device_class="running"),
    Point("flow_on", "Débit", "binary_sensor", "u8_r", "flow_on", ("value",),
          device_class="moving", icon="mdi:waves"),
    # couv_on = 1 when the cover is closed. Shown as an "opening" sensor
    # (on = open), so Home Assistant reads "Ouverte" / "Fermée".
    Point("cover", "Couverture", "binary_sensor", "u8_r", "couv_on",
          ("value",), on_value=0.0, device_class="opening", icon="mdi:pool"),
    Point("conductivity", "Conductivité", "sensor", "u16_r", "value_cond",
          ("value",), unit="mS/cm", state_class="measurement", precision=0),
    Point("voltage", "Tension cellule", "sensor", "u16_r", "voltage_ely",
          ("value",), unit="V", device_class="voltage",
          state_class="measurement", category="diagnostic"),
    Point("current", "Courant cellule", "sensor", "u16_r", "current_ely",
          ("value",), divisor=10, unit="A", device_class="current",
          state_class="measurement", category="diagnostic", precision=1),
    Point("duration_done", "Durée de production du jour", "sensor", "u16_r",
          "ely_duration_in_minut", ("value",), unit="min",
          device_class="duration", state_class="measurement"),
    Point("duration_target", "Durée de production cible", "sensor", "u16_r",
          "ely_duration_compensated", ("value",), unit="min",
          device_class="duration", state_class="measurement"),
    Point("internal_temp", "Température interne", "sensor", "u16_r",
          "value_temp_int", ("value",), divisor=10, filter_sentinel=True,
          unit="°C", device_class="temperature", state_class="measurement",
          category="diagnostic", precision=1),
    Point("mode_ely", "Mode électrolyse", "select", "u8_w", "mode_ely",
          ("info",), value_map=ZELIA_MODE_MAP, icon="mdi:cog",
          # Selecting a normal mode also ends a running shock (as the app does).
          extra_writes=(("u8_w", "mode_choc", "info", 0),)),
    Point("mode_choc", "Mode choc", "switch", "u8_w", "mode_choc", ("info",),
          icon="mdi:flash"),
    Point("winter_mode", "Mode hivernage", "switch", "u8_w", "winter_mode",
          ("info",), category="config", icon="mdi:snowflake"),
    # Water hardness (sets the polarity-reversal cycle of the cell)
    Point("water_hardness", "Dureté de l'eau", "select", "u8_w", "water_hardness",
          ("info",), value_map=ZELIA_HARDNESS_MAP, category="config",
          icon="mdi:water-opacity"),
    Point("power_ely", "Puissance", "number", "u8_w", "power_ely", ("info",),
          unit="%", min_value=0, max_value=100, step=1, number_mode="slider",
          category="config"),
    Point("duration_theo", "Durée de production théorique", "number", "u8_w",
          "ely_duration_theo", ("info",), unit="h", min_value=1, max_value=24,
          step=1, category="config"),
    Point("choc_duration", "Durée du choc", "number", "u8_w", "choc_duration",
          ("info",), unit="h", min_value=1, max_value=24, step=1,
          category="config"),
    Point("temp_min_off", "Température mini de production", "number", "u16_w",
          "temp_min_off_ely", ("info",), divisor=10, filter_sentinel=True,
          unit="°C", min_value=10, max_value=25, step=0.5, category="config"),
    # Used by the "Régulé" mode (production driven by the ORP measurement)
    Point("consigne_orp", "Consigne redox", "number", "u16_w", "consigne_orp",
          ("info",), filter_sentinel=True, unit="mV", min_value=500, max_value=800,
          step=10, category="config", icon="mdi:target"),
    Point("fault", "Défaut", "binary_sensor", "u32_r", "error", ("info",),
          on_if_gt=0, on_value=None, device_class="problem",
          category="diagnostic"),
    Point("error", "Code erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_codes", category="diagnostic"),
    Point("rssi", "Signal", "sensor", "i8_r", "rssi", ("info",), unit="dBm",
          device_class="signal_strength", state_class="measurement",
          category="diagnostic"),
    Point("sw_vers", "Firmware", "sensor", "u16_r", "sw_vers", ("info",),
          kind="version", category="diagnostic"),
    Point("cell_type", "Type de cellule (code)", "sensor", "u8_r", "cell_type",
          ("value",), category="diagnostic", precision=0, enabled_default=False),
    # Raw, read-only: units/scales of these settings are not confirmed.
    Point("temp_adjust", "Correction température (brut)", "sensor", "i8_w",
          "temp_adjust", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("temp_accuracy", "Précision température (code)", "sensor", "u8_w",
          "temp_accuracy", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("refresh", "Intervalle de rafraîchissement (brut)", "sensor", "u16_w",
          "refresh", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    # Module feeding the ORP of the "Régulé" mode ("+" = any module)
    _source("source_orp", "Source redox"),
    _DATE_MES, _SERVER_ON, _HW_VERS, _SERIAL, _MODEL_ID, _MQTT_CONNECTED,
)

# ---------------------------------------------------------------------------
# Antea OX (ORP transmitter feeding the Zelia) — prefix "anteaox_"
# Topics observed on a live unit + CCEI template anteaox.yaml
# ---------------------------------------------------------------------------
ANTEAOX_POINTS: tuple[Point, ...] = (
    Point("orp", "Redox (ORP)", "sensor", "u16_r", "value_orp", ("value",),
          filter_sentinel=True, unit="mV", device_class="voltage",
          state_class="measurement", precision=0),
    Point("flow_on", "Débit", "binary_sensor", "u8_r", "flow_on", ("value",),
          device_class="moving", icon="mdi:waves"),
    Point("winter_mode", "Mode hivernage", "switch", "u8_w", "winter_mode",
          ("info",), category="config", icon="mdi:snowflake"),
    Point("orp_calibration_target", "Cible de calibration redox", "number",
          "u16_w", "orp_calibration_target", ("info",), filter_sentinel=True,
          unit="mV", min_value=200, max_value=900, step=10, category="config",
          enabled_default=False),
    Point("orp_adjust", "Correction redox", "number", "i16_w", "orp_adjust",
          ("info",), unit="mV", min_value=-200, max_value=200, step=1,
          category="config", enabled_default=False),
    Point("probe_date", "Mise en service de la sonde", "sensor", "u32_w",
          "date_mes_orp", ("info", "value"), kind="timestamp",
          device_class="timestamp", category="diagnostic"),
    Point("last_measure", "Dernière mesure", "sensor", "u32_w", "date_mes",
          ("info",), kind="timestamp", device_class="timestamp",
          category="diagnostic", enabled_default=False),
    Point("fault", "Défaut", "binary_sensor", "u32_r", "error", ("info",),
          on_if_gt=0, on_value=None, device_class="problem",
          category="diagnostic"),
    Point("error", "Registre d'erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_bits", category="diagnostic"),
    Point("priority", "Priorité (code)", "sensor", "u8_w", "priority", ("info",),
          category="diagnostic", precision=0, enabled_default=False),
    _SERVER_ON, _HW_VERS,
    *_common(),
)

# ---------------------------------------------------------------------------
# CCEI catalogue (developer-ccei-pool templates), modules not owned here
# ---------------------------------------------------------------------------
MODE_MAP = {0: "OFF", 1: "ON", 2: "PROG", 3: "AUTO"}

# Lighting codes shared by Tild VP and Antea M (CCEI jeedom-vigipool,
# vigipool_modal_light(_m).php): colours 0-11, sequences 16-22.
LIGHT_CODE_MAP = {
    0: "Blanc chaud", 1: "Blanc froid", 2: "Bleu", 3: "Lagon", 4: "Cyan",
    5: "Violet", 6: "Magenta", 7: "Rose", 8: "Rouge", 9: "Orange", 10: "Vert",
    11: "Favori", 16: "Séquence Dégradé", 17: "Séquence Arc-en-ciel",
    18: "Séquence Parade", 19: "Séquence Techno", 20: "Séquence Horizon",
    21: "Séquence Aléatoire", 22: "Séquence Magique",
}
LIGHT_BRIGHT_MAP = {0: "25 %", 1: "50 %", 2: "75 %", 3: "100 %"}
LIGHT_SPEED_MAP = {0: "Lente", 1: "Normale", 2: "Rapide"}

# Auxiliary output type (label used to name the auxiliary entities).
TILD_AUX_TYPE_MAP = {1: "Aucun", 2: "Chauffage", 3: "Traitement",
                     4: "Surpresseur", 6: "Régulation Orp"}
ANTEAM_AUX1_TYPE_MAP = {1: "Traitement", 2: "Chauffage", 3: "Surpresseur",
                        4: "Traitement Orp"}
TILD_AUX_STATE_MAP = {0: "Arrêt", 1: "Asservi à la filtration",
                      2: "Consigne de température atteinte",
                      3: "Sous la température mini", 4: "Démarrage imminent",
                      5: "Mesure redox incorrecte", 16: "Arrêt (code 16)"}

# State-only data points ("u8_r"): qualifier not documented, both tried.
def _state(dtype: str, name: str) -> tuple[str, ...]:
    return (f"{dtype}/{name}/value", f"{dtype}/{name}/info")


def _light_settings() -> tuple[Point, ...]:
    return (
        Point("light_code", "Couleur / séquence", "select", "u8_w", "light_code",
              ("info",), value_map=LIGHT_CODE_MAP, icon="mdi:palette"),
        Point("light_bright", "Intensité de l'éclairage", "select", "u8_w",
              "light_bright", ("info",), value_map=LIGHT_BRIGHT_MAP,
              icon="mdi:brightness-6"),
        Point("light_speed", "Vitesse des séquences", "select", "u8_w",
              "light_speed", ("info",), value_map=LIGHT_SPEED_MAP,
              icon="mdi:speedometer"),
    )


_TILD_AUX_TYPE = _state("u8_w", "aux_type")[::-1]  # written setting: info first

# filt_state bit field, observed on a live Tild VP (kalhimeo/ha-tild-vp);
# bits 2 and 4 are probable.
TILD_FILT_FLAGS = {0: "Marche continue", 1: "Programme en cours",
                   2: "Hors-gel", 3: "Forcée par l'auxiliaire",
                   4: "Contact externe", 5: "Interrupteur du coffret sur OFF"}
# aux_conf bit field (same source).
TILD_AUX_CONF_FLAGS = {0: "Marche continue", 1: "Asservi à la filtration",
                       2: "Force la filtration", 3: "Régulation par le Tild",
                       4: "Condition température mini",
                       5: "Condition consigne redox"}
TILD_FROST_MAP = {255: "Désactivé", 0: "0 °C", 1: "1 °C", 2: "2 °C"}
# filt_state: u8_w in CCEI's templates, u16_w on live boxes.
_FILT_STATE = ("u16_w/filt_state/info", "u8_w/filt_state/info")

TILD_POINTS: tuple[Point, ...] = (
    Point("water_temp", "Température de l'eau", "sensor", "u16_r", "value_temp",
          ("value",), divisor=10, filter_sentinel=True, unit="°C",
          device_class="temperature", state_class="measurement", precision=1),
    # filt_state is the manual forcing command / cause register; the pump
    # actually runs when flow_on = 1 (as shown by CCEI's Jeedom plugin).
    # Falls back to filt_state if the box never publishes flow_on.
    # Bit 0 of filt_state = continuous run, as in the app. Writing 1 / 0 starts
    # or stops it; the weekly programme keeps running on its own.
    Point("filtration", "Marche continue filtration", "switch", "u16_w", "filt_state",
          ("info",), alt_dtypes=("u8_w",), state_paths=_FILT_STATE, bit=0,
          switch_raw=(0, 1), icon="mdi:pump"),
    # Pump running: flow detected, or a cause of run in filt_state (bits 0-4:
    # continuous run, programme, frost, auxiliary, external contact) unless
    # the switch on the box is OFF (bit 5). As in kalhimeo/ha-tild-vp.
    Point("filtration_running", "Filtration en marche", "binary_sensor",
          "u8_r", "flow_on", state_paths=_state("u8_r", "flow_on"),
          on_if_gt=0, on_value=None, or_flags=(_FILT_STATE, 0b011111, 0b100000),
          device_class="running", icon="mdi:pump"),
    # Flow detector of the Tild, as on the Phileo VP / Zelia VP.
    Point("flow_on", "Débit", "binary_sensor", "u8_r", "flow_on",
          state_paths=_state("u8_r", "flow_on"), device_class="moving",
          icon="mdi:waves"),
    Point("filt_state", "Statut filtration", "sensor", "u16_w", "filt_state",
          ("info",), alt_dtypes=("u8_w",), kind="flags",
          value_map=TILD_FILT_FLAGS, zero_label="Arrêt", icon="mdi:pump"),
    # Pool cover contact wired to the Tild (1 = closed), u8_r in CCEI's
    # Jeedom plugin. Stays "unknown" on boxes without a cover contact.
    # Shown as an "opening" sensor (on = open): "Ouverte" / "Fermée".
    Point("cover", "Couverture", "binary_sensor", "u8_r", "couv_on",
          state_paths=_state("u8_r", "couv_on"), on_value=0.0,
          device_class="opening", icon="mdi:pool"),
    # aux_conf is a bit field (see TILD_AUX_CONF_FLAGS). Bit 0 switches
    # between continuous run and the weekly programme; the other bits are kept.
    Point("auxiliary", "Marche continue auxiliaire", "switch", "u16_w",
          "aux_conf", ("info",), bit=0, icon="mdi:power-socket-eu",
          label_paths=_TILD_AUX_TYPE, label_map=TILD_AUX_TYPE_MAP),
    # Options of the auxiliary in the app, one bit of aux_conf each (the
    # other bits are kept). Bits confirmed on a live Tild VP:
    # 0 continuous run, 1 slaved to filtration, 2 forces filtration,
    # 3 regulated by the Tild, 4 minimum temperature, 5 ORP setpoint.
    Point("aux_slaved", "Auxiliaire asservi à la filtration", "switch",
          "u16_w", "aux_conf", ("info",), bit=1, category="config",
          icon="mdi:link-variant"),
    Point("aux_force_filtration", "Forcer la filtration par l'auxiliaire",
          "switch", "u16_w", "aux_conf", ("info",), bit=2, category="config",
          icon="mdi:pump"),
    Point("aux_regulated", "Auxiliaire régulé par le Tild", "switch",
          "u16_w", "aux_conf", ("info",), bit=3, category="config",
          icon="mdi:thermostat-auto", enabled_default=False),
    Point("aux_cond_temp", "Auxiliaire : condition température mini", "switch",
          "u16_w", "aux_conf", ("info",), bit=4, category="config",
          icon="mdi:thermometer-low", enabled_default=False),
    Point("aux_cond_orp", "Auxiliaire : condition consigne redox", "switch",
          "u16_w", "aux_conf", ("info",), bit=5, category="config",
          icon="mdi:flask-outline", enabled_default=False),
    # aux_state = 1: output on (the other codes are reasons for a stop).
    Point("aux_running", "Auxiliaire en marche", "binary_sensor", "u8_r",
          "aux_state", ("value", "info"), device_class="running",
          label_paths=_TILD_AUX_TYPE, label_map=TILD_AUX_TYPE_MAP),
    Point("aux_state", "Statut auxiliaire", "sensor", "u8_r", "aux_state",
          ("value", "info"), kind="enum", value_map=TILD_AUX_STATE_MAP,
          label_paths=_TILD_AUX_TYPE, label_map=TILD_AUX_TYPE_MAP),
    Point("aux_type", "Type d'auxiliaire", "sensor", "u8_w", "aux_type",
          ("info",), kind="enum", value_map={**TILD_AUX_TYPE_MAP, 5: "Auxiliaire"},
          category="diagnostic"),
    Point("aux_conf", "Configuration auxiliaire", "sensor", "u16_w",
          "aux_conf", ("info",), kind="flags", value_map=TILD_AUX_CONF_FLAGS,
          flag_off_labels={0: "Programme"}, category="diagnostic"),
    # Heat pump / heating setpoint (auxiliary of type "Chauffage")
    Point("temp_setpoint", "Consigne de température", "number", "u16_w",
          "consigne_temp", ("consigne", "info"), write_qualifier="consigne",
          divisor=10, filter_sentinel=True, unit="°C", device_class="temperature",
          min_value=10, max_value=40, step=1, category="config",
          icon="mdi:thermometer-water"),
    Point("aux_min_temp", "Température mini de l'auxiliaire", "sensor", "u16_w",
          "aux_min_temp", ("info",), divisor=10, filter_sentinel=True,
          unit="°C", device_class="temperature", category="diagnostic",
          precision=1),
    Point("aux_temp_hyst", "Hystérésis auxiliaire (brut)", "sensor", "u8_w",
          "aux_temp_hyst", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("frost_free", "Protection hors-gel", "select", "u8_w", "frost_free",
          ("info",), value_map=TILD_FROST_MAP, category="config",
          icon="mdi:snowflake-thermometer"),
    # Scale observed on one box only: disabled by default.
    Point("temp_adjust", "Correction de la sonde", "number", "i8_w",
          "temp_adjust", ("info",), divisor=10, unit="°C",
          device_class="temperature", min_value=-3, max_value=3, step=0.5,
          category="config", enabled_default=False),
    # Colours / sequences and the 4 intensity steps are also exposed on the
    # light itself (effects, brightness), as a standard Home Assistant light.
    Point("light", "Éclairage", "light", "u8_w", "light_state", ("info",),
          effect=("u8_w", "light_code", "info"), effect_map=LIGHT_CODE_MAP,
          level=("u8_w", "light_bright", "info"),
          level_map={0: 25, 1: 50, 2: 75, 3: 100},
          cover_lock=_state("u8_r", "couv_on")),
    *_light_settings(),
    # As in the app: with it on, switching the light on also runs the pump.
    Point("filt_light_force", "Forcer la filtration pendant l'éclairage", "switch",
          "u8_w", "filt_light_force", ("info",), category="config",
          icon="mdi:lightbulb-auto"),
    # light_timer = unix end time, used while light_state = 3 (CCEI app).
    Point("light_timer", "Fin de la minuterie d'éclairage", "sensor", "u32_w",
          "light_timer", ("info",), kind="timer_end",
          timer_state=("u8_w", "light_state", "info"), icon="mdi:timer-outline"),
    Point("light_timer_minutes", "Minuterie d'éclairage", "number", "u32_w",
          "light_timer", ("info",), kind="timer_minutes",
          timer_state=("u8_w", "light_state", "info"), unit="min",
          device_class="duration", min_value=0, max_value=1440, step=15,
          icon="mdi:timer-outline", cover_lock=_state("u8_r", "couv_on")),
    # Weekly programmes: decoded here, changed with the set_schedule service
    # (filtration and auxiliary; the lighting frame has another layout).
    Point("filt_sched", "Programme filtration", "sensor", "s128_w",
          "filt_sched", ("info",), kind="schedule", icon="mdi:calendar-clock"),
    Point("aux_sched", "Programme auxiliaire", "sensor", "s44_w", "aux_sched",
          ("info",), kind="schedule", icon="mdi:calendar-clock",
          label_paths=_TILD_AUX_TYPE, label_map=TILD_AUX_TYPE_MAP),
    # Other layout (colour, intensity, start + duration): read-only.
    Point("light_sched", "Programme éclairage", "sensor", "s44_w",
          "light_sched", ("info",), kind="light_schedule",
          icon="mdi:calendar-clock"),
    Point("error", "Registre d'erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_bits", category="diagnostic"),
    # Seen on a live Tild VP (December 2026 capture).
    Point("winter_mode", "Mode hivernage", "switch", "u8_w", "winter_mode",
          ("info",), category="config", icon="mdi:snowflake"),
    # ORP setpoint used by an auxiliary of type "Régulation Orp".
    Point("orp_setpoint", "Consigne redox", "number", "u16_w", "consigne_orp",
          ("consigne", "info"), write_qualifier="consigne",
          filter_sentinel=True, unit="mV", min_value=500, max_value=800,
          step=10, category="config", icon="mdi:target",
          enabled_default=False),
    Point("sunset", "Coucher du soleil", "sensor", "u32_r", "sunset",
          ("info",), kind="timestamp", device_class="timestamp",
          icon="mdi:weather-sunset-down", category="diagnostic"),
    # Raw, read-only: meaning or scale not confirmed.
    Point("temp_accuracy", "Précision température (code)", "sensor", "i8_w",
          "temp_accuracy", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("light_type", "Type d'éclairage (code)", "sensor", "u8_w",
          "light_type", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("light_cut", "Coupure éclairage (brut)", "sensor", "u16_w",
          "light_cut", ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("backwash", "Contre-lavage (code)", "sensor", "u8_w", "backwash",
          ("info",), category="diagnostic", precision=0,
          enabled_default=False),
    Point("filt_serv_inter", "Intervalle d'entretien filtration (brut)",
          "sensor", "u16_w", "filt_serv_inter", ("info",),
          category="diagnostic", precision=0, enabled_default=False),
    _source("source_temp", "Source température"),
    _source("source_orp", "Source redox"),
    _DATE_MES, _HW_VERS, _SERVER_ON, _MODEL_ID, _MQTT_CONNECTED,
    *_common(),
)

OFIX_POINTS: tuple[Point, ...] = (
    Point("ph", "pH", "sensor", "u16_r", "value_ph", ("value",), divisor=100,
          filter_sentinel=True, device_class="ph", state_class="measurement",
          precision=2),
    Point("orp", "Redox (ORP)", "sensor", "u16_r", "value_orp", ("value",),
          filter_sentinel=True, unit="mV", device_class="voltage",
          state_class="measurement", precision=0),
    Point("water_temp", "Température de l'eau", "sensor", "u16_r", "value_temp",
          ("value",), divisor=10, filter_sentinel=True, unit="°C",
          device_class="temperature", state_class="measurement", precision=1),
    Point("flow_on", "Débit", "binary_sensor", "u8_r", "flow_on", ("value",),
          device_class="moving", icon="mdi:waves"),
    *_common(firmware=False),
)

_DOSING_VOLUMES = (
    Point("vol_24h", "Injecté aujourd'hui", "sensor", "u16_r", "vol_24h_inject",
          ("info", "value"), divisor=100, unit="L", device_class="volume",
          state_class="total_increasing", precision=2),
    Point("vol_total", "Injecté total", "sensor", "u16_r", "vol_tot_inject",
          ("info", "value"), divisor=100, unit="L", device_class="volume",
          state_class="total_increasing", precision=2),
)
_TANK_SETTINGS = (
    Point("vol_bac", "Bidon restant", "tank", "u16_w", "vol_bac", ("info",),
          divisor=100, filter_sentinel=True, unit="L", min_value=0,
          max_value=50, step=1, category="config"),
    Point("vol_max_24h", "Dose max par jour", "number", "u16_w", "vol_max_24h",
          ("info",), divisor=100, filter_sentinel=True, unit="L", min_value=0,
          max_value=2, step=0.1, category="config"),
)

DAISYPH_POINTS: tuple[Point, ...] = (
    Point("ph_setpoint", "Consigne pH", "number", "u16_w", "consigne_ph",
          ("info", "consigne"), write_qualifier="consigne", divisor=100,
          filter_sentinel=True, min_value=6.8, max_value=7.6, step=0.1,
          category="config", icon="mdi:target"),
    Point("inject_on", "Pompe doseuse", "binary_sensor", "u8_r", "inject_on",
          ("info", "value"), device_class="running", icon="mdi:pump"),
    Point("mode", "Mode pH (code)", "sensor", "u8_r", "mode_ph", ("info",),
          category="diagnostic"),
    *_DOSING_VOLUMES, *_TANK_SETTINGS, *_common(),
)

DAISYOX_POINTS: tuple[Point, ...] = (
    Point("orp", "Redox (ORP)", "sensor", "u16_r", "value_orp", ("value",),
          filter_sentinel=True, unit="mV", device_class="voltage",
          state_class="measurement", precision=0),
    Point("orp_setpoint", "Consigne redox", "number", "u16_w", "consigne_orp",
          ("info", "consigne"), write_qualifier="consigne",
          filter_sentinel=True, unit="mV", min_value=500, max_value=700,
          step=50, category="config", icon="mdi:target"),
    *_TANK_SETTINGS, *_common(),
)

ANTEAM_POINTS: tuple[Point, ...] = (
    Point("temperature", "Température", "sensor", "u16_r", "value_temp",
          ("value",), kind="auto_temp", filter_sentinel=True, unit="°C",
          device_class="temperature", state_class="measurement", precision=1),
    Point("orp", "Redox (ORP)", "sensor", "u16_r", "value_orp", ("value",),
          filter_sentinel=True, unit="mV", device_class="voltage",
          state_class="measurement", precision=0),
    Point("orp_setpoint", "Consigne redox", "number", "u16_w", "consigne_orp",
          ("info",), filter_sentinel=True, unit="mV", min_value=300,
          max_value=990, step=10, category="config", icon="mdi:target"),
    Point("filt_mode", "Mode filtration", "select", "u8_w", "filt_mode",
          ("info",), value_map=MODE_MAP, icon="mdi:pump"),
    Point("filt_state", "Filtration", "binary_sensor", "u8_r", "filt_state_m",
          state_paths=_state("u8_r", "filt_state_m"), on_if_gt=0,
          on_value=None, device_class="running", icon="mdi:pump"),
    Point("light_mode", "Mode éclairage", "select", "u8_w", "light_mode",
          ("info",), value_map=MODE_MAP, icon="mdi:lightbulb"),
    Point("light_state", "Éclairage", "binary_sensor", "u8_r", "light_state_m",
          state_paths=_state("u8_r", "light_state_m"), on_if_gt=0,
          on_value=None, device_class="light"),
    *_light_settings(),
    Point("aux1_mode", "Mode auxiliaire 1", "select", "u8_w", "aux1_mode",
          ("info",), value_map=MODE_MAP,
          label_paths=_state("u8_w", "aux1_type")[::-1],
          label_map=ANTEAM_AUX1_TYPE_MAP),
    Point("aux1_state", "Auxiliaire 1", "binary_sensor", "u8_r", "aux1_state",
          state_paths=_state("u8_r", "aux1_state"), on_if_gt=0, on_value=None,
          device_class="running",
          label_paths=_state("u8_w", "aux1_type")[::-1],
          label_map=ANTEAM_AUX1_TYPE_MAP),
    Point("aux1_type", "Type d'auxiliaire 1", "sensor", "u8_w", "aux1_type",
          ("info",), kind="enum", value_map={0: "Auxiliaire", **ANTEAM_AUX1_TYPE_MAP},
          category="diagnostic"),
    Point("aux2_mode", "Mode auxiliaire 2", "select", "u8_w", "aux2_mode",
          ("info",), value_map=MODE_MAP),
    Point("aux2_state", "Auxiliaire 2", "binary_sensor", "u8_r", "aux2_state",
          state_paths=_state("u8_r", "aux2_state"), on_if_gt=0, on_value=None,
          device_class="running"),
    *_common(firmware=False),
)

# Names of the Vigipool app (Éco / Normal / Boost / Vitesse automatique).
ANTEAVS_SPEED_MAP = {0: "Arrêt", 1: "Éco", 2: "Normal", 3: "Boost",
                     4: "Vitesse 4", 129: "Éco", 130: "Normal", 131: "Boost",
                     132: "Vitesse 4"}
# Speed command (kalhimeo/ha-tild-vp): bit 7 set = speed forced by the user,
# clear = speed chosen by the Antea VS itself. Writing a plain value hands
# the choice back to the module. For a label shared by several codes, the
# last one listed is the one written: "Automatique" writes 3.
ANTEAVS_SPEED_SELECT_MAP = {0: "Automatique", 1: "Automatique",
                            2: "Automatique", 4: "Automatique",
                            3: "Automatique", 129: "Éco", 130: "Normal",
                            131: "Boost"}

ANTEAVS_POINTS: tuple[Point, ...] = (
    # Speed command. A live Antea VS has no filt_mode (CCEI's template): the
    # pump is driven through filt_speed. The key stays "filt_mode" so the
    # entity created by earlier versions (and found by the card) is kept.
    # The actual running speed stays on the "filt_speed" sensor.
    Point("filt_mode", "Vitesse de la pompe", "select", "u8_w", "filt_speed",
          ("info",), value_map=ANTEAVS_SPEED_SELECT_MAP, icon="mdi:pump"),
    # Bits 0-2 = speed; bit 7 (+128) = speed forced from the app
    # (kalhimeo/ha-tild-vp). Raw value kept in the "code" attribute.
    Point("filt_speed", "Vitesse de filtration", "sensor", "u8_w", "filt_speed",
          ("info",), kind="enum", value_map=ANTEAVS_SPEED_MAP,
          icon="mdi:speedometer"),
    Point("error", "Registre d'erreur", "sensor", "u32_r", "error", ("info",),
          kind="error_bits", category="diagnostic"),
    # kalhimeo/ha-tild-vp: on = write 1 (reported 129), off = write 128
    # (reported 0). Bit 0 carries the state.
    Point("filt_skim", "Mode skimmer", "switch", "u8_w", "filt_skim", ("info",),
          bit=0, switch_raw=(128, 1), icon="mdi:waves-arrow-up"),
    Point("pump_id", "Identifiant pompe", "sensor", "u16_w", "pump_id",
          ("info",), category="diagnostic"),
    Point("pump_conf", "Configuration relais / vitesse", "sensor", "u16_w",
          "pump_conf", ("info",), category="diagnostic"),
    _SERVER_ON, _HW_VERS, _DATE_MES, _MODEL_ID, _MQTT_CONNECTED,
    *_common(),
)

LYNX_POINTS: tuple[Point, ...] = (
    Point("inject_on", "Injection", "binary_sensor", "u8_r", "inject_on",
          ("info", "value"), device_class="running", icon="mdi:pump"),
    *_DOSING_VOLUMES, *_common(),
)

# VigiBrio sequences: frames written to x3_color by CCEI's own templates and
# Jeedom plugin (vigipool_modal_x3_state.php). A fixed colour is "#rrggbb".
VIGIBRIO_SEQUENCES = {
    "Arc-en-ciel": "S#FF000094#FFFF0094#00FF0094#00FFFF94#0000FF94#FF00FF94",
    "Fun": "S#FF000027#FFFF0027#0000FF27#00FF0027#00FFFF27#FF00FF27#FFFFFF27",
    "Océan": "S#0000FF32KFF32#008AFF32KFF32#00D8FF32KFF32#00DCD432KFF32"
             "#18FFFF32KFF32#01579B32KFF32#039BE532KFF32#00FFFF32KFF32",
    "Flamme": "S#FD31034B#FE88174B#FD4E0A2B#FE6B104B#FFDD004B#FE88172D"
              "#FFDD004B#FE88176B",
    "Parade": "S#FFFF00FE#00FF00FE#18FFFFFEKFFFE#FF00FFFE#9C27B0FE#FF0000FE"
              "#FFAB40FEK3CFE",
    "Élégant": "SK8038KBF38KFF38KBF38K4438K0038K4438",
    "Horizon": "S#0000FF7FK897F#04FFFF7F",
    "Psyche": "S#FF005004#00000000#0000FF04#00000000#15EDFF04#00000000"
              "#C000FF04#00000000#FFFF0004#00000000#FF00FF04#00000000",
}

VIGIBRIO_POINTS: tuple[Point, ...] = (
    Point("light", "Projecteur", "light", "u8_w", "x3_state", ("info",),
          brightness=("u8_w", "x3_bright", "info"),
          effect=("s128_w", "x3_color", "info"),
          effect_frames=VIGIBRIO_SEQUENCES, rgb_text=True),
    Point("speed", "Vitesse des effets", "number", "u8_w", "x3_speed",
          ("info",), unit="%", min_value=50, max_value=150, step=50,
          category="config"),
    Point("light_timer", "Minuterie", "number", "u32_w", "light_timer",
          ("info",), unit="min", min_value=0, max_value=1485, step=15,
          icon="mdi:timer-outline"),
    Point("color", "Ambiance", "sensor", "s128_w", "x3_color", ("info",),
          kind="text", icon="mdi:palette",
          text_labels={v: k for k, v in VIGIBRIO_SEQUENCES.items()}),
    *_common(),
)

VIGIWATT_POINTS: tuple[Point, ...] = (
    Point("power", "Puissance", "sensor", "u32_r", "watt_ind", ("value",),
          unit="W", device_class="power", state_class="measurement"),
    Point("current", "Courant", "sensor", "u16_r", "amp", ("value",),
          divisor=10, unit="A", device_class="current",
          state_class="measurement", precision=1),
    Point("voltage", "Tension", "sensor", "u8_r", "volt", ("value",), unit="V",
          device_class="voltage", state_class="measurement"),
    Point("frequency", "Fréquence", "sensor", "u8_r", "freq", ("value",),
          unit="Hz", device_class="frequency", state_class="measurement"),
    Point("power_factor", "Facteur de puissance", "sensor", "u8_r", "pf",
          ("value",), unit="%", device_class="power_factor",
          state_class="measurement"),
    Point("meter_sn", "N° compteur", "sensor", "u32_r", "meter_sn", ("info",),
          kind="text", category="diagnostic"),
    Point("meter_sw", "Firmware compteur", "sensor", "s33_r", "meter_sw",
          ("info",), kind="text", category="diagnostic"),
    *_common(firmware=False),
)

POINTS_BY_TYPE: dict[str, tuple[Point, ...]] = {
    "phileox": PHILEO_POINTS,
    "oxeox": OXEO_POINTS,
    "zelix": ZELIA_POINTS,
    "anteaox": ANTEAOX_POINTS,
    "tild": TILD_POINTS,
    "ziphox": OFIX_POINTS,
    "daisyph": DAISYPH_POINTS,
    "daisyox": DAISYOX_POINTS,
    "anteam": ANTEAM_POINTS,
    "anteavs": ANTEAVS_POINTS,
    "lynx": LYNX_POINTS,
    "x312": VIGIBRIO_POINTS,
    "vigiwatt": VIGIWATT_POINTS,
}

# ---------------------------------------------------------------------------
# Generic catalogue by field name (CCEI capabilities.py, adapted): used for
# modules without a table (e.g. Tildrc). The real dtype/qualifier come from
# the received topic. Read-only; anything else becomes a raw sensor.
# ---------------------------------------------------------------------------
GENERIC_FIELDS: dict[str, Point] = {
    "value_temp": Point("value_temp", "Température", "sensor", "", "value_temp",
                        kind="auto_temp", filter_sentinel=True, unit="°C",
                        device_class="temperature", state_class="measurement",
                        precision=1),
    "value_ph": Point("value_ph", "pH", "sensor", "", "value_ph", divisor=100,
                      filter_sentinel=True, device_class="ph",
                      state_class="measurement", precision=2),
    "value_orp": Point("value_orp", "Redox (ORP)", "sensor", "", "value_orp",
                       filter_sentinel=True, unit="mV", device_class="voltage",
                       state_class="measurement"),
    "consigne_ph": Point("consigne_ph", "Consigne pH", "sensor", "",
                         "consigne_ph", divisor=100, filter_sentinel=True,
                         precision=2),
    "consigne_orp": Point("consigne_orp", "Consigne redox", "sensor", "",
                          "consigne_orp", filter_sentinel=True, unit="mV"),
    "vol_24h_inject": Point("vol_24h_inject", "Injecté aujourd'hui", "sensor",
                            "", "vol_24h_inject", divisor=100, unit="L",
                            device_class="volume", state_class="total_increasing"),
    "vol_tot_inject": Point("vol_tot_inject", "Injecté total", "sensor", "",
                            "vol_tot_inject", divisor=100, unit="L",
                            device_class="volume", state_class="total_increasing"),
    "flow_on": Point("flow_on", "Débit", "binary_sensor", "", "flow_on",
                     device_class="moving"),
    "inject_on": Point("inject_on", "Injection", "binary_sensor", "",
                       "inject_on", device_class="running"),
    "filt_state": Point("filt_state", "Filtration", "binary_sensor", "",
                        "filt_state", device_class="running"),
    "light_state": Point("light_state", "Éclairage", "binary_sensor", "",
                         "light_state", device_class="light"),
    "rssi": Point("rssi", "Signal", "sensor", "", "rssi", unit="dBm",
                  device_class="signal_strength", state_class="measurement",
                  category="diagnostic"),
    "sw_vers": Point("sw_vers", "Firmware", "sensor", "", "sw_vers", kind="version",
                     category="diagnostic"),
    "hw_vers": Point("hw_vers", "Version matérielle", "sensor", "", "hw_vers",
                     kind="text", category="diagnostic"),
    "serial_num": Point("serial_num", "Numéro de série", "sensor", "",
                        "serial_num", kind="text", category="diagnostic"),
    "error": Point("error", "Registre d'erreur", "sensor", "", "error",
                   kind="error_bits", category="diagnostic"),
}


def generic_point(path: str) -> Point | None:
    """Typed read-only point for a received path of an unmapped module."""
    dtype, name, qualifier = path.split("/")
    template = GENERIC_FIELDS.get(name)
    if template is None:
        return None
    return replace(template, dtype=dtype, qualifiers=(qualifier,))


def tank_point(module_type: str) -> Point | None:
    """vol_bac of a dosing module: litres left in the tank, counted down by
    the module itself (platform "tank": no entity of its own, see the
    "Bidon restant" sensor, the "Volume du bidon" number and the button)."""
    for p in POINTS_BY_TYPE.get(module_type, ()):
        if p.platform == "tank":
            return p
    return None


def has_tank(module_type: str) -> bool:
    return tank_point(module_type) is not None


def points_for(module_type: str, platform: str) -> list[Point]:
    """Known points of a module type for one platform."""
    return [p for p in POINTS_BY_TYPE.get(module_type, ()) if p.platform == platform]


def is_known_type(module_type: str) -> bool:
    return module_type in POINTS_BY_TYPE
