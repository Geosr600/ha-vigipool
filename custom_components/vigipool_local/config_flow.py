"""Config flow: automatic network search or manual IP of the Vigipool centrale."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import network
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_EXCLUDED,
    CONF_HOST,
    CONF_PORT,
    DEFAULT_PORT,
    DOMAIN,
    MODULE_MODELS,
)
from .hub import discover_modules
from .points import POINTS_BY_TYPE
from .protocol import parse_prefix
from .scanner import parse_networks, scan

_LOGGER = logging.getLogger(__name__)

CONF_NETWORKS = "networks"
CONF_CENTRALE = "centrale"
PROBE_TIMEOUT = 4.0  # s listened on each open broker during a scan


def _model(prefix: str) -> str:
    module_type, _mac = parse_prefix(prefix) or (prefix, "")
    return MODULE_MODELS.get(module_type, f"inconnu ({module_type})")


def _describe(prefixes: list[str]) -> str:
    lines = [f"- {_model(p)} : `{p}`" for p in prefixes]
    return "\n".join(lines) or "- (aucun)"


_PLATFORM_LABELS = {
    "sensor": "capteur", "binary_sensor": "état", "number": "réglage",
    "switch": "interrupteur", "select": "choix", "light": "lumière",
}


def _field(prefix: str) -> str:
    """Readable form field per module, e.g. "Tild VP (0B70)"."""
    return f"{_model(prefix)} ({prefix[-4:]})"


def entity_schema(prefixes: list[str], excluded: set[str]) -> tuple[vol.Schema, dict[str, str]]:
    """One multi-select per known module listing its entities.

    Returns the schema and the field -> prefix mapping.
    """
    schema: dict[Any, Any] = {}
    fields: dict[str, str] = {}
    for prefix in sorted(prefixes):
        module_type, _mac = parse_prefix(prefix) or (prefix, "")
        pts = POINTS_BY_TYPE.get(module_type)
        if not pts:
            continue  # unmapped module: raw sensors only
        options = [
            SelectOptionDict(
                value=p.key,
                label=f"{p.name} ({_PLATFORM_LABELS.get(p.platform, p.platform)})"
                + ("" if p.enabled_default else " — désactivée par défaut"),
            )
            for p in pts
        ]
        default = [p.key for p in pts if f"{prefix}_{p.key}" not in excluded]
        name = _field(prefix)
        fields[name] = prefix
        schema[vol.Optional(name, default=default)] = SelectSelector(
            SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)
        )
    return vol.Schema(schema), fields


def excluded_from_input(
    user_input: dict[str, Any], fields: dict[str, str], keep: set[str]
) -> list[str]:
    """Unique ids left unticked; `keep` = exclusions of modules not shown."""
    excluded = set(keep)
    for name, prefix in fields.items():
        module_type, _mac = parse_prefix(prefix) or (prefix, "")
        chosen = set(user_input.get(name, []))
        for p in POINTS_BY_TYPE.get(module_type, ()):
            uid = f"{prefix}_{p.key}"
            excluded.discard(uid)
            if p.key not in chosen:
                excluded.add(uid)
    return sorted(excluded)


class VigipoolConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return VigipoolOptionsFlow()

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._found: list[str] = []
        self._centrales: dict[str, list[str]] = {}

    # ------------------------------------------------------------- entry
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["scan", "manual"])

    # ------------------------------------------------------- auto search
    async def _default_networks(self) -> str:
        nets: list[str] = []
        try:
            for adapter in await network.async_get_adapters(self.hass):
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
        return ", ".join(out)

    async def _probe(self, host: str, port: int) -> list[str]:
        return await self.hass.async_add_executor_job(
            discover_modules, host, port, PROBE_TIMEOUT
        )

    async def async_step_scan(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            try:
                nets = parse_networks(user_input[CONF_NETWORKS])
            except ValueError as err:
                errors[CONF_NETWORKS] = (
                    "network_too_large" if str(err) == "network_too_large" else "invalid_network"
                )
            else:
                self._centrales = await scan(nets, port, self._probe)
                self._data = {CONF_PORT: port}
                if self._centrales:
                    return await self.async_step_pick()
                errors["base"] = "no_centrale"
            default_nets = user_input[CONF_NETWORKS]
        else:
            default_nets = await self._default_networks()

        schema = vol.Schema(
            {
                vol.Required(CONF_NETWORKS, default=default_nets): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
            }
        )
        return self.async_show_form(step_id="scan", data_schema=schema, errors=errors)

    async def async_step_pick(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        configured = {
            e.data.get(CONF_HOST) for e in self._async_current_entries(include_ignore=False)
        }
        if user_input is not None:
            host = user_input[CONF_CENTRALE]
            self._data[CONF_HOST] = host
            self._found = self._centrales[host]
            return await self.async_step_entities()

        options = [
            SelectOptionDict(
                value=host,
                label=f"{host} — {', '.join(_model(p) for p in prefixes)}"
                + (" (déjà configurée)" if host in configured else ""),
            )
            for host, prefixes in sorted(self._centrales.items())
        ]
        schema = vol.Schema(
            {
                vol.Required(CONF_CENTRALE, default=options[0]["value"]): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.LIST)
                )
            }
        )
        return self.async_show_form(
            step_id="pick",
            data_schema=schema,
            description_placeholders={"count": str(len(options))},
        )

    # ------------------------------------------------------------ manual
    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            try:
                found = await self.hass.async_add_executor_job(discover_modules, host, port)
            except OSError as err:
                _LOGGER.warning("Vigipool %s:%s unreachable: %s", host, port, err)
                errors["base"] = "cannot_connect"
            else:
                self._data = {CONF_HOST: host, CONF_PORT: port}
                self._found = found
                if not found:
                    errors["base"] = "no_modules"
                else:
                    return await self.async_step_confirm()

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema, errors=errors)

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_entities()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"modules": _describe(self._found)},
        )

    # ---------------------------------------------------------- entities
    async def async_step_entities(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema, fields = entity_schema(self._found, set())
        if user_input is not None or not fields:
            excluded = excluded_from_input(user_input or {}, fields, set()) if fields else []
            return await self._async_create(excluded)
        return self.async_show_form(step_id="entities", data_schema=schema)

    # ------------------------------------------------------------ common
    async def _async_create(self, excluded: list[str] | None = None) -> ConfigFlowResult:
        host, port = self._data[CONF_HOST], self._data[CONF_PORT]
        await self.async_set_unique_id(f"{host}:{port}")
        self._abort_if_unique_id_configured()
        models = ", ".join(sorted({_model(p) for p in self._found}))
        return self.async_create_entry(
            title=f"Vigipool {host}" + (f" ({models})" if models else ""),
            data={CONF_HOST: host, CONF_PORT: port},
            options={CONF_EXCLUDED: excluded or []},
        )


class VigipoolOptionsFlow(OptionsFlow):
    """Choose the entities to create for the modules seen on the broker."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        current = set(self.config_entry.options.get(CONF_EXCLUDED, ()))
        hub = getattr(self.config_entry, "runtime_data", None)
        prefixes = list(hub.modules) if hub is not None else []
        schema, fields = entity_schema(prefixes, current)
        if not fields:
            return self.async_abort(reason="no_modules")
        if user_input is not None:
            shown = set(fields.values())
            keep = {uid for uid in current if not any(uid.startswith(f"{p}_") for p in shown)}
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_EXCLUDED: excluded_from_input(user_input, fields, keep),
                }
            )
        return self.async_show_form(step_id="init", data_schema=schema)
