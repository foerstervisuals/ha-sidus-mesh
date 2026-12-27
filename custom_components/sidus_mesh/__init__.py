"""Control Aputure and amaran lights in a Sidus Bluetooth mesh through YAML."""

from __future__ import annotations

from functools import partial
from itertools import pairwise

import voluptuous as vol
from homeassistant.const import (
    CONF_LIGHTS,
    CONF_NAME,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.discovery import async_load_platform
from homeassistant.helpers.typing import ConfigType

from .card import async_register_card
from .const import (
    CONF_APP_KEY,
    CONF_BATTERY,
    CONF_COLOR,
    CONF_DMX,
    CONF_DMX_ADDRESS,
    CONF_EFFECTS,
    CONF_HOLD_PEAKS,
    CONF_INITIAL_SEQUENCE,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NET_KEY,
    CONF_NODE_ADDRESS,
    CONF_PIXEL_EFFECTS,
    CONF_SOURCE_ADDRESS,
    CONF_UNIVERSE,
    DEFAULT_SOURCE_ADDRESS,
    DOMAIN,
)
from .dmx import CHANNEL_COUNT, ArtNetReceiver, DmxFixture
from .effects import (
    BUILT_IN_EFFECTS,
    CustomEffects,
    async_register_effect_commands,
    create_effects,
    validate_pixel_effect,
)
from .hub import MAX_SEQUENCE, SidusMeshHub
from .mesh import MeshNetwork
from .pixel import PIXEL_EFFECTS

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

    dmx_addresses = sorted(
        light[CONF_DMX_ADDRESS]
        for light in config[CONF_LIGHTS]
        if CONF_DMX_ADDRESS in light
    )
    if dmx_addresses and CONF_DMX not in config:
        raise vol.Invalid("dmx_address needs the option dmx")
    for first, second in pairwise(dmx_addresses):
        if second - first < CHANNEL_COUNT:
            raise vol.Invalid(f"dmx_address {second} overlaps with {first}")
    return config


LIGHT_SCHEMA = vol.All(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_NODE_ADDRESS): UNICAST_ADDRESS,
        vol.Optional(CONF_DMX_ADDRESS): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=513 - CHANNEL_COUNT)
        ),
        vol.Optional(CONF_MIN_KELVIN, default=2000): KELVIN,
        vol.Optional(CONF_MAX_KELVIN, default=10000): KELVIN,
        vol.Optional(CONF_COLOR, default=True): cv.boolean,
        vol.Optional(CONF_BATTERY, default=True): cv.boolean,
        vol.Optional(CONF_EFFECTS, default=BUILT_IN_EFFECTS): vol.All(
            cv.ensure_list, [vol.In(BUILT_IN_EFFECTS)]
        ),
        vol.Optional(CONF_PIXEL_EFFECTS, default=[]): vol.All(
            cv.ensure_list, [validate_pixel_effect]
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
                vol.Optional(CONF_DMX): {
                    vol.Optional(CONF_UNIVERSE, default=0): vol.All(
                        vol.Coerce(int), vol.Range(min=0, max=0x7FFF)
                    ),
                    vol.Optional(CONF_HOLD_PEAKS, default=False): cv.boolean,
                },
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
    await async_register_card(hass)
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
        {
            light[CONF_NODE_ADDRESS]: PIXEL_EFFECTS
            | create_effects(light[CONF_PIXEL_EFFECTS])
            for light in lights
        },
    )
    await hub.async_load()
    hass.data[DOMAIN] = hub

    configured_names = {
        effect[CONF_NAME] for light in lights for effect in light[CONF_PIXEL_EFFECTS]
    }
    custom_effects = CustomEffects(hass, hub, configured_names)
    await custom_effects.async_load()
    async_register_effect_commands(hass, custom_effects)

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
    if CONF_DMX in mesh_config:
        await _async_start_dmx(hass, hub, mesh_config, network.network_id.hex())
    hass.async_create_background_task(hub.async_refresh(), f"{DOMAIN} first refresh")
    return True


async def _async_start_dmx(
    hass: HomeAssistant, hub: SidusMeshHub, config: ConfigType, network_id: str
) -> None:
    """Offer the lights as DMX fixtures."""
    fixtures = [
        DmxFixture(
            hass,
            light[CONF_DMX_ADDRESS],
            f"{network_id}_{light[CONF_NODE_ADDRESS]:04x}",
            partial(hub.list_dmx_effects, light[CONF_NODE_ADDRESS]),
            config[CONF_DMX][CONF_HOLD_PEAKS],
        )
        for light in config[CONF_LIGHTS]
        if CONF_DMX_ADDRESS in light
    ]
    receiver = ArtNetReceiver(hass, config[CONF_DMX][CONF_UNIVERSE], fixtures)
    await receiver.async_start()

    @callback
    def stop(_event: Event) -> None:
        receiver.stop()

    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, stop)
