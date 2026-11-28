"""Vigipool (CCEI) — local MQTT integration for the Vigipool "centrale".

One config entry = one centrale broker. Every module relayed by it (Phileo VP,
Zelia VP, Oxeo VP, Antea, ...) is discovered from its topic prefix and gets
its own device.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT, PLATFORMS
from .hub import VigipoolHub

type VigipoolConfigEntry = ConfigEntry[VigipoolHub]


async def async_setup_entry(hass: HomeAssistant, entry: VigipoolConfigEntry) -> bool:
    hub = VigipoolHub(
        hass, entry.entry_id, entry.data[CONF_HOST], entry.data.get(CONF_PORT, DEFAULT_PORT)
    )
    entry.runtime_data = hub
    await hub.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VigipoolConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
