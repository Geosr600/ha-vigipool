"""End-to-end tests inside a Home Assistant test instance (no real broker)."""

import time
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vigipool_local.const import DOMAIN

PHILEO = "phileox_A0B765F996AC"
ANTEA = "anteax_112233445566"  # unknown type -> raw sensors
ANTEAOX = "anteaox_8C4B14106B20"
TILDRC = "tildrc_AABBCCDDEEFF"  # no table -> generic catalogue


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


FIXTURE = Path(__file__).parent / "fixtures" / "mqtt_zelix_sample.txt"


async def _setup(hass: HomeAssistant, language: str = "fr", **entry_fields):
    hass.config.language = language  # entity names: French, or English otherwise
    entry = MockConfigEntry(
        domain=DOMAIN, data={"host": "192.0.2.10", "port": 1883}, **entry_fields
    )
    entry.add_to_hass(hass)
    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    hub = entry.runtime_data
    hub._set_connected(True)
    return entry, hub


def _feed(hub, lines):
    for line in lines:
        topic, _, payload = line.partition(" ")
        hub._process(topic, payload)


def _eid(hass, platform, prefix, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{prefix}_{key}")


async def test_phileo_zelia_and_unknown_module(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass)

    _feed(hub, [
        f"{PHILEO}/u16_r/value_ph/value/reported 728",
        f"{PHILEO}/u16_w/consigne_ph/consigne/reported 740",
        f"{PHILEO}/u8_r/inject_on/value/reported 1",
        f"{PHILEO}/u16_r/vol_24h_inject/info/reported 28",
        f"{PHILEO}/u16_w/vol_bac/info/reported 65535",
        f"{PHILEO}/u32_r/error/info/reported 2147483648",
        f"{PHILEO}/i8_r/rssi/info/reported -61",
        f"{ANTEA}/u16_r/something/value/reported 42",
        f"{ANTEA}/s44_r/device_id/info/reported {ANTEA}",
    ])
    _feed(hub, FIXTURE.read_text().splitlines())
    _feed(hub, [  # captured on the live Antea OX
        f"{ANTEAOX}/u16_r/value_orp/value/reported 65534",
        f"{ANTEAOX}/u8_r/flow_on/value/reported 0",
        f"{ANTEAOX}/u8_w/winter_mode/info/reported 0",
        f"{ANTEAOX}/u16_w/orp_calibration_target/info/reported 650",
        f"{ANTEAOX}/i16_w/orp_adjust/info/reported 0",
        f"{ANTEAOX}/u32_w/date_mes_orp/info/reported 0",
        f"{ANTEAOX}/u32_w/date_mes/info/reported 1795868399",
        f"{ANTEAOX}/u32_r/error/info/reported 0",
        f"{ANTEAOX}/i8_r/rssi/info/reported -55",
        f"{ANTEAOX}/u16_r/sw_vers/info/reported 320",
        f"{TILDRC}/u16_r/value_temp/value/reported 285",
        f"{TILDRC}/u8_r/flow_on/value/reported 1",
        f"{TILDRC}/u8_w/mystery/info/reported 7",
    ])
    await hass.async_block_till_done()

    ph = hass.states.get(_eid(hass, "sensor", PHILEO, "ph"))
    assert float(ph.state) == 7.28
    sp = hass.states.get(_eid(hass, "number", PHILEO, "ph_setpoint"))
    assert float(sp.state) == 7.4
    assert hass.states.get(_eid(hass, "binary_sensor", PHILEO, "inject_on")).state == "on"
    assert float(hass.states.get(_eid(hass, "sensor", PHILEO, "vol_24h")).state) == 0.28
    # 65535 = not configured -> unknown, not 655.35 L
    assert hass.states.get(_eid(hass, "number", PHILEO, "vol_bac")).state == "unknown"
    assert hass.states.get(_eid(hass, "binary_sensor", PHILEO, "max_dose_reached")).state == "on"
    err = hass.states.get(_eid(hass, "sensor", PHILEO, "error"))
    assert "E24" in err.state and err.attributes["bits"] == [31]

    # Setpoint change echoed on info/reported wins over the stale snapshot
    _feed(hub, [f"{PHILEO}/u16_w/consigne_ph/info/reported 720"])
    await hass.async_block_till_done()
    assert float(hass.states.get(_eid(hass, "number", PHILEO, "ph_setpoint")).state) == 7.2

    zelia = "zelix_8C4B14821190"
    assert float(hass.states.get(_eid(hass, "sensor", zelia, "water_temp")).state) == 28.5
    assert hass.states.get(_eid(hass, "select", zelia, "mode_ely")).state == "Auto"
    assert hass.states.get(_eid(hass, "sensor", zelia, "prod_state")).state == "Production"
    assert float(hass.states.get(_eid(hass, "sensor", zelia, "current")).state) == 3.2
    assert hass.states.get(_eid(hass, "sensor", zelia, "error")).state == "OK"

    # Water hardness (live capture on a Zelia VP: u8_w/water_hardness/info = 3)
    _feed(hub, [f"{zelia}/u8_w/water_hardness/info/reported 3"])
    await hass.async_block_till_done()
    hardness = _eid(hass, "select", zelia, "water_hardness")
    assert hass.states.get(hardness).state == "Plutôt dure"
    with patch.object(hub, "_client") as client:
        await hass.services.async_call(
            "select", "select_option", {"entity_id": hardness, "option": "Très dure"}, blocking=True
        )
        client.publish.assert_called_with(
            f"{zelia}/u8_w/water_hardness/info/desired", "5", qos=0, retain=False
        )

    # Antea OX table
    assert hass.states.get(_eid(hass, "sensor", ANTEAOX, "orp")).state == "unknown"
    _feed(hub, [f"{ANTEAOX}/u16_r/value_orp/value/reported 702"])
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "sensor", ANTEAOX, "orp")).state == "702"
    assert hass.states.get(_eid(hass, "binary_sensor", ANTEAOX, "flow_on")).state == "off"
    assert hass.states.get(_eid(hass, "switch", ANTEAOX, "winter_mode")).state == "off"
    assert hass.states.get(_eid(hass, "sensor", ANTEAOX, "rssi")).state == "-55"
    assert hass.states.get(_eid(hass, "sensor", ANTEAOX, "probe_date")).state == "unknown"

    # Module without table -> generic catalogue + raw for the rest
    assert float(hass.states.get(_eid(hass, "sensor", TILDRC, "value_temp")).state) == 28.5
    assert hass.states.get(_eid(hass, "binary_sensor", TILDRC, "flow_on")).state == "on"
    assert hass.states.get(_eid(hass, "sensor", TILDRC, "raw_u8_w_mystery_info")).state == "7"

    # Unknown module -> raw sensors
    raw = hass.states.get(_eid(hass, "sensor", ANTEA, "raw_u16_r_something_value"))
    assert raw.state == "42"
    assert hass.states.get(_eid(hass, "sensor", ANTEA, "raw_s44_r_device_id_info")).state == ANTEA

    # Writes go to .../desired with the raw value
    with patch.object(hub, "_client") as client:
        await hass.services.async_call(
            "number", "set_value",
            {"entity_id": _eid(hass, "number", PHILEO, "ph_setpoint"), "value": 7.3},
            blocking=True,
        )
        client.publish.assert_called_with(
            f"{PHILEO}/u16_w/consigne_ph/consigne/desired", "730", qos=0, retain=False
        )
        await hass.services.async_call(
            "select", "select_option",
            {"entity_id": _eid(hass, "select", zelia, "mode_ely"), "option": "Régulé"},
            blocking=True,
        )
        topics = [c.args[:2] for c in client.publish.call_args_list]
        assert (f"{zelia}/u8_w/mode_ely/info/desired", "3") in topics
        assert (f"{zelia}/u8_w/mode_choc/info/desired", "0") in topics
    assert float(hass.states.get(_eid(hass, "number", PHILEO, "ph_setpoint")).state) == 7.3

    # Disconnect beyond grace -> unavailable
    hub._set_connected(False)
    hub._disconnected_at -= 10_000
    hub._async_check_availability()
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "sensor", PHILEO, "ph")).state == "unavailable"

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_extra_points_and_device_versions(hass: HomeAssistant) -> None:
    """Calibration, dates, cloud link and versions seen on the live units."""
    from homeassistant.helpers import device_registry as dr

    entry, hub = await _setup(hass)
    zelia = "zelix_8C4B14821190"
    _feed(hub, [
        f"{PHILEO}/u16_r/value_ph/value/reported 728",
        f"{PHILEO}/u16_w/ph_calibration_target/info/reported 686",
        f"{PHILEO}/i8_w/ph_adjust/info/reported -3",
        f"{PHILEO}/u32_w/date_mes_ph/info/reported 1769063252",
        f"{PHILEO}/u32_w/date_mes/info/reported 1769063252",
        f"{PHILEO}/u8_r/server_on/info/reported 1",
        f"{PHILEO}/u8_r/hw_vers/info/reported 1",
        f"{PHILEO}/u16_r/sw_vers/info/reported 1328",
        f"{ANTEAOX}/u8_w/priority/info/reported 0",
        f"{ANTEAOX}/u8_r/server_on/info/reported 0",
    ])
    _feed(hub, FIXTURE.read_text().splitlines())
    await hass.async_block_till_done()

    reg = er.async_get(hass)
    # Calibration / raw settings exist but are disabled by default
    for platform, prefix, key in (
        ("number", PHILEO, "ph_calibration_target"),
        ("sensor", PHILEO, "ph_adjust"),
        ("sensor", zelia, "cell_type"),
        ("sensor", zelia, "temp_adjust"),
        ("sensor", zelia, "temp_accuracy"),
        ("sensor", zelia, "refresh"),
        ("sensor", zelia, "source_orp"),
        ("sensor", ANTEAOX, "priority"),
    ):
        ent = reg.async_get(_eid(hass, platform, prefix, key))
        assert ent is not None and ent.disabled_by is not None, key

    assert hass.states.get(_eid(hass, "sensor", PHILEO, "probe_date")).state.startswith("2026-01-22")
    assert hass.states.get(
        _eid(hass, "sensor", PHILEO, "commissioning_date")
    ).state.startswith("2026-01-22")
    assert hass.states.get(_eid(hass, "sensor", zelia, "commissioning_date")).state.startswith("2026-04-15")
    assert hass.states.get(_eid(hass, "binary_sensor", PHILEO, "server_on")).state == "on"
    assert hass.states.get(_eid(hass, "binary_sensor", ANTEAOX, "server_on")).state == "off"
    assert hass.states.get(_eid(hass, "sensor", PHILEO, "hw_vers")).state == "1"

    devices = dr.async_get(hass)
    phileo_dev = devices.async_get_device_by_identifier((DOMAIN, PHILEO), entry.entry_id)
    assert phileo_dev.sw_version == "5.30" and phileo_dev.hw_version == "1"
    assert devices.async_get_device_by_identifier((DOMAIN, zelia), entry.entry_id).sw_version == "3.40"

    # A firmware update is mirrored on the existing device
    _feed(hub, [f"{PHILEO}/u16_r/sw_vers/info/reported 1330"])
    await hass.async_block_till_done()
    assert devices.async_get_device_by_identifier((DOMAIN, PHILEO), entry.entry_id).sw_version == "5.32"

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow_manual(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "manual"}
    )
    assert result["step_id"] == "manual"

    with patch("custom_components.vigipool_local.config_flow.discover_modules", side_effect=OSError):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.10", "port": 1883}
        )
    assert result["errors"] == {"base": "cannot_connect"}

    with patch("custom_components.vigipool_local.config_flow.discover_modules",
               return_value=[PHILEO, ANTEA]):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"host": "192.0.2.10", "port": 1883}
        )
    assert result["step_id"] == "confirm"
    assert "Phileo VP" in result["description_placeholders"]["modules"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "entities"
    field = next(str(k) for k in result["data_schema"].schema)
    assert field.startswith("Phileo VP")

    with patch("custom_components.vigipool_local.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {field: ["ph", "ph_setpoint"]}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": "192.0.2.10", "port": 1883}
    excluded = result["result"].options["excluded"]
    assert f"{PHILEO}_ph" not in excluded and f"{PHILEO}_vol_24h" in excluded


async def test_config_flow_scan(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    with patch("custom_components.vigipool_local.discovery.network.async_get_adapters",
               return_value=[{"enabled": True, "ipv4": [
                   {"address": "192.168.1.50", "network_prefix": 24}]}]):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"next_step_id": "scan"}
        )
    assert result["step_id"] == "scan"

    # Invalid / too large network
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"networks": "10.0.0.0/16", "port": 1883}
    )
    assert result["errors"] == {"networks": "network_too_large"}

    async def fake_scan(nets, port, probe):
        assert [str(n) for n in nets] == ["192.168.1.0/24", "192.168.20.0/24"]
        return {"192.168.20.98": [ANTEAOX, PHILEO, "zelix_90380CFB6EE4"]}

    with patch("custom_components.vigipool_local.config_flow.scan", side_effect=fake_scan):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": "192.168.1.0/24, 192.168.20.0/24", "port": 1883}
        )
    assert result["step_id"] == "pick"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"centrale": "192.168.20.98"}
    )
    assert result["step_id"] == "entities"
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    with patch("custom_components.vigipool_local.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], defaults)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].options["excluded"] == []
    assert result["data"] == {"host": "192.168.20.98", "port": 1883}
    assert "Zelia VP" in result["title"]

    # Nothing found
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "scan"}
    )
    with patch("custom_components.vigipool_local.config_flow.scan", return_value={}):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": "192.168.30.0/24", "port": 1883}
        )
    assert result["errors"] == {"base": "no_centrale"}


