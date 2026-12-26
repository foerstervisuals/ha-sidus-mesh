"""Control Aputure and amaran lights in a Sidus Bluetooth mesh through YAML."""

from __future__ import annotations

from homeassistant.const import (
    CONF_LIGHTS,
    CONF_NAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.typing import ConfigType
import voluptuous as vol

from .const import (
    CONF_APP_KEY,
    CONF_BATTERY,
    CONF_COLOR,
    CONF_EFFECTS,
    CONF_INITIAL_SEQUENCE,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NET_KEY,
    CONF_NODE_ADDRESS,
    CONF_SOURCE_ADDRESS,
    DEFAULT_SOURCE_ADDRESS,
    DOMAIN,
)
from .hub import MAX_SEQUENCE, SidusMeshHub
from .mesh import MeshNetwork
from .protocol import EFFECTS

UNICAST_ADDRESS = vol.All(vol.Coerce(int), vol.Range(min=0x0001, max=0x7FFF))
KELVIN = vol.All(vol.Coerce(int), vol.Range(min=1800, max=20000))


def _mesh_key(value: object) -> str:
    if not isinstance(value, str):
        raise vol.Invalid("Put the key in quotes")
    key = value.strip().lower()
    if len(key) != 32 or set(key) - set("0123456789abcdef"):
        raise vol.Invalid("A key has 32 characters from 0-9 and a-f")
    return key


def _check_light(config: ConfigType) -> ConfigType:
    if config[CONF_MIN_KELVIN] >= config[CONF_MAX_KELVIN]:
        raise vol.Invalid("min_kelvin must be lower than max_kelvin")
    return config


def _check_addresses(config: ConfigType) -> ConfigType:
    addresses = [light[CONF_NODE_ADDRESS] for light in config[CONF_LIGHTS]]
    if len(addresses) != len(set(addresses)):
        raise vol.Invalid("Every light needs its own node_address")
    if config[CONF_SOURCE_ADDRESS] in addresses:
        raise vol.Invalid("source_address is already used by a light")
    return config


LIGHT_SCHEMA = vol.All(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_NODE_ADDRESS): UNICAST_ADDRESS,
        vol.Optional(CONF_MIN_KELVIN, default=2000): KELVIN,
        vol.Optional(CONF_MAX_KELVIN, default=10000): KELVIN,
        vol.Optional(CONF_COLOR, default=True): cv.boolean,
        vol.Optional(CONF_BATTERY, default=True): cv.boolean,
        vol.Optional(CONF_EFFECTS, default=list(EFFECTS)): vol.All(
            cv.ensure_list, [vol.In(EFFECTS)]
        ),
    },
    _check_light,
)

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.All(
            {
                vol.Required(CONF_NET_KEY): _mesh_key,
                vol.Required(CONF_APP_KEY): _mesh_key,
                vol.Optional(
                    CONF_SOURCE_ADDRESS, default=DEFAULT_SOURCE_ADDRESS
                ): UNICAST_ADDRESS,
                vol.Optional(CONF_INITIAL_SEQUENCE, default=1): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=MAX_SEQUENCE)
                ),
                vol.Required(CONF_LIGHTS): vol.All(
                    cv.ensure_list, vol.Length(min=1), [LIGHT_SCHEMA]
                ),
            },
            _check_addresses,
        )
    },
    extra=vol.ALLOW_EXTRA,
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the mesh from configuration.yaml."""
    if DOMAIN not in config:
        return True
    mesh_config = config[DOMAIN]
    lights = mesh_config[CONF_LIGHTS]
    network = MeshNetwork(
        bytes.fromhex(mesh_config[CONF_NET_KEY]),
        bytes.fromhex(mesh_config[CONF_APP_KEY]),
        mesh_config[CONF_SOURCE_ADDRESS],
    )
    hub = SidusMeshHub(
        hass,
        network,
        {light[CONF_NODE_ADDRESS]: light[CONF_NAME] for light in lights},
        mesh_config[CONF_INITIAL_SEQUENCE],
        {light[CONF_NODE_ADDRESS] for light in lights if light[CONF_BATTERY]},
    )
    await hub.async_load()
    hass.data[DOMAIN] = hub

    async def disconnect(_event: Event) -> None:
        await hub.async_disconnect()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, disconnect)
    discovery_info = {"network_id": network.network_id.hex(), "lights": lights}
    for platform in (
        Platform.LIGHT,
        Platform.NUMBER,
        Platform.SENSOR,
        Platform.BINARY_SENSOR,
    ):
        hass.async_create_task(
            async_load_platform(hass, platform, DOMAIN, discovery_info, config)
        )
    hass.async_create_background_task(hub.async_refresh(), f"{DOMAIN} first refresh")
    return True
