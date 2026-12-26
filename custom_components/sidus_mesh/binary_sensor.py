"""External power sensors of the Sidus Mesh integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    """Create the external power sensors of all battery-powered lights."""
    if discovery_info is None:
        return
    hub: SidusMeshHub = hass.data[DOMAIN]
    async_add_entities(
        SidusExternalPower(
            hub,
            light_config,
            discovery_info["network_id"],
            "external_power",
            "Netzteil",
        )
        for light_config in discovery_info["lights"]
        if light_config[CONF_BATTERY]
    )


class SidusExternalPower(SidusBatteryEntity, BinarySensorEntity):
    """Shows whether a power supply is connected."""

    _attr_device_class = BinarySensorDeviceClass.PLUG

    @property
    def is_on(self) -> bool | None:
        """Return whether external power is present."""
        return self._report.has_external_power if self._report else None
