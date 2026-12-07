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


def parse_schedule(payload: str | None) -> list[list] | None:
    """Raw programmes of a frame: [days, thermo, speed, [(start, end), ...]].

    None if the frame does not follow the layout.
    """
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
            ranges.append((start, end))
        programmes.append([days, thermo, speed, ranges])
    return programmes


def decode_light_schedule(
    payload: str | None, colours: dict[int, str], levels: dict[int, str],
    speeds: dict[int, str],
) -> list[dict] | None:
    """Decode the lighting programme frame (Tild VP light_sched).

    Layout of CCEI's Jeedom plugin (get_sched_value, vigipool_modal_light_prog):
    1 byte = number of programmes, then for each programme:
      days     bit 7 = programme active, bit 0 = Sunday ... bit 6 = Saturday
      colour   colour / sequence code (as light_code)
      options  bits 0-1 = intensity step, bits 2 / 3 / 4 = sequence speed 1 / 2 / 3
      count    number of time slots (1-3)
      slots    count x (start, duration + 128), in quarters of an hour
    None if the frame does not follow it.
    """
    if payload is None:
        return None
    text = payload.strip()
    if not text or len(text) % 2:
        return None
    try:
        data = bytes.fromhex(text)
    except ValueError:
        return None
    count, pos, programmes = data[0], 1, []
    if not 1 <= count <= 3:
        return None
    for _ in range(count):
        if pos + 4 > len(data):
            return None
        days, colour, options, slots = data[pos : pos + 4]
        pos += 4
        if colour not in colours or slots > 3 or pos + 2 * slots > len(data):
            return None
        ranges = []
        for _ in range(slots):
            start, length = data[pos], data[pos + 1]
            pos += 2
            # Bit 7 marks a duration; without it the byte is an end time.
            if start > 96 or (length & 0x7F) > 96:
                return None
            end = (start + (length & 0x7F)) % 96 if length & 0x80 else length
            item = {"debut": _quarter(start), "fin": _quarter(end)}
            if length & 0x80:
                item["duree"] = _quarter(length & 0x7F)
            ranges.append(item)
        speed = {0b001: 1, 0b010: 2, 0b100: 3}.get((options >> 2) & 0b111)
        programmes.append({
            "actif": bool(days & 0x80),
            "jours": [d for d, bit in zip(SCHEDULE_DAYS, _DAY_BITS) if days & (1 << bit)],
            "couleur": colours[colour],
            "intensite": levels.get(options & 0b11),
            "vitesse": speeds.get(speed) if colour >= 16 else None,
            "creneaux": ranges,
        })
    if pos != len(data):
        return None
    return programmes


def decode_schedule(payload: str | None) -> list[dict] | None:
    """Decode a weekly programme frame; None if it does not follow the layout."""
    raw = parse_schedule(payload)
    if raw is None:
        return None
    return [
        {
            "actif": bool(days & 0x80),
            "jours": [d for d, bit in zip(SCHEDULE_DAYS, _DAY_BITS) if days & (1 << bit)],
            "thermoregule": thermo == 1,
            "vitesse": SCHEDULE_SPEEDS.get(speed, f"code {speed}"),
            "creneaux": [{"debut": _quarter(a), "fin": _quarter(b)} for a, b in ranges],
        }
        for days, thermo, speed, ranges in raw
    ]


def encode_schedule(programmes: list[list]) -> str:
    """Frame (upper-case hex) of raw programmes, as returned by parse_schedule."""
    out = bytearray([len(programmes)])
    for days, thermo, speed, ranges in programmes:
        out += bytes([days, thermo, speed, len(ranges)])
        for start, end in ranges:
            out += bytes([start, end])
    return out.hex().upper()


# Service keys: day -> bit of the "days" byte, speed -> code.
SCHEDULE_DAY_KEYS = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 0}
SCHEDULE_SPEED_KEYS = {"auto": 0, "eco": 1, "normal": 2, "boost": 3}
SCHEDULE_MAX_SLOTS = 3  # as in the Vigipool app


def _to_quarter(value: object) -> int:
    """"HH:MM" or "HH:MM:SS" (quarter-hour steps, up to 24:00) -> quarters."""
    parts = str(value).strip().split(":")
    try:
        hours, minutes = int(parts[0]), int(parts[1])
        seconds = int(parts[2]) if len(parts) > 2 else 0
    except (ValueError, IndexError):
        raise ValueError(f"heure invalide : {value!r} (attendu HH:MM)") from None
    if len(parts) > 3 or seconds or minutes % 15 or not 0 <= minutes < 60 \
            or not 0 <= hours <= 24 or (hours == 24 and minutes):
        raise ValueError(f"heure invalide : {value!r} (quarts d'heure, de 00:00 à 24:00)")
    return hours * 4 + minutes // 15


def update_schedule(
    payload: str | None,
    program: int,
    *,
    enabled: bool | None = None,
    days: list[str] | None = None,
    slots: list[dict] | None = None,
    speed: str | None = None,
    thermoregulated: bool | None = None,
    max_chars: int | None = None,
) -> str:
    """New frame with one programme changed; what is not given is kept.

    `program` is 1-based. Raises ValueError when the current frame cannot be
    rebuilt identically (unknown layout) or when a value is invalid, so that
    nothing unexpected is ever written to the box.
    """
    programmes = parse_schedule(payload)
    if programmes is None:
        raise ValueError("programme actuel inconnu ou d'un format non géré")
    if encode_schedule(programmes) != payload.strip().upper().removeprefix("0X"):
        raise ValueError("la trame actuelle contient des données non gérées")
    if not 1 <= program <= len(programmes):
        raise ValueError(f"programme {program} inexistant (1 à {len(programmes)})")
    prog = programmes[program - 1]
    if days is not None:
        unknown = [d for d in days if d not in SCHEDULE_DAY_KEYS]
        if unknown:
            raise ValueError(f"jour inconnu : {unknown[0]!r}")
        prog[0] = (prog[0] & 0x80) | sum(1 << SCHEDULE_DAY_KEYS[d] for d in set(days))
    if enabled is not None:
        prog[0] = (prog[0] | 0x80) if enabled else (prog[0] & 0x7F)
    if thermoregulated is not None:
        prog[1] = 1 if thermoregulated else 0
    if speed is not None:
        if speed not in SCHEDULE_SPEED_KEYS:
            raise ValueError(f"vitesse inconnue : {speed!r}")
        prog[2] = SCHEDULE_SPEED_KEYS[speed]
    if slots is not None:
        if len(slots) > SCHEDULE_MAX_SLOTS:
            raise ValueError(f"{SCHEDULE_MAX_SLOTS} créneaux au maximum")
        ranges = []
        for slot in slots:
            if not isinstance(slot, dict):
                raise ValueError("créneau invalide (attendu : start et end)")
            start = slot.get("start", slot.get("debut"))
            end = slot.get("end", slot.get("fin"))
            if start is None or end is None:
                raise ValueError("créneau invalide (attendu : start et end)")
            a, b = _to_quarter(start), _to_quarter(end)
            if a >= b:
                raise ValueError(f"créneau invalide : {start} n'est pas avant {end}")
            ranges.append((a, b))
        prog[3] = ranges
    frame = encode_schedule(programmes)
    if max_chars is not None and len(frame) > max_chars:
        raise ValueError("programme trop long pour le coffret")
    return frame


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
            colour = f" {prog['couleur']}" if prog.get("couleur") else ""
            parts.append(f"P{i} {slots}{colour}")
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
