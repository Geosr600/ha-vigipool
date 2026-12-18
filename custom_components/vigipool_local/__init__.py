"""Vigipool (CCEI) — local MQTT integration for the Vigipool "centrale".

One config entry = one centrale broker. Every module relayed by it (Phileo VP,
Zelia VP, Oxeo VP, Antea, ...) is discovered from its topic prefix and gets
its own device.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_EXCLUDED,
    CONF_HOST,
    CONF_PORT,
    CONF_TRACK_IP,
    DEFAULT_PORT,
    PLATFORMS,
)
from .discovery import CentraleTracker
from .hub import VigipoolHub
from .points import POINTS_BY_TYPE

type VigipoolConfigEntry = ConfigEntry[VigipoolHub]


async def async_setup_entry(hass: HomeAssistant, entry: VigipoolConfigEntry) -> bool:
    hub = VigipoolHub(
        hass, entry.entry_id, entry.data[CONF_HOST], entry.data.get(CONF_PORT, DEFAULT_PORT)
    )
    entry.runtime_data = hub
    _remove_excluded(hass, entry)
    _remove_moved(hass, entry)
    await hub.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    if entry.options.get(CONF_TRACK_IP, True):
        tracker = CentraleTracker(hass, entry, hub)
        tracker.start()
        entry.async_on_unload(tracker.stop)
    return True


def _remove_excluded(hass: HomeAssistant, entry: VigipoolConfigEntry) -> None:
    """Drop from the registry the entities the user unticked."""
    excluded = set(entry.options.get(CONF_EXCLUDED, ()))
    if not excluded:
        return
    registry = er.async_get(hass)
    for reg in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg.unique_id in excluded:
            registry.async_remove(reg.entity_id)


def _remove_moved(hass: HomeAssistant, entry: VigipoolConfigEntry) -> None:
    """Drop entities whose point moved to another platform in a later version.

    (Antea VS "Mode skimmer": sensor until 0.7.2, switch since.) The unique id
    is kept, so the stale entity would otherwise stay unavailable forever.
    """
    registry = er.async_get(hass)
    for reg in er.async_entries_for_config_entry(registry, entry.entry_id):
        module_type, _, rest = reg.unique_id.partition("_")
        _mac, _, key = rest.partition("_")
        point = next(
            (p for p in POINTS_BY_TYPE.get(module_type, ()) if p.key == key), None
        )
        if point is not None and point.platform != reg.domain:
            registry.async_remove(reg.entity_id)


async def _async_options_updated(hass: HomeAssistant, entry: VigipoolConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: VigipoolConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
    return unloaded
