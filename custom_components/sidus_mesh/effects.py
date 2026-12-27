"""Own pixel effects: their configuration, storage and dashboard commands."""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.light import EFFECT_OFF
from homeassistant.const import CONF_MODE, CONF_NAME, CONF_TYPE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_ANIMATION,
    CONF_BACKGROUND,
    CONF_BACKGROUND_BRIGHTNESS,
    CONF_COLORS,
    CONF_DIRECTION,
    CONF_DURATION,
    CONF_FREQUENCY,
    CONF_LENGTH,
    CONF_MIN_BRIGHTNESS,
    CONF_PAUSE,
    CONF_PIXELS,
    CONF_SPEED,
    CONF_TRANSITION,
    DOMAIN,
)
from .hub import PREVIEW_EFFECT, SidusMeshHub
from .pattern import (
    ANIMATIONS,
    PIXEL_COUNT,
    AnyPixelEffect,
    PixelAnimation,
    PixelPattern,
)
from .pixel import (
    DEFAULT_DURATION,
    DIRECTIONS,
    LENGTHS,
    MAX_SPEED,
    PIXEL_EFFECT_TYPES,
    PIXEL_EFFECTS,
    TRANSITIONS,
    create_pixel_effect,
    is_double_chase,
)
from .protocol import EFFECTS

_LOGGER = logging.getLogger(__name__)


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


def create_effects(configs: Iterable[ConfigType]) -> dict[str, AnyPixelEffect]:
    """Create the pixel effects of validated configurations."""
    return {config[CONF_NAME]: _create_effect(config) for config in configs}


def _create_effect(config: ConfigType) -> AnyPixelEffect:
    if config[CONF_TYPE] == PATTERN_TYPE:
        return _create_pattern(config)
    return create_pixel_effect(
        config[CONF_TYPE],
        config[CONF_COLORS],
        config.get(CONF_BACKGROUND),
        config[CONF_BACKGROUND_BRIGHTNESS],
        config.get(CONF_SPEED),
        config[CONF_DIRECTION],
        config.get(CONF_LENGTH, "medium"),
        config.get(CONF_DURATION, DEFAULT_DURATION),
        config.get(CONF_TRANSITION, "step"),
    )


def _create_pattern(config: ConfigType) -> PixelPattern:
    animation = None
    if settings := config.get(CONF_ANIMATION):
        animation = PixelAnimation(
            settings[CONF_MODE],
            tuple(settings[CONF_DURATION]),
            tuple(settings[CONF_PAUSE]),
            tuple(settings[CONF_FREQUENCY]),
            settings[CONF_MIN_BRIGHTNESS],
        )
    pixels = tuple(tuple(color) for color in config[CONF_PIXELS])
    return PixelPattern(pixels, animation)


PATTERN_TYPE = "pixels"
BUILT_IN_EFFECTS = [*EFFECTS, *PIXEL_EFFECTS]

HUE_SATURATION = vol.ExactSequence(
    (
        vol.All(vol.Coerce(float), vol.Range(min=0, max=360)),
        vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
    )
)

MOVING_EFFECT_SCHEMA = vol.All(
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


def _number_range(minimum: int, maximum: int) -> vol.All:
    """Validate a lower and an upper limit; every pixel picks a value between."""
    number = vol.All(vol.Coerce(int), vol.Range(min=minimum, max=maximum))
    return vol.All(vol.ExactSequence((number, number)), _check_order)


def _check_order(limits: list[int]) -> list[int]:
    if limits[0] > limits[1]:
        raise vol.Invalid("The first value must not be higher than the second")
    return limits


ANIMATION_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_MODE): vol.In(ANIMATIONS),
        vol.Optional(CONF_DURATION, default=[10, 20]): _number_range(1, 30),
        vol.Optional(CONF_PAUSE, default=[1, 3]): _number_range(1, 30),
        vol.Optional(CONF_FREQUENCY, default=[1, 2]): _number_range(1, 10),
        vol.Optional(CONF_MIN_BRIGHTNESS, default=0): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=100)
        ),
    }
)

PATTERN_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME): cv.string,
        vol.Required(CONF_TYPE): PATTERN_TYPE,
        vol.Required(CONF_PIXELS): vol.All(
            [
                vol.ExactSequence(
                    (
                        vol.All(vol.Coerce(float), vol.Range(min=0, max=360)),
                        vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                        vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                    )
                )
            ],
            vol.Length(min=PIXEL_COUNT, max=PIXEL_COUNT),
        ),
        vol.Optional(CONF_ANIMATION): ANIMATION_SCHEMA,
    }
)


