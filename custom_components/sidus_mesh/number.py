"""Brightness limit of the Sidus Mesh lights."""

from __future__ import annotations

from dataclasses import replace

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.const import CONF_NAME, PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_NODE_ADDRESS, DOMAIN
from .hub import SidusMeshHub
from .protocol import (
    brightness_to_intensity,
    encode_change,
    intensity_to_brightness,
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Create a brightness limit for every light."""
    if discovery_info is None:
        return
    hub: SidusMeshHub = hass.data[DOMAIN]
    async_add_entities(
        SidusBrightnessLimit(hub, light_config, discovery_info["network_id"])
        for light_config in discovery_info["lights"]
    )


class SidusBrightnessLimit(CoordinatorEntity[SidusMeshHub], RestoreNumber):
    """Perceived brightness that counts as 100 % in Home Assistant."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:brightness-percent"
    _attr_mode = NumberMode.SLIDER
    _attr_native_max_value = 100
    _attr_native_min_value = 10
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(
        self, hub: SidusMeshHub, light_config: ConfigType, network_id: str
    ) -> None:
        super().__init__(hub)
        self._node_address: int = light_config[CONF_NODE_ADDRESS]
        self._attr_name = f"{light_config[CONF_NAME]} Maximale Helligkeit"
        self._attr_unique_id = f"{network_id}_{self._node_address:04x}_brightness_limit"

    async def async_added_to_hass(self) -> None:
        """Restore the limit after a restart."""
        await super().async_added_to_hass()
        last_data = await self.async_get_last_number_data()
        if last_data and last_data.native_value is not None:
            self.coordinator.set_brightness_limit(
                self._node_address, int(last_data.native_value)
            )

    @property
    def available(self) -> bool:
        """Return True, because the limit can be changed without a connection."""
        return True

    @property
    def native_value(self) -> int:
        """Return the limit in percent."""
        return self.coordinator.brightness_limits[self._node_address]

    async def async_set_native_value(self, value: float) -> None:
        """Change the limit and dim a lit light to the same relative brightness."""
        previous_maximum = self.coordinator.max_intensity(self._node_address)
        self.coordinator.set_brightness_limit(self._node_address, int(value))

        state = self.coordinator.data[self._node_address]
        if not self.coordinator.is_connected or not state.is_on or not state.intensity:
            return
        intensity = brightness_to_intensity(
            intensity_to_brightness(state.intensity, previous_maximum),
            self.coordinator.max_intensity(self._node_address),
        )
        await self.coordinator.async_send(
            self._node_address,
            encode_change(
                state,
                replace(state, intensity=intensity),
                intensity,
                self.coordinator.pixel_effects[self._node_address],
            ),
            replace(state, intensity=intensity),
        )
