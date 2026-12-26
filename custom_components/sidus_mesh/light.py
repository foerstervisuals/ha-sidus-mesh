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
    CONF_COLOR,
    CONF_EFFECTS,
    CONF_MAX_KELVIN,
    CONF_MIN_KELVIN,
    CONF_NODE_ADDRESS,
    DOMAIN,
)
from .hub import SidusMeshHub
from .protocol import (
    MAX_INTENSITY,
    LightState,
    encode_brightness,
    encode_color_temperature,
    encode_effect,
    encode_effect_stop,
    encode_hue_saturation,
    encode_power,
)

PARALLEL_UPDATES = 0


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
        if config[CONF_EFFECTS]:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = [EFFECT_OFF, *config[CONF_EFFECTS]]

    @property
    def _state(self) -> LightState:
        return self.coordinator.data[self._node_address]

    @property
    def available(self) -> bool:
        """Return whether commands can reach the mesh."""
        return self.coordinator.is_connected

    @property
    def is_on(self) -> bool | None:
        """Return the power state."""
        return self._state.is_on

    @property
    def brightness(self) -> int | None:
        """Return the brightness from 0 to 255."""
        if self._state.intensity is None:
            return None
        return round(self._state.intensity * 255 / MAX_INTENSITY)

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
        if self._state.effect and target.effect is None and self._state.is_on:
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
            # At least 1, because an intensity of 0 leaves the light dark but on.
            intensity = round(attributes[ATTR_BRIGHTNESS] * MAX_INTENSITY / 255)
            target = replace(target, intensity=max(1, intensity))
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
            target = replace(target, intensity=MAX_INTENSITY)
        return target

    def _encode_look(self, target: LightState) -> list[bytes]:
        if replace(self._state, is_on=True) == target:
            return []
        intensity = target.intensity or MAX_INTENSITY
        if target.effect:
            return encode_effect(target.effect, intensity)
        if target.hue is not None and target.saturation is not None:
            return [encode_hue_saturation(target.hue, target.saturation, intensity)]
        if target.kelvin is not None:
            return [
                encode_color_temperature(target.kelvin, intensity, target.green_magenta)
            ]
        return [encode_brightness(intensity)]