async def test_vigibrio_light_and_integers(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass)
    brio = "x312_0011223344AA"
    _feed(hub, [
        f"{brio}/u8_w/x3_state/info/reported 0",
        f"{brio}/u8_w/x3_bright/info/reported 50",
        f"{PHILEO}/u8_r/mode_ph/info/reported 0",
    ])
    await hass.async_block_till_done()
    light = _eid(hass, "light", brio, "light")
    assert hass.states.get(light).state == "off"
    assert hass.states.get(_eid(hass, "sensor", PHILEO, "mode")).state == "pH-"

    with patch.object(hub, "_client") as client:
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light, "brightness": 255}, blocking=True
        )
        topics = [c.args[:2] for c in client.publish.call_args_list]
    assert (f"{brio}/u8_w/x3_bright/info/desired", "100") in topics
    assert (f"{brio}/u8_w/x3_state/info/desired", "1") in topics
    state = hass.states.get(light)
    assert state.state == "on" and state.attributes["brightness"] == 255

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_tank_tracking_and_translation_keys(hass: HomeAssistant) -> None:
    """vol_bac = litres left, counted down by the module; the size is kept in HA."""
    entry, hub = await _setup(hass)
    _feed(hub, [f"{PHILEO}/u16_w/vol_bac/info/reported 2000"])  # 20 L left
    await hass.async_block_till_done()
    tank = _eid(hass, "sensor", PHILEO, "tank_remaining")
    button = _eid(hass, "button", PHILEO, "tank_refilled")
    size = _eid(hass, "number", PHILEO, "vol_bac")
    assert float(hass.states.get(tank).state) == 20.0
    # Never set: the size starts from what is left
    assert float(hass.states.get(size).state) == 20.0

    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        # The size is not sent to the module
        await hass.services.async_call(
            "number", "set_value", {"entity_id": size, "value": 25}, blocking=True
        )
        assert sent == []
        _feed(hub, [f"{PHILEO}/u16_w/vol_bac/info/reported 1600"])  # module counted 4 L
        await hass.async_block_till_done()
        state = hass.states.get(tank)
        assert float(state.state) == 16.0
        assert state.attributes["capacity"] == 25 and state.attributes["percent"] == 64
        assert state.attributes["used_since_refill"] == 9.0
        # New tank: the size is written back into vol_bac
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        await hass.async_block_till_done()
    assert sent == [("u16_w", "vol_bac", "info", 2500)]
    assert hass.states.get(tank).attributes["refilled_at"] is not None

    # Partly used tank: the litres left are written straight into vol_bac
    left = _eid(hass, "number", PHILEO, "tank_remaining_set")
    assert float(hass.states.get(left).state) == float(hass.states.get(tank).state)
    sent.clear()
    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": left, "value": 12.5}, blocking=True
        )
    assert sent == [("u16_w", "vol_bac", "info", 1250)]

    # The card finds entities by translation_key
    reg = er.async_get(hass)
    assert reg.async_get(_eid(hass, "sensor", PHILEO, "ph")).translation_key == "ph"
    assert reg.async_get(tank).translation_key == "tank_remaining"

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_unload(entry.entry_id)


