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
