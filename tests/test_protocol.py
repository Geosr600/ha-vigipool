"""Unit tests for the HA-independent parts (protocol + point tables)."""

import importlib.util
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "vigipool_local"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"vigipool_{name}", BASE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


protocol = _load("protocol")
points = _load("points")


def test_parse_topic_phileo():
    t = protocol.parse_topic("phileox_A0B765F996AC/u16_r/value_ph/value/reported")
    assert t.prefix == "phileox_A0B765F996AC"
    assert t.module_type == "phileox"
    assert t.mac == "A0B765F996AC"
    assert t.path == "u16_r/value_ph/value"
    assert t.direction == "reported"


def test_parse_topic_rejects_foreign():
    assert protocol.parse_topic("zigbee2mqtt/bridge/state") is None
    assert protocol.parse_topic("phileox_XYZ/u16_r/value_ph/value/reported") is None
    assert protocol.parse_topic("zelix_8C4B14821190/u16_r/value_temp/value/other") is None


def test_unknown_module_type_is_parsed():
    t = protocol.parse_topic("anteax_112233445566/u8_r/foo/info/reported")
    assert t.module_type == "anteax"


def test_build_desired_topic():
    assert (
        protocol.build_topic("phileox_A0B765F996AC", "u16_w", "consigne_ph", "consigne", "desired")
        == "phileox_A0B765F996AC/u16_w/consigne_ph/consigne/desired"
    )


def test_numbers_and_sentinels():
    assert protocol.parse_number("728") == 728
    assert protocol.parse_number("-27") == -27
    assert protocol.parse_number("") is None
    assert protocol.parse_number("abc") is None
    assert protocol.is_sentinel(65535) and protocol.is_sentinel(65534)
    assert not protocol.is_sentinel(740)
    assert protocol.scale_write(7.2, 100) == 720
    assert protocol.scale_write(15.5, 10) == 155


def test_error_bits():
    assert protocol.error_bits(0) == []
    assert protocol.error_bits(16384) == [14]
    assert protocol.error_bits(2147483648) == [31]


def test_point_tables_are_consistent():
    keys_by_type = {}
    for mtype, pts in points.POINTS_BY_TYPE.items():
        keys = [p.key for p in pts]
        assert len(keys) == len(set(keys)), f"duplicate key in {mtype}"
        keys_by_type[mtype] = keys
        for p in pts:
            assert p.platform in {"sensor", "binary_sensor", "number", "switch", "select", "light"}
            if p.platform in {"number", "switch", "select", "light"}:
                assert protocol.is_writable_dtype(p.dtype), p.key
            if p.platform == "select":
                assert p.value_map
            if p.platform == "number":
                assert p.min_value is not None and p.max_value is not None


def test_phileo_setpoint_paths():
    sp = next(p for p in points.PHILEO_POINTS if p.key == "ph_setpoint")
    assert sp.read_paths == ("u16_w/consigne_ph/info", "u16_w/consigne_ph/consigne")
    assert sp.write_path == ("u16_w", "consigne_ph", "consigne")


def test_zelia_sample_fixture_covers_points():
    """Every Zelia point (except optional ones) exists in a real capture."""
    sample = Path(__file__).parent / "fixtures" / "mqtt_zelix_sample.txt"  # echavet/vigipool (MIT)
    seen = set()
    for line in sample.read_text().splitlines():
        topic = line.split(" ", 1)[0]
        t = protocol.parse_topic(topic)
        if t:
            seen.add(t.path)
    missing = [p.key for p in points.ZELIA_POINTS if not set(p.read_paths) & seen]
    # winter_mode is not in the sample capture
    assert set(missing) <= {"winter_mode"}, missing


def _seen_paths(name):
    sample = Path(__file__).parent / "fixtures" / f"mqtt_{name}_sample.txt"
    seen, values = set(), {}
    for line in sample.read_text().splitlines():
        topic, _, payload = line.partition(" ")
        t = protocol.parse_topic(topic)
        if t:
            seen.add(t.path)
            values[t.path] = payload.strip()
    return seen, values


# Live captures from a test installation (December 2026).
LIVE_CAPTURES = {
    "tild": (points.TILD_POINTS, set()),
    # filt_mode is in CCEI's template but not published by the live unit.
    "anteavs": (points.ANTEAVS_POINTS, {"filt_mode"}),
    "phileox": (points.PHILEO_POINTS, set()),
    "oxeox": (points.OXEO_POINTS, set()),
}


