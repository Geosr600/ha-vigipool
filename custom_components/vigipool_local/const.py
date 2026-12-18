"""Constants for the Vigipool (local MQTT) integration."""

from __future__ import annotations

DOMAIN = "vigipool_local"
MANUFACTURER = "CCEI / Vigipool"

CONF_HOST = "host"
CONF_PORT = "port"
DEFAULT_PORT = 1883
# Options: unique ids of the entities the user chose not to create.
CONF_EXCLUDED = "excluded"
# Options: look for the centrale on the network when it stays unreachable
# (its IP address may have changed). On by default.
CONF_TRACK_IP = "track_ip"

# Search for a centrale that changed address: first one after this long
# without a connection, then less and less often (the pool may simply be
# switched off for the winter).
TRACK_CHECK_INTERVAL = 60  # s
TRACK_SEARCH_AFTER = 120  # s
TRACK_FIRST_WAIT = 300  # s before the second search, doubled each time
TRACK_MAX_WAIT = 6 * 3600  # s

PLATFORMS = ["sensor", "binary_sensor", "number", "switch", "select", "light", "button"]

# After an MQTT disconnect, entities keep their last value this long before
# going unavailable (the device broker often sits on weak Wi-Fi).
DISCONNECT_GRACE = 180  # s
AVAILABILITY_CHECK_INTERVAL = 30  # s
MQTT_KEEPALIVE = 15  # s

# Topic prefix type -> commercial model name.
# Prefix format on the broker: "<type>_<MAC12>", e.g. "phileox_A0B765F996AC".
MODULE_MODELS: dict[str, str] = {
    "phileox": "Phileo VP",
    "zelix": "Zelia VP",
    "oxeox": "Oxeo VP",
    "anteaox": "Antea OX",
    "tild": "Tild VP",
    "ziphox": "Ofix VP",
    "daisyph": "Daisy pH",
    "daisyox": "Daisy OX",
    "anteam": "Antea M",
    "anteavs": "Antea VS",
    "lynx": "Lynx VP",
    "tildrc": "Tild RC",
    "x312": "VigiBrio",
    "vigiwatt": "VigiW@tt",
}

# Dispatcher signals (formatted with entry_id / prefix).
SIGNAL_NEW_MODULE = "vigipool_local_new_module_{entry_id}"
SIGNAL_NEW_TOPIC = "vigipool_local_new_topic_{entry_id}"
SIGNAL_UPDATE = "vigipool_local_update_{entry_id}_{prefix}"
SIGNAL_TANK_REFILL = "vigipool_local_tank_refill_{entry_id}_{prefix}"
SIGNAL_AVAILABILITY = "vigipool_local_availability_{entry_id}"
