"""Brightness limit and pixel speed of the Sidus Mesh lights."""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import replace

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import CONF_NAME, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_NODE_ADDRESS, DOMAIN
from .hub import SidusMeshHub
from .pixel import MAX_SPEED
from .protocol import (
    brightness_to_intensity,
    encode_change,
    encode_look,
    intensity_to_brightness,
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Create the settings of every light."""
    if discovery_info is None:
        return
    hub: SidusMeshHub = hass.data[DOMAIN]
    network_id = discovery_info["network_id"]
    for light_config in discovery_info["lights"]:
        async_add_entities(
            [
                SidusBrightnessLimit(
                    hub,
                    light_config,
                    network_id,
                    "brightness_limit",
                    "Maximale Helligkeit",
                ),
                SidusPixelSpeed(
                    hub, light_config, network_id, "pixel_speed", "Pixel-Tempo"
                ),
            ]
        )


class SidusSetting(CoordinatorEntity[SidusMeshHub], RestoreNumber):
    """A setting that is kept in Home Assistant and survives restarts."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.SLIDER
    _attr_native_step = 1

    def __init__(
        self,
        hub: SidusMeshHub,
        light_config: ConfigType,
        network_id: str,
        key: str,
        label: str,
    ) -> None:
        super().__init__(hub)
        self._node_address: int = light_config[CONF_NODE_ADDRESS]
        self._attr_name = f"{light_config[CONF_NAME]} {label}"
        self._attr_unique_id = f"{network_id}_{self._node_address:04x}_{key}"

    @abstractmethod
    @callback
    def _store_value(self, value: int) -> None:
        """Hand the value over to the hub."""

    async def async_added_to_hass(self) -> None:
        """Restore the value after a restart."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_number_data()
        if last_data and last_data.native_value is not None:
            self._store_value(int(last_data.native_value))

    @property
    def available(self) -> bool:
        """Return True, because the value can be changed without a connection."""
        return True


class SidusBrightnessLimit(SidusSetting):
    """Perceived brightness that counts as 100 % in Home Assistant."""

    _attr_icon = "mdi:brightness-percent"
    _attr_native_max_value = 100
    _attr_native_min_value = 10
    _attr_native_unit_of_measurement = PERCENTAGE

    @callback
    def _store_value(self, value: int) -> None:
        self.coordinator.set_brightness_limit(self._node_address, value)

    @property
    def native_value(self) -> int:
        """Return the limit in percent."""
        return self.coordinator.brightness_limits[self._node_address]

    async def async_set_native_value(self, value: float) -> None:
        """Change the limit and dim a lit light to the same relative brightness."""
        previous_maximum = self.coordinator.max_intensity(self._node_address)
        self._store_value(int(value))

        state = self.coordinator.data[self._node_address]
        if not self.coordinator.is_connected or not state.is_on or not state.intensity:
            return
        intensity = brightness_to_intensity(
            intensity_to_brightness(state.intensity, previous_maximum),
            self.coordinator.max_intensity(self._node_address),
        )
        target = replace(state, intensity=intensity)
        pixel_effects = self.coordinator.get_pixel_effects(self._node_address)
        await self.coordinator.async_send(
            self._node_address,
            encode_change(state, target, intensity, pixel_effects),
            target,
        )


class SidusPixelSpeed(SidusSetting):
    """Speed of the pixel effects."""

    _attr_icon = "mdi:speedometer"
    _attr_native_max_value = MAX_SPEED
    _attr_native_min_value = 1
    _attr_native_unit_of_measurement = "cm/s"

    @callback
    def _store_value(self, value: int) -> None:
        self.coordinator.set_pixel_speed(self._node_address, value)

    @property
    def native_value(self) -> int:
        """Return the speed."""
        return self.coordinator.pixel_speeds[self._node_address]

    async def async_set_native_value(self, value: float) -> None:
        """Change the speed and restart a running pixel effect with it."""
        self._store_value(int(value))

        state = self.coordinator.data[self._node_address]
        pixel_effects = self.coordinator.get_pixel_effects(self._node_address)
        if (
            not self.coordinator.is_connected
            or not state.is_on
            or state.effect not in pixel_effects
        ):
            return
        intensity = state.intensity or self.coordinator.max_intensity(
            self._node_address
        )
        await self.coordinator.async_send(
            self._node_address,
            encode_look(state, intensity, pixel_effects),
            state,
        )