TILD = "tild_B8D61A440B70"
ANTEAM = "anteam_90380CABBD94"


async def test_tild_filtration_aux_and_light(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{TILD}/u16_r/value_temp/value/reported 112",
        f"{TILD}/u8_w/filt_state/info/reported 0",
        f"{TILD}/u16_w/aux_conf/info/reported 6",  # slaved + forces filtration, programme
        f"{TILD}/u8_w/aux_type/info/reported 3",
        f"{TILD}/u8_w/light_state/info/reported 0",
        f"{TILD}/u8_w/light_code/info/reported 17",
    ])
    await hass.async_block_till_done()

    filt = _eid(hass, "switch", TILD, "filtration")
    running = _eid(hass, "binary_sensor", TILD, "filtration_running")
    assert hass.states.get(filt).attributes["friendly_name"].endswith("Marche continue filtration")
    # No flow_on yet: falls back to filt_state
    assert hass.states.get(filt).state == "off"
    assert hass.states.get(running).state == "off"
    # Programmed winter circulation: pump runs, no continuous run
    _feed(hub, [f"{TILD}/u8_r/flow_on/value/reported 1"])
    await hass.async_block_till_done()
    assert hass.states.get(filt).state == "off"
    assert hass.states.get(running).state == "on"
    assert hass.states.get(_eid(hass, "binary_sensor", TILD, "flow_on")).state == "on"
    # Switch of the box on OFF during a programme, no flow: not running
    _feed(hub, [f"{TILD}/u8_r/flow_on/value/reported 0",
                f"{TILD}/u8_w/filt_state/info/reported 34"])
    await hass.async_block_till_done()
    assert hass.states.get(running).state == "off"
    _feed(hub, [f"{TILD}/u8_w/filt_state/info/reported 2"])
    await hass.async_block_till_done()
    assert hass.states.get(running).state == "on"
    _feed(hub, [f"{TILD}/u8_w/filt_state/info/reported 0",
                f"{TILD}/u8_r/aux_state/info/reported 1"])
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "binary_sensor", TILD, "aux_running")).state == "on"
    assert hass.states.get(_eid(hass, "switch", TILD, "aux_force_filtration")).state == "on"

    cover = _eid(hass, "binary_sensor", TILD, "cover")
    assert hass.states.get(cover).state == "unknown"  # no cover contact yet
    assert hass.states.get(cover).attributes["device_class"] == "opening"
    _feed(hub, [f"{TILD}/u8_r/couv_on/value/reported 1"])  # closed
    await hass.async_block_till_done()
    assert hass.states.get(cover).state == "off"
    _feed(hub, [f"{TILD}/u8_r/couv_on/value/reported 0"])  # open
    await hass.async_block_till_done()
    assert hass.states.get(cover).state == "on"

    aux = _eid(hass, "switch", TILD, "auxiliary")
    state = hass.states.get(aux)
    assert state.state == "off"  # bit 0 clear even though aux_conf = 6
    assert state.attributes["friendly_name"].endswith("Marche continue auxiliaire (Traitement)")

    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call("switch", "turn_on", {"entity_id": aux}, blocking=True)
        await hass.services.async_call("switch", "turn_on", {"entity_id": filt}, blocking=True)
        sel = _eid(hass, "select", TILD, "light_code")
        assert hass.states.get(sel).state == "Séquence Arc-en-ciel"
        await hass.services.async_call(
            "select", "select_option", {"entity_id": sel, "option": "Lagon"}, blocking=True
        )
    # Other configuration bits preserved
    assert ("u16_w", "aux_conf", "info", 7) in sent
    # App options of the auxiliary: one bit each, the others kept (6 -> 4)
    assert hass.states.get(_eid(hass, "switch", TILD, "aux_slaved")).state == "on"
    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call(
            "switch", "turn_off",
            {"entity_id": _eid(hass, "switch", TILD, "aux_slaved")}, blocking=True,
        )
    assert sent[-1] == ("u16_w", "aux_conf", "info", 4)
    for key in ("aux_regulated", "aux_cond_temp", "aux_cond_orp"):
        ent = er.async_get(hass).async_get(_eid(hass, "switch", TILD, key))
        assert ent is not None and ent.disabled_by is not None, key
    assert ("u8_w", "filt_state", "info", 1) in sent
    assert ("u8_w", "light_code", "info", 3) in sent


