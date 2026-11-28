"""Diagnostics: dump every topic seen per module (handy to map new modules)."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import VigipoolConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VigipoolConfigEntry
) -> dict[str, Any]:
    return entry.runtime_data.diagnostics()
