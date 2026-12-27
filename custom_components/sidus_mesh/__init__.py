"""Control Aputure and amaran lights in a Sidus Bluetooth mesh through YAML."""

from __future__ import annotations

from homeassistant.const import (
    CONF_TYPE,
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

from .card import async_register_card
from .const import (
    CONF_APP_KEY,
    CONF_BACKGROUND,
    CONF_BACKGROUND_BRIGHTNESS,
    CONF_BATTERY,
    CONF_COLOR,
    CONF_COLORS,
    CONF_DIRECTION,
    CONF_DURATION,
    CONF_EFFECTS,
    CONF_INITIAL_SEQUENCE,
    CONF_LENGTH,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NET_KEY,
    CONF_NODE_ADDRESS,
    CONF_PIXEL_EFFECTS,
    CONF_SOURCE_ADDRESS,
    CONF_SPEED,
    CONF_TRANSITION,
    DEFAULT_SOURCE_ADDRESS,
    DOMAIN,
)
from .hub import MAX_SEQUENCE, SidusMeshHub
from .mesh import MeshNetwork
from .pixel import (
    DEFAULT_DURATION,
    DIRECTIONS,
    LENGTHS,
    MAX_SPEED,
    PIXEL_EFFECT_TYPES,
    PIXEL_EFFECTS,
    TRANSITIONS,
    PixelEffect,
    create_pixel_effect,
    is_double_chase,
)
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


def _check_pixel_effect(config: ConfigType) -> ConfigType:
    effect_type = PIXEL_EFFECT_TYPES[config[CONF_TYPE]]
    color_count = len(config[CONF_COLORS])
    if color_count not in effect_type.color_counts:
        color_counts = " or ".join(map(str, effect_type.color_counts))
        raise vol.Invalid(f"{config[CONF_TYPE]} needs {color_counts} colors")
    if CONF_LENGTH in config and not effect_type.is_chase:
        raise vol.Invalid(f"{config[CONF_TYPE]} has no length")
    if config.get(CONF_LENGTH) == "long" and is_double_chase(
        config[CONF_TYPE], color_count
    ):
        raise vol.Invalid(f"{config[CONF_TYPE]} with 2 colors cannot be long")
    if CONF_BACKGROUND in config and not effect_type.is_chase:
        raise vol.Invalid(f"{config[CONF_TYPE]} has no background")
    if config[CONF_DIRECTION] not in effect_type.directions:
        raise vol.Invalid(
            f"{config[CONF_TYPE]} only supports {', '.join(effect_type.directions)}"
        )
    if CONF_SPEED in config and not effect_type.has_speed:
        raise vol.Invalid(f"{config[CONF_TYPE]} has no adjustable speed")
    if config[CONF_TYPE] != "color_cycle":
        for option in (CONF_DURATION, CONF_TRANSITION):
            if option in config:
                raise vol.Invalid(f"{config[CONF_TYPE]} has no {option}")
    if config[CONF_NAME] in BUILT_IN_EFFECTS:
        raise vol.Invalid(f"{config[CONF_NAME]} is the name of a built-in effect")
    return config


def _create_pixel_effects(light: ConfigType) -> dict[str, PixelEffect]:
    return PIXEL_EFFECTS | {
        effect[CONF_NAME]: create_pixel_effect(
            effect[CONF_TYPE],
            effect[CONF_COLORS],
            effect.get(CONF_BACKGROUND),
            effect[CONF_BACKGROUND_BRIGHTNESS],
            effect.get(CONF_SPEED),
            effect[CONF_DIRECTION],
            effect.get(CONF_LENGTH, "medium"),
            effect.get(CONF_DURATION, DEFAULT_DURATION),
            effect.get(CONF_TRANSITION, "step"),
        )
        for effect in light[CONF_PIXEL_EFFECTS]
    }


BUILT_IN_EFFECTS = [*EFFECTS, *PIXEL_EFFECTS]

HUE_SATURATION = vol.ExactSequence(
    (
        vol.All(vol.Coerce(float), vol.Range(min=0, max=360)),
        vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    )
)

PIXEL_EFFECT_SCHEMA = vol.All(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_TYPE): vol.In(PIXEL_EFFECT_TYPES),
        vol.Optional(CONF_COLORS, default=[]): [HUE_SATURATION],
        vol.Optional(CONF_BACKGROUND): HUE_SATURATION,
        vol.Optional(CONF_BACKGROUND_BRIGHTNESS, default=100): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_DIRECTION, default="right"): vol.In(DIRECTIONS),
        vol.Optional(CONF_LENGTH): vol.In(LENGTHS),
        vol.Optional(CONF_DURATION): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=10)
        ),
        vol.Optional(CONF_TRANSITION): vol.In(TRANSITIONS),
        vol.Optional(CONF_SPEED): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=MAX_SPEED)
        ),
    },
    _check_pixel_effect,
)

LIGHT_SCHEMA = vol.All(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_NODE_ADDRESS): UNICAST_ADDRESS,
        vol.Optional(CONF_MIN_KELVIN, default=2000): KELVIN,
        vol.Optional(CONF_MAX_KELVIN, default=10000): KELVIN,
        vol.Optional(CONF_COLOR, default=True): cv.boolean,
        vol.Optional(CONF_BATTERY, default=True): cv.boolean,
        vol.Optional(CONF_EFFECTS, default=BUILT_IN_EFFECTS): vol.All(
            cv.ensure_list, [vol.In(BUILT_IN_EFFECTS)]
        ),
        vol.Optional(CONF_PIXEL_EFFECTS, default=[]): vol.All(
            cv.ensure_list, [PIXEL_EFFECT_SCHEMA]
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
        {light[CONF_NODE_ADDRESS]: _create_pixel_effects(light) for light in lights},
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
