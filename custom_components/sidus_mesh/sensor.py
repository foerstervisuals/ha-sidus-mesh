"""Battery sensors of the Sidus Mesh integration."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import CONF_BATTERY, DOMAIN
from .entity import SidusBatteryEntity
from .hub import SidusMeshHub


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Create the battery sensors of all battery-powered lights."""
    if discovery_info is None:
        return
    hub: SidusMeshHub = hass.data[DOMAIN]
    network_id = discovery_info["network_id"]
    for light_config in discovery_info["lights"]:
        if light_config[CONF_BATTERY]:
            async_add_entities(
                [
                    SidusBatteryLevel(hub, light_config, network_id, "battery", "Akku"),
                    SidusBatteryRuntime(
                        hub, light_config, network_id, "runtime", "Restlaufzeit"
                    ),
                ]
            )


class SidusBatteryLevel(SidusBatteryEntity, SensorEntity):
    """Battery level in percent."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        """Return the battery level."""
        return self._report.percentage if self._report else None


class SidusBatteryRuntime(SidusBatteryEntity, SensorEntity):
    """Remaining battery runtime reported by the light."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> int | None:
        """Return the remaining minutes."""
        return self._report.runtime_minutes if self._report else None
