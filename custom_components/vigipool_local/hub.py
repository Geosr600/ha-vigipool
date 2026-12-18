"""MQTT connection to the Vigipool "centrale" broker and in-memory data store."""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import paho.mqtt.client as mqtt
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    AVAILABILITY_CHECK_INTERVAL,
    DISCONNECT_GRACE,
    DOMAIN,
    MODULE_MODELS,
    MQTT_KEEPALIVE,
    SIGNAL_AVAILABILITY,
    SIGNAL_NEW_MODULE,
    SIGNAL_NEW_TOPIC,
    SIGNAL_UPDATE,
)
from .protocol import build_topic, format_version, parse_prefix, parse_topic

_LOGGER = logging.getLogger(__name__)


SW_VERS_PATH = "u16_r/sw_vers/info"
HW_VERS_PATH = "u8_r/hw_vers/info"


@dataclass
class Module:
    """A Vigipool module seen on the broker."""

    prefix: str
    module_type: str
    mac: str
    values: dict[str, str] = field(default_factory=dict)  # path -> raw payload
    updated: dict[str, float] = field(default_factory=dict)  # path -> monotonic ts

    @property
    def model(self) -> str:
        return MODULE_MODELS.get(self.module_type, self.module_type)

    @property
    def sw_version(self) -> str | None:
        return format_version(self.values.get(SW_VERS_PATH))

    @property
    def hw_version(self) -> str | None:
        return (self.values.get(HW_VERS_PATH) or "").strip() or None

    @property
    def mac_formatted(self) -> str:
        m = self.mac.lower()
        return ":".join(m[i : i + 2] for i in range(0, 12, 2))


