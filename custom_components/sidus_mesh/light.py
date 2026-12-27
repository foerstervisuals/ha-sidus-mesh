"""Light entities of the Sidus Mesh integration."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    EFFECT_OFF,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_DMX_EFFECTS,
    ATTR_EDITABLE_EFFECTS,
    CONF_COLOR,
    CONF_DMX_ADDRESS,
    CONF_EFFECTS,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NODE_ADDRESS,
    CONF_PIXEL_EFFECTS,
    DOMAIN,
)
from .dmx import effect_values
from .hub import SidusMeshHub
from .pattern import AnyPixelEffect
from .protocol import (
    LightState,
    brightness_to_intensity,
    encode_change,
    encode_effect_stop,
    encode_power,
    intensity_to_brightness,
)

PARALLEL_UPDATES = 0
DEFAULT_KELVIN = 5600


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Create the lights configured below sidus_mesh."""
    if discovery_info is None:
        return
    hub: SidusMeshHub = hass.data[DOMAIN]
    async_add_entities(
        SidusLight(hub, light_config, discovery_info["network_id"])
        for light_config in discovery_info["lights"]
    )


class SidusLight(CoordinatorEntity[SidusMeshHub], LightEntity):
    """A light in the Sidus mesh."""

    _unrecorded_attributes = frozenset(
        {CONF_PIXEL_EFFECTS, ATTR_EDITABLE_EFFECTS, ATTR_DMX_EFFECTS}
    )

    def __init__(self, hub: SidusMeshHub, config: ConfigType, network_id: str) -> None:
        super().__init__(hub)
        self._node_address: int = config[CONF_NODE_ADDRESS]
        self._attr_name = config[CONF_NAME]
        self._attr_unique_id = f"{network_id}_{self._node_address:04x}"
        self._attr_min_color_temp_kelvin = config[CONF_MIN_KELVIN]
        self._attr_max_color_temp_kelvin = config[CONF_MAX_KELVIN]
        self._attr_supported_color_modes = {ColorMode.COLOR_TEMP}
        if config[CONF_COLOR]:
            self._attr_supported_color_modes.add(ColorMode.HS)
        self._dmx_address: int | None = config.get(CONF_DMX_ADDRESS)
        self._effect_configs: list[ConfigType] = config[CONF_PIXEL_EFFECTS]
        self._configured_effects: list[str] = []
        if config[CONF_EFFECTS] or config[CONF_PIXEL_EFFECTS]:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._configured_effects = [
                EFFECT_OFF,
                *config[CONF_EFFECTS],
                *(effect[CONF_NAME] for effect in config[CONF_PIXEL_EFFECTS]),
            ]

    @property
    def _state(self) -> LightState:
        return self.coordinator.data[self._node_address]

    @property
    def _pixel_effects(self) -> dict[str, AnyPixelEffect]:
        return self.coordinator.get_pixel_effects(self._node_address)

    @property
    def effect_list(self) -> list[str] | None:
        """Return the configured effects and those created in the dashboard."""
        if not self._configured_effects:
            return None
        return [*self._configured_effects, *self.coordinator.custom_effect_configs]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the settings of the own effects for the dashboard card."""
        custom_effects = self.coordinator.custom_effect_configs
        attributes: dict[str, Any] = {
            CONF_PIXEL_EFFECTS: {
                effect[CONF_NAME]: effect
                for effect in (*self._effect_configs, *custom_effects.values())
            },
            ATTR_EDITABLE_EFFECTS: list(custom_effects),
        }
        if self._dmx_address:
            effects = self.coordinator.list_dmx_effects(self._node_address)
            attributes[CONF_DMX_ADDRESS] = self._dmx_address
            attributes[ATTR_DMX_EFFECTS] = effect_values(effects)
        return attributes

    @property
    def _max_intensity(self) -> int:
        return self.coordinator.max_intensity(self._node_address)

    @property
    def available(self) -> bool:
        """Return whether commands can reach the mesh."""
        return self.coordinator.is_available

    @property
    def is_on(self) -> bool | None:
        """Return the power state."""
        return self._state.is_on

    @property
    def brightness(self) -> int | None:
        """Return the brightness from 0 to 255."""
        if self._state.intensity is None:
            return None
        return intensity_to_brightness(self._state.intensity, self._max_intensity)

    @property
    def color_mode(self) -> ColorMode:
        """Return the active color mode."""
        if self._state.hue is not None and ColorMode.HS in self.supported_color_modes:
            return ColorMode.HS
        return ColorMode.COLOR_TEMP

    @property
    def color_temp_kelvin(self) -> int | None:
        """Return the color temperature."""
        return self._state.kelvin

    @property
    def hs_color(self) -> tuple[float, float] | None:
        """Return hue and saturation."""
        if self._state.hue is None or self._state.saturation is None:
            return None
        return self._state.hue, self._state.saturation

    @property
    def effect(self) -> str | None:
        """Return the running effect."""
        if not self.effect_list:
            return None
        return self._state.effect or EFFECT_OFF

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the light on and apply the requested values."""
        target = self._target_state(kwargs)
        messages = [] if self._state.is_on else [encode_power(True)]
        is_effect_ending = self._state.effect and target.effect is None
        if is_effect_ending and self._state.effect in self._pixel_effects:
            # White or a color ends a pixel effect, so one of them must be sent.
            if target.kelvin is None and target.hue is None:
                target = replace(target, kelvin=DEFAULT_KELVIN)
        elif is_effect_ending and self._state.is_on:
            messages.append(encode_effect_stop(self._state.effect))
        messages.extend(self._encode_look(target))
        await self.coordinator.async_send(self._node_address, messages, target)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the light off."""
        await self.coordinator.async_send(
            self._node_address,
            [encode_power(False)],
            replace(self._state, is_on=False),
        )

    def _target_state(self, attributes: dict[str, Any]) -> LightState:
        target = replace(self._state, is_on=True)
        if ATTR_BRIGHTNESS in attributes:
            intensity = brightness_to_intensity(
                attributes[ATTR_BRIGHTNESS], self._max_intensity
            )
            target = replace(target, intensity=intensity)
        if ATTR_COLOR_TEMP_KELVIN in attributes:
            target = replace(
                target,
                kelvin=attributes[ATTR_COLOR_TEMP_KELVIN],
                hue=None,
                saturation=None,
                effect=None,
            )
        elif ATTR_HS_COLOR in attributes:
            hue, saturation = attributes[ATTR_HS_COLOR]
            target = replace(
                target,
                kelvin=None,
                hue=round(hue),
                saturation=round(saturation),
                effect=None,
            )
        elif ATTR_EFFECT in attributes:
            effect = attributes[ATTR_EFFECT]
            target = replace(target, effect=None if effect == EFFECT_OFF else effect)

        is_look_requested = attributes.keys() & {
            ATTR_COLOR_TEMP_KELVIN,
            ATTR_HS_COLOR,
            ATTR_EFFECT,
        }
        if is_look_requested and not target.intensity:
            target = replace(target, intensity=self._max_intensity)
        if target.intensity is not None:
            target = replace(
                target, intensity=min(target.intensity, self._max_intensity)
            )
        return target

    def _encode_look(self, target: LightState) -> list[bytes]:
        return encode_change(
            self._state,
            target,
            target.intensity or self._max_intensity,
            self._pixel_effects,
        )