async def test_tild_light_effects_and_intensity(hass: HomeAssistant) -> None:
    """Colours / sequences and the 4 intensity steps on the light itself."""
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{TILD}/u8_w/light_state/info/reported 1",
        f"{TILD}/u8_w/light_code/info/reported 17",
        f"{TILD}/u8_w/light_bright/info/reported 1",
    ])
    await hass.async_block_till_done()
    light = _eid(hass, "light", TILD, "light")
    state = hass.states.get(light)
    assert state.state == "on"
    assert state.attributes["effect"] == "Séquence Arc-en-ciel"
    assert "Lagon" in state.attributes["effect_list"]
    assert state.attributes["brightness"] == 128  # 50 %

    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call(
            "light", "turn_on",
            {"entity_id": light, "effect": "Lagon", "brightness_pct": 80}, blocking=True,
        )
    # Nearest step (75 %), no second "on" for a light already on
    assert sent == [("u8_w", "light_code", "info", 3), ("u8_w", "light_bright", "info", 2)]

    sent.clear()
    _feed(hub, [f"{TILD}/u8_w/light_state/info/reported 0"])
    await hass.async_block_till_done()
    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light, "effect": "Rouge"}, blocking=True,
        )
    assert sent == [("u8_w", "light_code", "info", 8), ("u8_w", "light_state", "info", 1)]


async def test_tild_light_timer(hass: HomeAssistant) -> None:
    """light_timer = unix end time, active while light_state = 3."""
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{TILD}/u8_w/light_state/info/reported 1",
        f"{TILD}/u32_w/light_timer/info/reported 0",
    ])
    await hass.async_block_till_done()
    end_eid = _eid(hass, "sensor", TILD, "light_timer")
    minutes = _eid(hass, "number", TILD, "light_timer_minutes")
    assert hass.states.get(end_eid).state == "Aucune"
    assert hass.states.get(minutes).state == "0"

    end = int(time.time()) + 90 * 60 - 5
    _feed(hub, [
        f"{TILD}/u8_w/light_state/info/reported 3",
        f"{TILD}/u32_w/light_timer/info/reported {end}",
    ])
    await hass.async_block_till_done()
    assert hass.states.get(minutes).state == "90"
    assert hass.states.get(end_eid).state not in ("Aucune", "unknown")
    assert hass.states.get(_eid(hass, "light", TILD, "light")).state == "on"

    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": minutes, "value": 0}, blocking=True
        )
        assert sent == [("u8_w", "light_state", "info", 1)]
        sent.clear()
        await hass.services.async_call(
            "number", "set_value", {"entity_id": minutes, "value": 120}, blocking=True
        )
    (_, name, _, raw), state = sent
    assert name == "light_timer" and abs(raw - (time.time() + 7200)) < 5
    assert state == ("u8_w", "light_state", "info", 3)


async def test_tild_live_box_u16_filt_state_and_new_points(hass: HomeAssistant) -> None:
    """Topics as published by a live Tild VP (kalhimeo/ha-tild-vp)."""
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{TILD}/u16_w/filt_state/info/reported 10",  # programme + forced by aux
        f"{TILD}/u16_w/aux_conf/info/reported 10",
        f"{TILD}/u16_w/consigne_temp/consigne/reported 280",
        f"{TILD}/u8_w/frost_free/info/reported 255",
        f"{TILD}/i8_w/temp_adjust/info/reported 251",  # -5 sent unsigned
        f"{TILD}/u16_w/aux_min_temp/info/reported 150",
        f"{TILD}/u16_r/sw_vers/info/reported 258",
        f"{TILD}/u8_w/filt_light_force/info/reported 1",
        f"{TILD}/s128_w/filt_sched/info/reported 02830103022030304800010000",
        f"{TILD}/s44_w/aux_sched/info/reported 02",
        f"{TILD}/s44_w/light_sched/info/reported zz",
    ])
    await hass.async_block_till_done()

    filt = _eid(hass, "switch", TILD, "filtration")
    # Programme + forced by the auxiliary: running, but no continuous run
    assert hass.states.get(filt).state == "off"
    assert hass.states.get(_eid(hass, "binary_sensor", TILD, "filtration_running")).state == "on"
    status = hass.states.get(_eid(hass, "sensor", TILD, "filt_state"))
    assert status.state == "Programme en cours, Forcée par l'auxiliaire"
    assert status.attributes["bits"] == [1, 3]
    conf = hass.states.get(_eid(hass, "sensor", TILD, "aux_conf"))
    assert conf.state == "Programme, Asservi à la filtration, Régulation par le Tild"
    assert hass.states.get(_eid(hass, "number", TILD, "temp_setpoint")).state == "28.0"
    assert hass.states.get(_eid(hass, "select", TILD, "frost_free")).state == "Désactivé"
    assert hass.states.get(_eid(hass, "sensor", TILD, "aux_min_temp")).state == "15.0"
    assert hass.states.get(_eid(hass, "sensor", TILD, "sw_vers")).state == "1.02"
    assert hass.states.get(_eid(hass, "switch", TILD, "filt_light_force")).state == "on"

    sched = hass.states.get(_eid(hass, "sensor", TILD, "filt_sched"))
    assert sched.state == "P1 08:00-12:00, 12:00-18:00 · P2 inactif"
    p1, p2 = sched.attributes["programmes"]
    assert p1["jours"] == ["lundi", "dimanche"] and p1["vitesse"] == "Turbo"
    assert p1["thermoregule"] is True and p2["actif"] is False
    assert hass.states.get(_eid(hass, "sensor", TILD, "aux_sched")).state == "Format inconnu"
    assert hass.states.get(_eid(hass, "sensor", TILD, "light_sched")).state == "Format inconnu"

    # Disabled by default (scale seen on one box only)
    adj = er.async_get(hass).async_get(_eid(hass, "number", TILD, "temp_adjust"))
    assert adj.disabled_by is not None

    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        await hass.services.async_call("switch", "turn_on", {"entity_id": filt}, blocking=True)
        await hass.services.async_call(
            "switch", "turn_on", {"entity_id": _eid(hass, "switch", TILD, "auxiliary")},
            blocking=True,
        )
        await hass.services.async_call(
            "number", "set_value",
            {"entity_id": _eid(hass, "number", TILD, "temp_setpoint"), "value": 27},
            blocking=True,
        )
        await hass.services.async_call(
            "select", "select_option",
            {"entity_id": _eid(hass, "select", TILD, "frost_free"), "option": "1 °C"},
            blocking=True,
        )
    assert ("u16_w", "filt_state", "info", 1) in sent  # dtype seen on the box
    assert ("u16_w", "aux_conf", "info", 11) in sent
    assert ("u16_w", "consigne_temp", "consigne", 270) in sent
    assert ("u8_w", "frost_free", "info", 1) in sent