def validate_pixel_effect(config: ConfigType) -> ConfigType:
    """Validate a moving effect or a free pixel pattern."""
    is_pattern = isinstance(config, dict) and config.get(CONF_TYPE) == PATTERN_TYPE
    return vol.Schema(PATTERN_SCHEMA if is_pattern else MOVING_EFFECT_SCHEMA)(config)


class CustomEffects:
    """Pixel effects that were created in the dashboard, shared by all lights."""

    def __init__(
        self, hass: HomeAssistant, hub: SidusMeshHub, configured_names: set[str]
    ) -> None:
        self._store: Store[list[ConfigType]] = Store(hass, 1, f"{DOMAIN}.effects")
        self._hub = hub
        self._reserved_names = {
            *BUILT_IN_EFFECTS,
            *configured_names,
            EFFECT_OFF,
            PREVIEW_EFFECT,
        }

    async def async_load(self) -> None:
        """Load the saved effects and skip those that are no longer valid."""
        configs = {}
        for config in await self._store.async_load() or []:
            try:
                effect = self._validate(config)
            except vol.Invalid as err:
                _LOGGER.warning("Skipping the saved effect %s: %s", config, err)
                continue
            configs[effect[CONF_NAME]] = effect
        self._activate(configs)

    async def async_save(self, config: ConfigType, previous_name: str | None) -> None:
        """Save a new effect or replace the one with the previous name."""
        effect = self._validate(config)
        name = effect[CONF_NAME]
        configs = self._hub.custom_effect_configs
        if name != previous_name and name in configs:
            raise vol.Invalid(f"{name} already exists")
        await self._async_store(
            {
                name if key == previous_name else key: value
                for key, value in configs.items()
            }
            | {name: effect}
        )

    async def async_delete(self, name: str) -> None:
        """Delete a saved effect."""
        configs = self._hub.custom_effect_configs
        await self._async_store(
            {key: value for key, value in configs.items() if key != name}
        )

    @callback
    def set_preview(self, config: ConfigType) -> None:
        """Offer an unsaved effect under the preview name."""
        effect = validate_pixel_effect(config | {CONF_NAME: PREVIEW_EFFECT})
        self._hub.set_preview_effect(create_effects([effect])[PREVIEW_EFFECT])

    def _validate(self, config: ConfigType) -> ConfigType:
        effect = validate_pixel_effect(config)
        name = effect[CONF_NAME].strip()
        if not name:
            raise vol.Invalid("The effect needs a name")
        if name in self._reserved_names:
            raise vol.Invalid(f"{name} is already used")
        return effect | {CONF_NAME: name}

    async def _async_store(self, configs: dict[str, ConfigType]) -> None:
        await self._store.async_save(list(configs.values()))
        self._activate(configs)

    @callback
    def _activate(self, configs: dict[str, ConfigType]) -> None:
        self._hub.set_custom_effects(configs, create_effects(configs.values()))


@callback
def async_register_effect_commands(hass: HomeAssistant, effects: CustomEffects) -> None:
    """Register the commands of the effect editor."""

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/effect/preview",
            vol.Required("effect"): dict,
        }
    )
    @websocket_api.require_admin
    @callback
    def preview(
        _hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        message: dict[str, Any],
    ) -> None:
        try:
            effects.set_preview(message["effect"])
        except vol.Invalid as err:
            connection.send_error(message["id"], "invalid_effect", str(err))
            return
        connection.send_result(message["id"], {"effect": PREVIEW_EFFECT})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/effect/save",
            vol.Required("effect"): dict,
            vol.Optional("previous_name"): str,
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def save(
        _hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        message: dict[str, Any],
    ) -> None:
        try:
            await effects.async_save(message["effect"], message.get("previous_name"))
        except vol.Invalid as err:
            connection.send_error(message["id"], "invalid_effect", str(err))
            return
        connection.send_result(message["id"])

    @websocket_api.websocket_command(
        {
            vol.Required("type"): f"{DOMAIN}/effect/delete",
            vol.Required("name"): str,
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def delete(
        _hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        message: dict[str, Any],
    ) -> None:
        await effects.async_delete(message["name"])
        connection.send_result(message["id"])

    for command in (preview, save, delete):
        websocket_api.async_register_command(hass, command)
