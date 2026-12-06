"""Pure helpers for the Vigipool MQTT topic scheme (no Home Assistant imports).

Topic layout published by every Vigipool module (the "centrale" also relays
the modules paired to it):

    <type>_<MAC12>/<dtype>_<r|w>/<name>/<qualifier>/<direction>

    phileox_A0B765F996AC/u16_r/value_ph/value/reported   -> 728 (pH 7.28)
    zelix_8C4B14821190/u8_w/mode_ely/info/reported        -> 2 (auto)

Writes go to the same path with direction "desired".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PREFIX_RE = re.compile(r"^([a-z0-9]+)_([0-9A-Fa-f]{12})$")

# Raw u16 values the firmware uses for "invalid / not configured".
SENTINEL_RAW_VALUES = frozenset({65534, 65535})


@dataclass(frozen=True)
class ParsedTopic:
    """A decomposed Vigipool topic."""

    prefix: str  # e.g. "phileox_A0B765F996AC"
    module_type: str  # e.g. "phileox"
    mac: str  # e.g. "A0B765F996AC"
    dtype: str  # e.g. "u16_r"
    name: str  # e.g. "value_ph"
    qualifier: str  # e.g. "value", "info", "consigne"
    direction: str  # "reported" or "desired"

    @property
    def path(self) -> str:
        """Key identifying a data point inside a module (direction excluded)."""
        return f"{self.dtype}/{self.name}/{self.qualifier}"


def parse_prefix(prefix: str) -> tuple[str, str] | None:
    """Split "phileox_A0B765F996AC" into ("phileox", "A0B765F996AC")."""
    match = _PREFIX_RE.match(prefix)
    if not match:
        return None
    return match.group(1).lower(), match.group(2).upper()


def parse_topic(topic: str) -> ParsedTopic | None:
    """Parse a Vigipool topic; None if it does not follow the scheme."""
    parts = topic.split("/")
    if len(parts) != 5:
        return None
    prefix, dtype, name, qualifier, direction = parts
    split = parse_prefix(prefix)
    if split is None:
        return None
    if direction not in ("reported", "desired"):
        return None
    return ParsedTopic(prefix, split[0], split[1], dtype, name, qualifier, direction)


def build_topic(prefix: str, dtype: str, name: str, qualifier: str, direction: str) -> str:
    """Build a Vigipool topic."""
    return f"{prefix}/{dtype}/{name}/{qualifier}/{direction}"


def parse_number(payload: str | None) -> float | None:
    """Parse a numeric payload; None for empty / non-numeric payloads."""
    if payload is None:
        return None
    text = payload.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def is_sentinel(raw: float | None) -> bool:
    """True when a raw value is a firmware "invalid" marker."""
    return raw is not None and int(raw) in SENTINEL_RAW_VALUES


def scale_read(raw: float | None, divisor: float) -> float | None:
    """Raw device value -> user value."""
    if raw is None:
        return None
    return raw / divisor if divisor != 1 else raw


def scale_write(value: float, divisor: float) -> int:
    """User value -> raw integer to publish."""
    return int(round(value * divisor))


def error_bits(raw: float | None) -> list[int] | None:
    """Indices of the bits set in a u32 error register."""
    if raw is None:
        return None
    value = int(raw) & 0xFFFFFFFF
    return [bit for bit in range(32) if value & (1 << bit)]


def is_writable_dtype(dtype: str) -> bool:
    """Data types ending in "_w" accept "desired" publishes."""
    return dtype.endswith("_w")


def to_signed(raw: float | None, dtype: str) -> float | None:
    """Two's complement for i8/i16/i32 values published as unsigned."""
    if raw is None or not dtype.startswith("i"):
        return raw
    bits = {"i8": 8, "i16": 16, "i32": 32}.get(dtype.split("_", 1)[0])
    if bits is None or not float(raw).is_integer():
        return raw
    value = int(raw)
    if (1 << (bits - 1)) <= value < (1 << bits):
        return float(value - (1 << bits))
    return raw


