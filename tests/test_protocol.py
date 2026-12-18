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
            assert p.platform in {"sensor", "binary_sensor", "number", "switch", "select", "light", "tank"}
            if p.platform in {"number", "switch", "select", "light", "tank"}:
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
    "anteavs": (points.ANTEAVS_POINTS, set()),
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


# Frames captured on a live Tild VP (December 2026).
FILT = "027F0100021C3C3C58FF010103101830385058"
AUX = "027F000001304C7F0000013C50"
LIGHT = "023E020A014C8841020A014C88"  # other layout, not handled


def test_schedule_round_trip():
    for frame in (FILT, AUX, "02830103022030304800010000", "01FF0000010060"):
        assert protocol.encode_schedule(protocol.parse_schedule(frame)) == frame
    assert protocol.parse_schedule(LIGHT) is None


def test_update_schedule_changes_one_programme_only():
    # Nothing given: same frame
    assert protocol.update_schedule(FILT, 1) == FILT
    # Enable programme 1, keep its days, slots, speed; programme 2 untouched
    assert protocol.update_schedule(FILT, 1, enabled=True) == "02FF" + FILT[4:]
    # Slots (HH:MM or HH:MM:SS, French keys accepted), speed, thermoregulation
    out = protocol.update_schedule(
        FILT, 2, speed="normal", thermoregulated=False,
        slots=[{"start": "08:00", "end": "12:30:00"}, {"debut": "14:00", "fin": "24:00"}],
    )
    assert out == "027F0100021C3C3C58" + "FF000202" + "2032" + "3860"
    # Days: Sunday = bit 0, Monday = bit 1 ... Saturday = bit 6; "enabled" kept
    assert protocol.update_schedule(AUX, 2, days=["sat", "sun"]) == AUX[:14] + "41" + AUX[16:]
    assert protocol.update_schedule(AUX, 1, days=["mon"], enabled=True)[2:4] == "82"
    # An empty list removes every slot
    assert protocol.update_schedule(AUX, 1, slots=[]) == "027F0000007F0000013C50"


def test_update_schedule_refuses_what_it_cannot_write_safely():
    import pytest
    bad = [
        dict(payload=LIGHT, program=1, enabled=True),      # unknown layout
        dict(payload=None, program=1),
        dict(payload=FILT + "00", program=1),              # trailing data
        dict(payload=FILT, program=3),
        dict(payload=FILT, program=1, days=["lundi"]),
        dict(payload=FILT, program=1, speed="turbo"),
        dict(payload=FILT, program=1, slots=[{"start": "08:10", "end": "09:00"}]),
        dict(payload=FILT, program=1, slots=[{"start": "10:00", "end": "09:00"}]),
        dict(payload=FILT, program=1, slots=[{"start": "10:00", "end": "24:15"}]),
        dict(payload=FILT, program=1, slots=[{"start": "10:00"}]),
        dict(payload=FILT, program=1, slots=[{"start": "01:00", "end": "02:00"}] * 4),
        dict(payload=AUX, program=1, max_chars=20),
    ]
    for kwargs in bad:
        payload, program = kwargs.pop("payload"), kwargs.pop("program")
        with pytest.raises(ValueError):
            protocol.update_schedule(payload, program, **kwargs)


def test_every_entity_name_has_an_english_form():
    i18n = _load("i18n")
    names = {"Bidon restant", "Bidon restant (réglage)", "Volume du bidon", "Bidon remplacé"}
    for pts in (*points.POINTS_BY_TYPE.values(), tuple(points.GENERIC_FIELDS.values())):
        for p in pts:
            names.add(p.name)
            if p.label_paths:
                names.update(p.label_map.values())
    assert sorted(n for n in names if n not in i18n.NAMES_EN) == []
    assert i18n.localize("Consigne pH", "fr-CA") == "Consigne pH"
    assert i18n.localize("Consigne pH", "en-GB") == "pH setpoint"
    assert i18n.localize("Consigne pH", "de") == "pH setpoint"
    assert i18n.localize("sans traduction", "en") == "sans traduction"


def test_vigibrio_sequences_fit_the_text_point():
    light = next(p for p in points.VIGIBRIO_POINTS if p.platform == "light")
    assert light.effect == ("s128_w", "x3_color", "info") and light.rgb_text
    assert len(light.effect_frames) == 8
    for frame in light.effect_frames.values():
        assert frame.startswith("S") and len(frame) <= 127 and frame == frame.upper()