class VigipoolHub:
    """Owns one paho client connected to the centrale's embedded broker."""

    def __init__(self, hass: HomeAssistant, entry_id: str, host: str, port: int) -> None:
        self.hass = hass
        self.entry_id = entry_id
        # Size of each dosing tank (litres), set by the user in Home Assistant.
        self.tank_capacity: dict[str, float] = {}
        self.host = host
        self.port = port
        self.modules: dict[str, Module] = {}
        self.connected = False
        self._disconnected_at: float | None = None
        self._started_at: float | None = None
        self._client: mqtt.Client | None = None
        self._unsub_timer = None

    # ------------------------------------------------------------------ life
    async def async_start(self) -> None:
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"ha-vigipool-{uuid.uuid4().hex[:8]}",
            clean_session=True,
        )
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.reconnect_delay_set(min_delay=1, max_delay=60)
        self._client = client

        def _start() -> None:
            client.connect_async(self.host, self.port, keepalive=MQTT_KEEPALIVE)
            client.loop_start()

        self._started_at = time.monotonic()
        await self.hass.async_add_executor_job(_start)
        self._unsub_timer = async_track_time_interval(
            self.hass, self._async_check_availability,
            timedelta(seconds=AVAILABILITY_CHECK_INTERVAL),
        )

    async def async_stop(self) -> None:
        if self._unsub_timer:
            self._unsub_timer()
            self._unsub_timer = None
        client, self._client = self._client, None
        if client is None:
            return

        def _stop() -> None:
            client.disconnect()
            client.loop_stop()

        await self.hass.async_add_executor_job(_stop)

    # --------------------------------------------------------- paho threads
    def _on_connect(self, client, _userdata, _flags, reason_code, _props=None) -> None:
        if reason_code.is_failure:
            _LOGGER.warning("Vigipool %s: connection refused (%s)", self.host, reason_code)
            return
        client.subscribe("#")
        self.hass.loop.call_soon_threadsafe(self._set_connected, True)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _props=None) -> None:
        self.hass.loop.call_soon_threadsafe(self._set_connected, False)

    def _on_message(self, _client, _userdata, msg) -> None:
        try:
            payload = msg.payload.decode("utf-8", errors="replace")
        except AttributeError:
            payload = str(msg.payload)
        self.hass.loop.call_soon_threadsafe(self._process, msg.topic, payload)

    # ----------------------------------------------------------- event loop
    @callback
    def _set_connected(self, connected: bool) -> None:
        if connected == self.connected:
            return
        self.connected = connected
        if connected:
            _LOGGER.info("Vigipool %s:%s connected", self.host, self.port)
            self._disconnected_at = None
        else:
            _LOGGER.warning("Vigipool %s:%s disconnected, retrying", self.host, self.port)
            self._disconnected_at = time.monotonic()
        async_dispatcher_send(self.hass, SIGNAL_AVAILABILITY.format(entry_id=self.entry_id))

    @callback
    def _async_check_availability(self, _now: Any = None) -> None:
        if not self.connected:
            async_dispatcher_send(self.hass, SIGNAL_AVAILABILITY.format(entry_id=self.entry_id))

    @callback
    def _process(self, topic: str, payload: str) -> None:
        parsed = parse_topic(topic)
        if parsed is None or parsed.direction != "reported":
            return
        module = self.modules.get(parsed.prefix)
        if module is None:
            module = Module(parsed.prefix, parsed.module_type, parsed.mac)
            self.modules[parsed.prefix] = module
            _LOGGER.info("Vigipool module found: %s (%s)", parsed.prefix, module.model)
            async_dispatcher_send(
                self.hass, SIGNAL_NEW_MODULE.format(entry_id=self.entry_id), module
            )
        is_new_path = parsed.path not in module.values
        changed = module.values.get(parsed.path) != payload
        module.values[parsed.path] = payload
        if changed and parsed.path in (SW_VERS_PATH, HW_VERS_PATH):
            self._update_device_versions(module)
        module.updated[parsed.path] = time.monotonic()
        if is_new_path:
            async_dispatcher_send(
                self.hass, SIGNAL_NEW_TOPIC.format(entry_id=self.entry_id),
                module, parsed.path,
            )
        async_dispatcher_send(
            self.hass, SIGNAL_UPDATE.format(entry_id=self.entry_id, prefix=parsed.prefix)
        )

    def _update_device_versions(self, module: Module) -> None:
        """Mirror firmware / hardware versions on an already registered device."""
        registry = dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier(
            (DOMAIN, module.prefix), self.entry_id
        )
        if device is not None:
            registry.async_update_device(
                device.id, sw_version=module.sw_version, hw_version=module.hw_version
            )

    # ---------------------------------------------------------------- API
    @property
    def available(self) -> bool:
        """Connected, or disconnected for less than the grace period."""
        if self.connected:
            return True
        if self._disconnected_at is None:
            return False
        return time.monotonic() - self._disconnected_at < DISCONNECT_GRACE

    @property
    def disconnected_for(self) -> float | None:
        """Seconds without a connection (since start-up if it never came up);
        None while connected."""
        if self.connected:
            return None
        since = self._disconnected_at or self._started_at
        return None if since is None else time.monotonic() - since

    def get_raw(self, prefix: str, paths: tuple[str, ...]) -> str | None:
        """First available raw payload among paths (priority order)."""
        module = self.modules.get(prefix)
        if module is None:
            return None
        for path in paths:
            if path in module.values:
                return module.values[path]
        return None

    async def async_publish(
        self, prefix: str, dtype: str, name: str, qualifier: str, raw: int | str,
        optimistic_paths: tuple[str, ...] = (),
    ) -> None:
        """Publish a raw value (number, or text frame) to the "desired" topic."""
        client = self._client
        if client is None or not self.connected:
            raise ConnectionError(f"Vigipool broker {self.host} not connected")
        topic = build_topic(prefix, dtype, name, qualifier, "desired")
        payload = raw if isinstance(raw, str) else str(int(raw))

        def _publish() -> None:
            info = client.publish(topic, payload, qos=0, retain=False)
            info.wait_for_publish(timeout=5)

        await self.hass.async_add_executor_job(_publish)
        _LOGGER.debug("Vigipool publish %s = %s", topic, payload)
        # Optimistic update; the device echoes the change on info/reported.
        module = self.modules.get(prefix)
        if module is not None and optimistic_paths:
            module.values[optimistic_paths[0]] = payload
            async_dispatcher_send(
                self.hass, SIGNAL_UPDATE.format(entry_id=self.entry_id, prefix=prefix)
            )

    def diagnostics(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "port": self.port,
            "connected": self.connected,
            "modules": {
                p: {"type": m.module_type, "model": m.model, "values": dict(sorted(m.values.items()))}
                for p, m in self.modules.items()
            },
        }


def discover_modules(host: str, port: int, timeout: float = 6.0) -> list[str]:
    """Blocking: connect, listen to '#' for `timeout` s, return module prefixes.

    Raises OSError if the broker cannot be reached.
    """
    found: set[str] = set()

    def _on_message(_c, _u, msg) -> None:
        prefix = msg.topic.split("/", 1)[0]
        if parse_prefix(prefix) is not None:
            found.add(prefix)

    def _on_connect(client, _u, _f, reason_code, _p=None) -> None:
        if not reason_code.is_failure:
            client.subscribe("#")

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"ha-vigipool-probe-{uuid.uuid4().hex[:6]}",
    )
    client.on_message = _on_message
    client.on_connect = _on_connect
    client.connect(host, port, keepalive=10)
    client.loop_start()
    try:
        time.sleep(timeout)
    finally:
        client.disconnect()
        client.loop_stop()
    return sorted(found)