def format_version(payload: str | None) -> str | None:
    """Firmware version as the Vigipool app shows it.

    sw_vers is read in hexadecimal, as in CCEI's own templates
    (``float('%0x' % value) / 100``): 1328 = 0x530 -> "5.30".
    Anything else is returned as received.
    """
    if payload is None:
        return None
    text = payload.strip()
    if not text:
        return None
    try:
        value = int(float(text))
    except ValueError:
        return text
    digits = f"{value:x}"
    if not digits.isdigit():
        return text
    number = int(digits)
    return f"{number // 100}.{number % 100:02d}"


# --------------------------------------------------------------------------
# Weekly programmes (Tild VP: filt_sched s128_w, aux_sched / light_sched s44_w)
#
# Hex string: 1 byte = number of programmes, then for each programme:
#   days      bit 7 = programme active, bit 0 = Sunday ... bit 6 = Saturday
#   thermo    01 = thermoregulated (filtration only)
#   speed     00 auto, 01 eco, 02 normal, 03 turbo (filtration only)
#   count     number of time slots (0-3)
#   slots     count x (start, end), in quarters of an hour (0-96)
# Layout decoded by kalhimeo on a live Tild VP (github.com/kalhimeo/ha-tild-vp).
# --------------------------------------------------------------------------
SCHEDULE_DAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
# Bit of each day in the "days" byte, in SCHEDULE_DAYS order.
_DAY_BITS = (1, 2, 3, 4, 5, 6, 0)
SCHEDULE_SPEEDS = {0: "Auto", 1: "Éco", 2: "Normale", 3: "Turbo"}


def _quarter(value: int) -> str:
    return f"{value // 4:02d}:{(value % 4) * 15:02d}"


def decode_schedule(payload: str | None) -> list[dict] | None:
    """Decode a weekly programme frame; None if it does not follow the layout."""
    if payload is None:
        return None
    text = payload.strip()
    if text[:2].lower() == "0x":
        text = text[2:]
    if not text or len(text) % 2:
        return None
    try:
        data = bytes.fromhex(text)
    except ValueError:
        return None
    count, pos, programmes = data[0], 1, []
    if count > 8:
        return None
    for _ in range(count):
        if pos + 4 > len(data):
            return None
        days, thermo, speed, slots = data[pos : pos + 4]
        pos += 4
        if slots > 8 or pos + 2 * slots > len(data):
            return None
        ranges = []
        for _ in range(slots):
            start, end = data[pos], data[pos + 1]
            pos += 2
            if start > 96 or end > 96:
                return None
            ranges.append({"debut": _quarter(start), "fin": _quarter(end)})
        programmes.append({
            "actif": bool(days & 0x80),
            "jours": [d for d, bit in zip(SCHEDULE_DAYS, _DAY_BITS) if days & (1 << bit)],
            "thermoregule": thermo == 1,
            "vitesse": SCHEDULE_SPEEDS.get(speed, f"code {speed}"),
            "creneaux": ranges,
        })
    return programmes


def schedule_summary(programmes: list[dict]) -> str:
    """Short state text, e.g. "P1 08:00-12:00, 14:00-18:00 · P2 inactif"."""
    if not programmes:
        return "Aucun programme"
    parts = []
    for i, prog in enumerate(programmes, 1):
        if not prog["actif"]:
            parts.append(f"P{i} inactif")
        elif not prog["creneaux"]:
            parts.append(f"P{i} sans créneau")
        else:
            slots = ", ".join(f"{s['debut']}-{s['fin']}" for s in prog["creneaux"])
            parts.append(f"P{i} {slots}")
    return " · ".join(parts)[:255]


def decode_flags(raw: float | None, labels: dict[int, str],
                 off_labels: dict[int, str] | None = None) -> list[str] | None:
    """Labels of a bit field: set bits from labels, clear bits from off_labels."""
    if raw is None:
        return None
    value = int(raw)
    out = []
    for bit in sorted(set(labels) | set(off_labels or {})):
        if value & (1 << bit):
            if bit in labels:
                out.append(labels[bit])
        elif off_labels and bit in off_labels:
            out.append(off_labels[bit])
    known = set(labels) | set(off_labels or {})
    out += [f"bit {b}" for b in range(32) if value & (1 << b) and b not in known]
    return out