async def test_tild_aux_unknown_value_is_not_written(hass: HomeAssistant) -> None:
    from homeassistant.exceptions import HomeAssistantError

    entry, hub = await _setup(hass)
    _feed(hub, [f"{TILD}/u16_r/value_temp/value/reported 112"])
    await hass.async_block_till_done()
    aux = _eid(hass, "switch", TILD, "auxiliary")
    with patch.object(hub, "async_publish", AsyncMock()) as pub, pytest.raises(HomeAssistantError):
        await hass.services.async_call("switch", "turn_on", {"entity_id": aux}, blocking=True)
    pub.assert_not_called()


async def test_anteam_states_and_aux_label(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{ANTEAM}/u8_w/aux1_type/info/reported 1",
        f"{ANTEAM}/u8_w/aux1_mode/info/reported 2",
        f"{ANTEAM}/u8_r/aux1_state/info/reported 1",
        f"{ANTEAM}/u8_r/filt_state_m/info/reported 1",
        f"{ANTEAM}/u8_r/light_state_m/info/reported 0",
        f"{ANTEAM}/u8_w/light_code/info/reported 2",
    ])
    await hass.async_block_till_done()
    mode = hass.states.get(_eid(hass, "select", ANTEAM, "aux1_mode"))
    assert mode.state == "PROG"
    assert mode.attributes["friendly_name"].endswith("Mode auxiliaire 1 (Traitement)")
    assert hass.states.get(_eid(hass, "binary_sensor", ANTEAM, "aux1_state")).state == "on"
    assert hass.states.get(_eid(hass, "binary_sensor", ANTEAM, "filt_state")).state == "on"
    assert hass.states.get(_eid(hass, "binary_sensor", ANTEAM, "light_state")).state == "off"
    assert hass.states.get(_eid(hass, "select", ANTEAM, "light_code")).state == "Bleu"


async def test_options_flow_excludes_entities(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass)
    _feed(hub, [f"{TILD}/u16_r/value_temp/value/reported 112"])
    await hass.async_block_till_done()
    assert _eid(hass, "select", TILD, "light_speed") is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    field = next(str(k) for k in result["data_schema"].schema)
    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {field: ["water_temp", "filtration", "light"]}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert f"{TILD}_light_speed" in entry.options["excluded"]
    assert _eid(hass, "select", TILD, "light_speed") is None
    assert _eid(hass, "sensor", TILD, "water_temp") is not None


async def test_oxeo_anteavs_phileo_0_7_1(hass: HomeAssistant) -> None:
    oxeo, vs = "oxeox_112233445566", "anteavs_AABBCCDDEE01"
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{PHILEO}/u8_r/mode_ph/info/reported 0",
        f"{oxeo}/u8_w/priority/info/reported 1",
        f"{oxeo}/u32_w/date_mes_orp/info/reported 1769040000",
        f"{vs}/u8_w/filt_speed/info/reported 130",
        f"{vs}/u32_r/error/info/reported 0",
    ])
    await hass.async_block_till_done()
    assert hass.states.get(_eid(hass, "sensor", PHILEO, "mode")).state == "pH-"
    reg = er.async_get(hass)
    for platform, key in (("sensor", "probe_date"), ("sensor", "hw_vers"),
                          ("sensor", "serial_num")):
        ent = reg.async_get(_eid(hass, platform, oxeo, key))
        assert ent is not None and ent.disabled_by is not None, key
    # Each module has its own switch: enabled by default since 0.11.0
    assert hass.states.get(_eid(hass, "switch", oxeo, "priority")).state == "on"
    invalid = _eid(hass, "binary_sensor", oxeo, "orp_invalid")
    for raw, expected in (("650", "off"), ("950", "on"), ("65535", "on"), ("80", "on"), ("700", "off")):
        _feed(hub, [f"{oxeo}/u16_r/value_orp/value/reported {raw}"])
        await hass.async_block_till_done()
        assert hass.states.get(invalid).state == expected, raw
    speed = hass.states.get(_eid(hass, "sensor", vs, "filt_speed"))
    assert speed.state == "Normal"
    assert speed.attributes["code"] == 130 and speed.attributes["forcee"] is True
    assert speed.attributes["options"] == ["Arrêt", "Éco", "Normal", "Boost", "Vitesse 4"]
    assert hass.states.get(_eid(hass, "sensor", vs, "error")).state == "OK"
    _feed(hub, [f"{vs}/u8_w/filt_speed/info/reported 1"])
    await hass.async_block_till_done()
    speed = hass.states.get(_eid(hass, "sensor", vs, "filt_speed"))
    assert speed.state == "Éco" and speed.attributes["forcee"] is False


