"""Where to look for a centrale: Home Assistant's networks, and the search for
a centrale whose IP address changed (DHCP lease, router replaced...)."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.components import network
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_HOST,
    CONF_PORT,
    DEFAULT_PORT,
    DOMAIN,
    TRACK_CHECK_INTERVAL,
    TRACK_FIRST_WAIT,
    TRACK_MAX_WAIT,
    TRACK_SEARCH_AFTER,
)
from .hub import VigipoolHub, discover_modules
from .protocol import parse_prefix
from .scanner import parse_networks, scan

_LOGGER = logging.getLogger(__name__)

PROBE_TIMEOUT = 4.0  # s listened on each open broker during a scan


async def async_adapter_networks(hass: HomeAssistant) -> list[str]:
    """IPv4 networks of Home Assistant's enabled adapters, /22 at most each."""
    nets: list[str] = []
    try:
        for adapter in await network.async_get_adapters(hass):
            if not adapter["enabled"]:
                continue
            for ip in adapter["ipv4"]:
                prefix = max(ip["network_prefix"], 22)  # cap the scan size
                nets.append(f"{ip['address']}/{prefix}")
    except Exception:  # noqa: BLE001 - fall back to a manual entry
        _LOGGER.debug("Could not read network adapters", exc_info=True)
    # Normalise to network addresses, keep order, drop duplicates.
    out: list[str] = []
    for n in nets:
        try:
            net = str(parse_networks(n)[0])
        except ValueError:
            continue
        if net not in out:
            out.append(net)
    return out


def host_network(host: str) -> str | None:
    """/24 around an IPv4 address ("192.168.20.98" -> "192.168.20.0/24");
    None for a host name."""
    try:
        address = ipaddress.IPv4Address(host.strip())
    except ValueError:
        return None
    return str(ipaddress.IPv4Network(f"{address}/24", strict=False))


async def async_probe(hass: HomeAssistant, host: str, port: int) -> list[str]:
    """Module prefixes published by the broker at host:port."""
    return await hass.async_add_executor_job(discover_modules, host, port, PROBE_TIMEOUT)


def best_match(found: dict[str, list[str]], known: set[str]) -> str | None:
    """Host relaying the most modules of `known`; None when none relays any.

    A module carries its MAC address in its prefix, so a single common module
    is enough to tell an installation from another one.
    """
    best, score = None, 0
    for host, prefixes in sorted(found.items()):
        common = len(known.intersection(prefixes))
        if common > score:
            best, score = host, common
    return best


async def async_find_centrale(
    hass: HomeAssistant, host: str, port: int, known: set[str]
) -> str | None:
    """Address of the broker now relaying the modules of `known`.

    Scans the /24 of the last known address first in line, then Home
    Assistant's own networks. Returns None when the modules are found nowhere.
    """
    wanted = [n for n in (host_network(host),) if n]
    for net in await async_adapter_networks(hass):
        if net not in wanted:
            wanted.append(net)
    if not wanted or not known:
        return None
    try:
        networks = parse_networks(", ".join(wanted))
    except ValueError:
        return None

    async def _probe(candidate: str, candidate_port: int) -> list[str]:
        return await async_probe(hass, candidate, candidate_port)

    return best_match(await scan(networks, port, _probe), known)


def known_modules(hass: HomeAssistant, entry: ConfigEntry, hub: VigipoolHub | None) -> set[str]:
    """Module prefixes of an entry: those seen since start-up, or else the
    devices already registered (Home Assistant restarted after the move)."""
    if hub is not None and hub.modules:
        return set(hub.modules)
    registry = dr.async_get(hass)
    return {
        identifier
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id)
        for domain, identifier in device.identifiers
        if domain == DOMAIN and parse_prefix(identifier) is not None
    }


def address_in_use(hass: HomeAssistant, entry: ConfigEntry, host: str, port: int) -> bool:
    """True when another entry already points at host:port."""
    return any(
        other.entry_id != entry.entry_id
        and other.data.get(CONF_HOST) == host
        and other.data.get(CONF_PORT, DEFAULT_PORT) == port
        for other in hass.config_entries.async_entries(DOMAIN)
    )


def moved_entry_update(entry: ConfigEntry, host: str, port: int) -> dict[str, Any]:
    """Fields of an entry to change when its centrale moves to host:port."""
    old = entry.data.get(CONF_HOST, "")
    return {
        "data": {**entry.data, CONF_HOST: host, CONF_PORT: port},
        "unique_id": f"{host}:{port}",
        # The default title starts with the address: "Vigipool 192.168.20.98 (...)".
        "title": entry.title.replace(old, host) if old else entry.title,
    }


class CentraleTracker:
    """Follows a centrale whose IP address changed.

    Once the broker has been unreachable for a while, the network is scanned
    for a broker relaying the modules of this entry. Found at another address,
    the entry is updated and reloaded: entities and history are kept.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, hub: VigipoolHub) -> None:
        self.hass = hass
        self.entry = entry
        self.hub = hub
        self._unsub = None
        self._task: asyncio.Task | None = None
        self._next_search: float | None = None
        self._wait = TRACK_FIRST_WAIT

    def start(self) -> None:
        self._unsub = async_track_time_interval(
            self.hass, self._async_check, timedelta(seconds=TRACK_CHECK_INTERVAL)
        )

    def stop(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @callback
    def _async_check(self, _now: Any = None) -> None:
        down = self.hub.disconnected_for
        if down is None:  # connected: the next outage starts over
            self._next_search, self._wait = None, TRACK_FIRST_WAIT
            return
        if down < TRACK_SEARCH_AFTER or (self._task and not self._task.done()):
            return
        now = time.monotonic()
        if self._next_search is not None and now < self._next_search:
            return
        self._next_search = now + self._wait
        self._wait = min(self._wait * 2, TRACK_MAX_WAIT)
        self._task = self.entry.async_create_background_task(
            self.hass, self.async_search(), "vigipool_local_find_centrale"
        )

    async def async_search(self) -> bool:
        """One search; True when the entry was moved to a new address."""
        hub, entry = self.hub, self.entry
        known = known_modules(self.hass, entry, hub)
        if not known:
            return False
        _LOGGER.debug("Vigipool %s unreachable, looking for its modules", hub.host)
        host = await async_find_centrale(self.hass, hub.host, hub.port, known)
        if host is None or host == hub.host or hub.connected:
            return False
        if address_in_use(self.hass, entry, host, hub.port):
            _LOGGER.warning(
                "Vigipool modules of %s found at %s, already used by another entry",
                hub.host, host,
            )
            return False
        _LOGGER.warning(
            "Vigipool centrale moved from %s to %s: configuration updated", hub.host, host
        )
        # The entry's update listener reloads the integration on the new address.
        self.hass.config_entries.async_update_entry(
            entry, **moved_entry_update(entry, host, hub.port)
        )
        return True
