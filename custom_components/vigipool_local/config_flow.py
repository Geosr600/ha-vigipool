"""Config flow: automatic network search or manual IP of the Vigipool centrale."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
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
    CONF_TRACK_IP,
    DEFAULT_PORT,
    DOMAIN,
    MODULE_MODELS,
)
from .discovery import (
    PROBE_TIMEOUT,
    address_in_use,
    async_adapter_networks,
    known_modules,
    moved_entry_update,
)
from .hub import discover_modules
from .i18n import is_french, localize
from .points import POINTS_BY_TYPE
from .protocol import parse_prefix
from .scanner import parse_networks, scan

_LOGGER = logging.getLogger(__name__)

CONF_NETWORKS = "networks"
CONF_CENTRALE = "centrale"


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
_PLATFORM_LABELS_EN = {
    "sensor": "sensor", "binary_sensor": "state", "number": "setting",
    "switch": "switch", "select": "choice", "light": "light",
}


def _field(prefix: str) -> str:
    """Readable form field per module, e.g. "Tild VP (0B70)"."""
    return f"{_model(prefix)} ({prefix[-4:]})"


def entity_schema(
    prefixes: list[str], excluded: set[str], language: str | None = "fr"
) -> tuple[vol.Schema, dict[str, str]]:
    """One multi-select per known module listing its entities.

    Returns the schema and the field -> prefix mapping.
    """
    french = is_french(language)
    kinds = _PLATFORM_LABELS if french else _PLATFORM_LABELS_EN
    off = " — désactivée par défaut" if french else " — disabled by default"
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
                label=f"{localize(p.name, language)} ({kinds.get(p.platform, p.platform)})"
                + ("" if p.enabled_default else off),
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
        return ", ".join(await async_adapter_networks(self.hass))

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

    # ------------------------------------------------------- reconfigure
    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """New address of the centrale; entities and history are kept."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        host = entry.data.get(CONF_HOST, "")
        port = entry.data.get(CONF_PORT, DEFAULT_PORT)
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            known = known_modules(self.hass, entry, getattr(entry, "runtime_data", None))
            if address_in_use(self.hass, entry, host, port):
                errors["base"] = "already_configured"
            else:
                try:
                    found = await self.hass.async_add_executor_job(discover_modules, host, port)
                except OSError as err:
                    _LOGGER.warning("Vigipool %s:%s unreachable: %s", host, port, err)
                    errors["base"] = "cannot_connect"
                else:
                    if not found:
                        errors["base"] = "no_modules"
                    elif known and not known.intersection(found):
                        # Another installation: its modules would be added
                        # next to entities that never come back.
                        errors["base"] = "other_installation"
            if not errors:
                return self.async_update_and_abort(
                    entry, **moved_entry_update(entry, host, port)
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=host): str,
                vol.Required(CONF_PORT, default=port): int,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    # ---------------------------------------------------------- entities
    async def async_step_entities(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema, fields = entity_schema(self._found, set(), self.hass.config.language)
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
        schema, fields = entity_schema(prefixes, current, self.hass.config.language)
        track = self.config_entry.options.get(CONF_TRACK_IP, True)
        schema = schema.extend({vol.Required(CONF_TRACK_IP, default=track): bool})
        if user_input is not None:
            shown = set(fields.values())
            keep = {uid for uid in current if not any(uid.startswith(f"{p}_") for p in shown)}
            return self.async_create_entry(
                data={
                    **self.config_entry.options,
                    CONF_EXCLUDED: excluded_from_input(user_input, fields, keep),
                    CONF_TRACK_IP: bool(user_input.get(CONF_TRACK_IP, True)),
                }
            )
        return self.async_show_form(step_id="init", data_schema=schema)