async def test_anteavs_speed_select_and_skimmer_switch(hass: HomeAssistant) -> None:
    vs = "anteavs_AABBCCDDEE01"
    # Entity left by 0.7.2, when "Mode skimmer" was a sensor.
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10", "port": 1883})
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    reg.async_get_or_create("sensor", DOMAIN, f"{vs}_filt_skim", config_entry=entry)
    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    hub = entry.runtime_data
    hub._set_connected(True)
    assert _eid(hass, "sensor", vs, "filt_skim") is None

    _feed(hub, [
        f"{vs}/u8_w/filt_speed/info/reported 130",
        f"{vs}/u8_w/filt_skim/info/reported 0",
    ])
    await hass.async_block_till_done()

    # Speed select: forced speeds by name, anything else is "Automatique"
    speed = _eid(hass, "select", vs, "filt_mode")
    state = hass.states.get(speed)
    assert state.state == "Normal"
    assert state.attributes["options"] == ["Automatique", "Éco", "Normal", "Boost"]
    _feed(hub, [f"{vs}/u8_w/filt_speed/info/reported 2"])
    await hass.async_block_till_done()
    assert hass.states.get(speed).state == "Automatique"
    assert hass.states.get(_eid(hass, "sensor", vs, "filt_speed")).state == "Normal"
    with patch.object(hub, "_client") as client:
        for option, raw in (("Éco", "129"), ("Normal", "130"), ("Boost", "131"),
                            ("Automatique", "3")):
            await hass.services.async_call(
                "select", "select_option", {"entity_id": speed, "option": option},
                blocking=True,
            )
            client.publish.assert_called_with(
                f"{vs}/u8_w/filt_speed/info/desired", raw, qos=0, retain=False
            )

    # Skimmer: on = 1 (reported 129), off = 128 (reported 0)
    skim = _eid(hass, "switch", vs, "filt_skim")
    assert hass.states.get(skim).state == "off"
    with patch.object(hub, "_client") as client:
        await hass.services.async_call("switch", "turn_on", {"entity_id": skim}, blocking=True)
        client.publish.assert_called_with(
            f"{vs}/u8_w/filt_skim/info/desired", "1", qos=0, retain=False
        )
    _feed(hub, [f"{vs}/u8_w/filt_skim/info/reported 129"])
    await hass.async_block_till_done()
    assert hass.states.get(skim).state == "on"
    with patch.object(hub, "_client") as client:
        await hass.services.async_call("switch", "turn_off", {"entity_id": skim}, blocking=True)
        client.publish.assert_called_with(
            f"{vs}/u8_w/filt_skim/info/desired", "128", qos=0, retain=False
        )
    _feed(hub, [f"{vs}/u8_w/filt_skim/info/reported 0"])
    await hass.async_block_till_done()
    assert hass.states.get(skim).state == "off"
    # The speed sensor is kept (attribute "forcee")
    assert _eid(hass, "sensor", vs, "filt_speed") is not None


async def test_tank_size_is_restored(hass: HomeAssistant) -> None:
    """The size lives in Home Assistant: restored, with the refill date."""
    from homeassistant.core import State
    from pytest_homeassistant_custom_component.common import mock_restore_cache

    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10", "port": 1883})
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    old = reg.async_get_or_create(
        "sensor", DOMAIN, f"{PHILEO}_tank_remaining", config_entry=entry
    )
    size = reg.async_get_or_create(
        "number", DOMAIN, f"{PHILEO}_vol_bac", config_entry=entry
    )
    mock_restore_cache(hass, [
        State(old.entity_id, "12.93", {"baseline_total": 0.6,
                                       "refilled_at": "2026-11-01T10:00:00+00:00"}),
        State(size.entity_id, "20.0"),
    ])
    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    hub = entry.runtime_data
    hub._set_connected(True)
    _feed(hub, [f"{PHILEO}/u16_w/vol_bac/info/reported 1300"])  # 13 L left
    await hass.async_block_till_done()
    state = hass.states.get(old.entity_id)
    assert float(state.state) == 13.0
    assert state.attributes["capacity"] == 20 and state.attributes["percent"] == 65
    assert state.attributes["refilled_at"].startswith("2026-11-01")
    assert state.attributes["days_left"] is not None
    assert float(hass.states.get(size.entity_id).state) == 20.0
    # Tracking off on the module: unknown, not 655 L
    _feed(hub, [f"{PHILEO}/u16_w/vol_bac/info/reported 65535"])
    await hass.async_block_till_done()
    assert hass.states.get(old.entity_id).state == "unknown"

async def test_tild_set_schedule_service(hass: HomeAssistant) -> None:
    from homeassistant.exceptions import ServiceValidationError

    tild = "tild_8C4B1481C28C"
    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{tild}/s128_w/filt_sched/info/reported 027F0100021C3C3C58FF010103101830385058",
        f"{tild}/s44_w/aux_sched/info/reported 027F000001304C7F0000013C50",
        f"{tild}/s44_w/light_sched/info/reported 023E020A014C8841020A014C88",
        f"{tild}/u16_r/value_temp/value/reported 65",
    ])
    await hass.async_block_till_done()
    filt = _eid(hass, "sensor", tild, "filt_sched")
    aux = _eid(hass, "sensor", tild, "aux_sched")
    light = _eid(hass, "sensor", tild, "light_sched")
    # Lighting programme (CCEI layout): week / week-end, 19:00 for 2 h, blue
    lst = hass.states.get(light)
    assert lst.state == "P1 inactif · P2 inactif"
    lp1, lp2 = lst.attributes["programmes"]
    assert lp1["jours"] == ["lundi", "mardi", "mercredi", "jeudi", "vendredi"]
    assert lp2["jours"] == ["samedi", "dimanche"]
    assert lp1["couleur"] == "Bleu" and lp1["intensite"] == "75 %" and lp1["vitesse"] is None
    assert lp1["creneaux"] == [{"debut": "19:00", "fin": "21:00", "duree": "02:00"}]
    _feed(hub, [f"{tild}/s44_w/light_sched/info/reported 01FF11090250881084"])
    await hass.async_block_till_done()
    lst = hass.states.get(light)
    assert lst.state == "P1 20:00-22:00, 04:00-05:00 Séquence Arc-en-ciel"
    assert lst.attributes["programmes"][0]["vitesse"] == "Normale"
    assert hass.states.get(filt).state == "P1 inactif · P2 04:00-06:00, 12:00-14:00, 20:00-22:00"

    async def call(entity_id, **data):
        await hass.services.async_call(
            DOMAIN, "set_schedule", {"entity_id": entity_id, **data}, blocking=True
        )

    with patch.object(hub, "_client") as client:
        await call(filt, program=1, enabled=True, speed="boost",
                   slots=[{"start": "08:00", "end": "12:00"}])
        client.publish.assert_called_once_with(
            f"{tild}/s128_w/filt_sched/info/desired",
            "02FF010301" "2030" "FF010103101830385058", qos=0, retain=False,
        )
        await hass.async_block_till_done()
        state = hass.states.get(filt)
        assert state.state.startswith("P1 08:00-12:00 · P2 04:00-06:00")
        assert state.attributes["programmes"][0]["vitesse"] == "Turbo"

        client.publish.reset_mock()
        await call(aux, program=2, days=["sat", "sun"], enabled=True)
        client.publish.assert_called_once_with(
            f"{tild}/s44_w/aux_sched/info/desired",
            "027F000001304CC10000013C50", qos=0, retain=False,
        )

        # No change: nothing is sent
        client.publish.reset_mock()
        await call(aux, program=2, enabled=True)
        client.publish.assert_not_called()

        # Refused: unknown layout, filtration-only field, bad slot, other entity
        for entity_id, data in (
            (light, {"program": 1, "enabled": False}),
            (aux, {"program": 1, "speed": "eco"}),
            (filt, {"program": 2, "slots": [{"start": "08:05", "end": "09:00"}]}),
            (filt, {"program": 5, "enabled": True}),
            (_eid(hass, "sensor", tild, "water_temp"), {"program": 1, "enabled": True}),
        ):
            with pytest.raises(ServiceValidationError):
                await call(entity_id, **data)
        client.publish.assert_not_called()


