"""Find Vigipool centrales on a network: TCP scan of port 1883, then MQTT probe."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from collections.abc import Awaitable, Callable

_LOGGER = logging.getLogger(__name__)

MAX_HOSTS = 1024  # refuse networks larger than a /22
CONNECT_TIMEOUT = 0.6  # s
CONCURRENCY = 128


def parse_networks(text: str) -> list[ipaddress.IPv4Network]:
    """'192.168.20.0/24, 192.168.1.0/24' -> networks. Raises ValueError."""
    nets: list[ipaddress.IPv4Network] = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        net = ipaddress.IPv4Network(part, strict=False)
        if net.num_addresses > MAX_HOSTS:
            raise ValueError("network_too_large")
        nets.append(net)
    if not nets:
        raise ValueError("invalid_network")
    return nets


async def _port_open(host: str, port: int) -> bool:
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=CONNECT_TIMEOUT
        )
    except (OSError, TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True


async def find_open_hosts(networks: list[ipaddress.IPv4Network], port: int) -> list[str]:
    """Hosts of the networks with `port` open."""
    sem = asyncio.Semaphore(CONCURRENCY)
    hosts = [str(h) for net in networks for h in net.hosts()]

    async def _check(host: str) -> str | None:
        async with sem:
            return host if await _port_open(host, port) else None

    results = await asyncio.gather(*(_check(h) for h in hosts))
    return [h for h in results if h]


async def scan(
    networks: list[ipaddress.IPv4Network],
    port: int,
    probe: Callable[[str, int], Awaitable[list[str]]],
) -> dict[str, list[str]]:
    """{host: [module prefixes]} for every broker that publishes Vigipool topics.

    Non-Vigipool brokers (Mosquitto, Zigbee2MQTT...) publish no Vigipool
    prefix and are left out.
    """
    open_hosts = await find_open_hosts(networks, port)
    _LOGGER.debug("Port %s open on %s", port, open_hosts)

    async def _probe(host: str) -> tuple[str, list[str]]:
        try:
            return host, await probe(host, port)
        except OSError as err:
            _LOGGER.debug("Probe %s failed: %s", host, err)
            return host, []

    found = await asyncio.gather(*(_probe(h) for h in open_hosts))
    return {host: prefixes for host, prefixes in found if prefixes}
