"""Shared base of the battery entities."""

from __future__ import annotations

from homeassistant.const import CONF_NAME, EntityCategory
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_NODE_ADDRESS
from .hub import SidusMeshHub
from .protocol import BatteryReport


class SidusBatteryEntity(CoordinatorEntity[SidusMeshHub]):
    """Entity that shows a value of the battery report."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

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

    @property
    def _report(self) -> BatteryReport | None:
        return self.coordinator.battery_reports.get(self._node_address)

    @property
    def available(self) -> bool:
        """Return whether the light has reported its battery."""
        return self.coordinator.is_connected and self._report is not None