async def test_timer_refresh_runs_in_event_loop(hass: HomeAssistant) -> None:
    """The 30 s timer refresh must be a callback (a lambda runs in a thread and
    HA then refuses async_write_ha_state)."""
    from homeassistant.core import HassJobType, get_hassjob_callable_job_type

    from custom_components.vigipool_local.entity import VigipoolPointEntity

    assert (
        get_hassjob_callable_job_type(VigipoolPointEntity._handle_tick)
        is HassJobType.Callback
    )


async def test_fault_entities_are_diagnostic(hass: HomeAssistant) -> None:
    from custom_components.vigipool_local.points import POINTS_BY_TYPE

    for points in POINTS_BY_TYPE.values():
        for p in points:
            if p.key in ("fault", "max_dose_reached", "orp_invalid"):
                assert p.category == "diagnostic", p.key


async def test_tild_light_refused_while_cover_closed(hass: HomeAssistant) -> None:
    """The Tild VP switches its lighting off at once while the cover is closed:
    the command is refused with a clear message instead of being sent."""
    from homeassistant.exceptions import ServiceValidationError

    entry, hub = await _setup(hass)
    _feed(hub, [
        f"{TILD}/u8_w/light_state/info/reported 0",
        f"{TILD}/u32_w/light_timer/info/reported 0",
        f"{TILD}/u8_r/couv_on/value/reported 1",
    ])
    await hass.async_block_till_done()
    light = _eid(hass, "light", TILD, "light")
    minutes = _eid(hass, "number", TILD, "light_timer_minutes")
    sent = []

    async def fake_publish(prefix, dtype, name, qualifier, raw, optimistic_paths=()):
        sent.append((dtype, name, qualifier, raw))

    with patch.object(hub, "async_publish", side_effect=fake_publish):
        with pytest.raises(ServiceValidationError, match="couverture"):
            await hass.services.async_call(
                "light", "turn_on", {"entity_id": light}, blocking=True
            )
        with pytest.raises(ServiceValidationError, match="couverture"):
            await hass.services.async_call(
                "number", "set_value", {"entity_id": minutes, "value": 30}, blocking=True
            )
        assert sent == []
        assert hass.states.get(light).state == "off"
        # Switching off and cancelling the timer stay possible
        await hass.services.async_call(
            "light", "turn_off", {"entity_id": light}, blocking=True
        )
        assert sent == [("u8_w", "light_state", "info", 0)]
        sent.clear()
        # Cover open again: the light switches on
        _feed(hub, [f"{TILD}/u8_r/couv_on/value/reported 0"])
        await hass.async_block_till_done()
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light}, blocking=True
        )
    assert sent == [("u8_w", "light_state", "info", 1)]

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_vigibrio_colour_and_sequences(hass: HomeAssistant) -> None:
    """x3_color holds a fixed colour ("#rrggbb") or a sequence frame, as in
    CCEI's templates and Jeedom plugin."""
    from custom_components.vigipool_local.points import VIGIBRIO_SEQUENCES

    entry, hub = await _setup(hass)
    brio = "x312_0011223344AA"
    _feed(hub, [
        f"{brio}/u8_w/x3_state/info/reported 1",
        f"{brio}/u8_w/x3_bright/info/reported 100",
        f"{brio}/s128_w/x3_color/info/reported #2f5ff7",
    ])
    await hass.async_block_till_done()
    light = _eid(hass, "light", brio, "light")
    ambience = _eid(hass, "sensor", brio, "color")
    state = hass.states.get(light)
    assert state.attributes["rgb_color"] == (0x2F, 0x5F, 0xF7)
    assert state.attributes["effect"] is None
    assert state.attributes["effect_list"][0] == "Arc-en-ciel"
    assert len(state.attributes["effect_list"]) == 8
    assert hass.states.get(ambience).state == "#2f5ff7"

    with patch.object(hub, "_client") as client:
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light, "effect": "Horizon"}, blocking=True
        )
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light, "rgb_color": [255, 0, 16]}, blocking=True
        )
        sent = [c.args[:2] for c in client.publish.call_args_list]
    topic = f"{brio}/s128_w/x3_color/info/desired"
    assert sent == [(topic, VIGIBRIO_SEQUENCES["Horizon"]), (topic, "#ff0010")]
    assert hass.states.get(light).attributes["rgb_color"] == (255, 0, 16)

    # A running sequence is shown by name, on the light and on the sensor
    _feed(hub, [f"{brio}/s128_w/x3_color/info/reported {VIGIBRIO_SEQUENCES['Océan']}"])
    await hass.async_block_till_done()
    assert hass.states.get(light).attributes["effect"] == "Océan"
    assert hass.states.get(ambience).state == "Océan"

    with pytest.raises(Exception, match="Effet inconnu"):
        await hass.services.async_call(
            "light", "turn_on", {"entity_id": light, "effect": "Disco"}, blocking=True
        )