def test_live_captures_cover_points():
    """Every point of these modules exists in a real capture."""
    for name, (pts, optional) in LIVE_CAPTURES.items():
        seen, _ = _seen_paths(name)
        missing = {p.key for p in pts if not set(p.read_paths) & seen}
        assert missing <= optional, (name, missing)


def test_source_points_read_live_qualifier():
    for name, key in (("tild", "source_temp"), ("phileox", "source_ph"),
                      ("oxeox", "source_orp")):
        seen, _ = _seen_paths(name)
        pts, _ = LIVE_CAPTURES[name]
        p = next(p for p in pts if p.key == key)
        assert p.read_paths[0] in seen, (name, key)


def test_model_id_is_first_serial_byte():
    for name in ("zelix", *LIVE_CAPTURES):
        _, values = _seen_paths(name)
        serial = values["s33_r/serial_num/info"]
        assert int(values["u8_r/model_id/info"]) == int(serial[:2], 16), name


def test_generic_point_uses_received_path():
    p = points.generic_point("u16_r/value_temp/value")
    assert p.read_paths == ("u16_r/value_temp/value",) and p.kind == "auto_temp"
    assert points.generic_point("u8_w/unknown_field/info") is None


def test_every_ccei_module_has_a_model_name():
    const = _load("const")
    for mtype in points.POINTS_BY_TYPE:
        assert mtype in const.MODULE_MODELS, mtype


def test_translations_match_strings():
    import json
    strings = json.loads((BASE / "strings.json").read_text())
    for lang in ("en", "fr"):
        tr = json.loads((BASE / "translations" / f"{lang}.json").read_text())
        assert tr["config"]["step"].keys() == strings["config"]["step"].keys(), lang
        assert tr["config"]["error"].keys() == strings["config"]["error"].keys(), lang
        assert tr["config"]["step"]["user"]["menu_options"].keys() == {"scan", "manual"}
    en = json.loads((BASE / "translations" / "en.json").read_text())
    assert en == strings


def test_format_version_reads_hex():
    assert protocol.format_version("1328") == "5.30"
    assert protocol.format_version("258") == "1.02"
    assert protocol.format_version("26") == "26"  # 0x1A: not a decimal version
    assert protocol.format_version("abc") == "abc"
    assert protocol.format_version(" ") is None


def test_to_signed():
    assert protocol.to_signed(251.0, "i8_w") == -5
    assert protocol.to_signed(-5.0, "i8_w") == -5
    assert protocol.to_signed(65436.0, "i16_w") == -100
    assert protocol.to_signed(251.0, "u8_w") == 251


def test_decode_schedule():
    progs = protocol.decode_schedule("02830103022030304800010000")
    assert len(progs) == 2
    assert progs[0]["actif"] and progs[0]["jours"] == ["lundi", "dimanche"]
    assert progs[0]["creneaux"] == [{"debut": "08:00", "fin": "12:00"},
                                    {"debut": "12:00", "fin": "18:00"}]
    assert progs[1] == {"actif": False, "jours": [], "thermoregule": True,
                        "vitesse": "Auto", "creneaux": []}
    # Full week, active, one slot 00:00-24:00
    full = protocol.decode_schedule("01FF0000010060")
    assert full[0]["jours"] == list(protocol.SCHEDULE_DAYS)
    assert full[0]["creneaux"] == [{"debut": "00:00", "fin": "24:00"}]
    assert protocol.schedule_summary(full) == "P1 00:00-24:00"
    # Trailing padding is tolerated, truncated or invalid frames are not
    assert protocol.decode_schedule("0100000000" + "00" * 10) is not None
    assert protocol.decode_schedule("02820103") is None
    assert protocol.decode_schedule("zz") is None
    assert protocol.decode_schedule("01FF00000161") is None


def test_decode_flags():
    labels = {0: "A", 1: "B"}
    assert protocol.decode_flags(0, labels, {0: "pas A"}) == ["pas A"]
    assert protocol.decode_flags(3, labels) == ["A", "B"]
    assert protocol.decode_flags(4, labels) == ["bit 2"]