async def test_entity_names_follow_home_assistant_language(hass: HomeAssistant) -> None:
    entry, hub = await _setup(hass, language="en")
    _feed(hub, [
        f"{PHILEO}/u16_w/consigne_ph/consigne/reported 740",
        f"{PHILEO}/u16_w/vol_bac/info/reported 2000",
        f"{TILD}/u8_w/aux_type/info/reported 2",
        f"{TILD}/u16_w/aux_conf/info/reported 1",
    ])
    await hass.async_block_till_done()
    name = lambda eid: hass.states.get(eid).attributes["friendly_name"]  # noqa: E731
    assert name(_eid(hass, "number", PHILEO, "ph_setpoint")) == "Phileo VP pH setpoint"
    assert name(_eid(hass, "sensor", PHILEO, "tank_remaining")) == "Phileo VP Tank remaining"
    assert name(_eid(hass, "button", PHILEO, "tank_refilled")) == "Phileo VP Tank replaced"
    # The auxiliary type appended to the name is translated too
    aux = [s for s in hass.states.async_all() if "(Heater)" in s.attributes["friendly_name"]]
    assert aux, [s.attributes["friendly_name"] for s in hass.states.async_all()]
    # The card still finds entities by the same key
    reg = er.async_get(hass)
    assert reg.async_get(_eid(hass, "number", PHILEO, "ph_setpoint")).translation_key == "ph_setpoint"


async def test_reconfigure_moves_the_centrale(hass: HomeAssistant) -> None:
    entry, hub = await _setup(
        hass, unique_id="192.0.2.10:1883", title="Vigipool 192.0.2.10 (Phileo VP)"
    )
    _feed(hub, [f"{PHILEO}/u16_r/value_ph/value/reported 728"])
    await hass.async_block_till_done()
    ph = _eid(hass, "sensor", PHILEO, "ph")
    other = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.99", "port": 1883})
    other.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    target = "custom_components.vigipool_local.config_flow.discover_modules"

    async def submit(host, **kwargs):
        with patch(target, **kwargs):
            return await hass.config_entries.flow.async_configure(
                result["flow_id"], {"host": host, "port": 1883}
            )

    assert (await submit("192.0.2.99", return_value=[PHILEO]))["errors"] == {
        "base": "already_configured"}
    assert (await submit("192.0.2.20", side_effect=OSError))["errors"] == {
        "base": "cannot_connect"}
    assert (await submit("192.0.2.20", return_value=[]))["errors"] == {"base": "no_modules"}
    # A broker that relays none of this entry's modules is another installation
    assert (await submit("192.0.2.20", return_value=["tild_000000000001"]))["errors"] == {
        "base": "other_installation"}
    assert entry.data["host"] == "192.0.2.10"

    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        done = await submit(" 192.0.2.20 ", return_value=[PHILEO, TILD])
        await hass.async_block_till_done()
    assert done["type"] is FlowResultType.ABORT and done["reason"] == "reconfigure_successful"
    assert entry.data == {"host": "192.0.2.20", "port": 1883}
    assert entry.unique_id == "192.0.2.20:1883"
    assert entry.title == "Vigipool 192.0.2.20 (Phileo VP)"
    # Reloaded on the new address, same entity
    assert entry.runtime_data is not hub and entry.runtime_data.host == "192.0.2.20"
    assert _eid(hass, "sensor", PHILEO, "ph") == ph


async def test_tracker_follows_a_centrale_that_changed_address(hass: HomeAssistant) -> None:
    from custom_components.vigipool_local import discovery
    from custom_components.vigipool_local.const import TRACK_FIRST_WAIT, TRACK_SEARCH_AFTER

    entry, hub = await _setup(
        hass, unique_id="192.0.2.10:1883", title="Vigipool 192.0.2.10 (Phileo VP)"
    )
    _feed(hub, [f"{PHILEO}/u16_r/value_ph/value/reported 728"])
    await hass.async_block_till_done()
    tracker = discovery.CentraleTracker(hass, entry, hub)
    scans: list[list[str]] = []
    found: dict[str, list[str]] = {}

    async def fake_scan(networks, port, probe):
        scans.append([str(n) for n in networks])
        return dict(found)

    async def run_check():
        tracker._async_check()
        if tracker._task is not None:
            await tracker._task

    with patch.object(discovery, "scan", side_effect=fake_scan), \
         patch.object(discovery, "async_adapter_networks",
                      AsyncMock(return_value=["192.0.2.0/24", "198.51.100.0/24"])), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()):
        # Connected: nothing to look for
        await run_check()
        assert scans == []
        # A short outage is left to the MQTT client's own reconnection
        hub._set_connected(False)
        await run_check()
        assert scans == []
        # Long outage: the centrale's /24 comes first, then Home Assistant's networks
        hub._disconnected_at -= TRACK_SEARCH_AFTER + 1
        found.update({"192.0.2.77": ["tild_000000000001"]})  # someone else's centrale
        await run_check()
        assert scans == [["192.0.2.0/24", "198.51.100.0/24"]]
        assert entry.data["host"] == "192.0.2.10"
        # Not again before the waiting time has passed
        await run_check()
        assert len(scans) == 1
        tracker._next_search -= TRACK_FIRST_WAIT + 1
        found.update({"198.51.100.5": [PHILEO, "anteaox_8C4B14106B20"]})
        await run_check()
        await hass.async_block_till_done()
    assert len(scans) == 2
    assert entry.data == {"host": "198.51.100.5", "port": 1883}
    assert entry.unique_id == "198.51.100.5:1883"
    assert entry.title == "Vigipool 198.51.100.5 (Phileo VP)"
    assert entry.runtime_data is not hub and entry.runtime_data.host == "198.51.100.5"


async def test_tracker_helpers_and_option(hass: HomeAssistant) -> None:
    from custom_components.vigipool_local import discovery

    assert discovery.host_network("192.168.20.98") == "192.168.20.0/24"
    assert discovery.host_network("centrale.lan") is None
    assert discovery.best_match({"a": ["x_1"], "b": [PHILEO, TILD], "c": [PHILEO]},
                                {PHILEO, TILD}) == "b"
    assert discovery.best_match({"a": ["x_1"]}, {PHILEO}) is None

    # After a restart nothing has been published yet: registered devices are used
    entry, hub = await _setup(hass)
    _feed(hub, [f"{PHILEO}/u16_r/value_ph/value/reported 728"])
    await hass.async_block_till_done()
    hub.modules.clear()
    assert discovery.known_modules(hass, entry, hub) == {PHILEO}

    # The search can be switched off in the options, even with no module listed
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    with patch("custom_components.vigipool_local.hub.VigipoolHub.async_start", AsyncMock()), \
         patch("custom_components.vigipool_local.hub.VigipoolHub.async_stop", AsyncMock()), \
         patch.object(discovery.CentraleTracker, "start") as start:
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"track_ip": False}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["track_ip"] is False
    start.assert_not_called()
