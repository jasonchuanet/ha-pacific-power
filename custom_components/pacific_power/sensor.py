"""Support for Pacific Power sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PacificPowerCoordinator
from .pacific_power import Forecast


@dataclass
class PacificPowerEntityDescriptionMixin:
    """Mixin values for required keys."""

    value_fn: Callable[[Forecast], StateType]


@dataclass
class PacificPowerEntityDescription(
    SensorEntityDescription, PacificPowerEntityDescriptionMixin
):
    """Class describing Pacific Power sensors entities."""


# suggested_display_precision=0 for all sensors since
# Pacific Power provides 0 decimal points for all these.
# (for the statistics in the energy dashboard Pacific Power does provide decimal points)
ELEC_SENSORS: tuple[PacificPowerEntityDescription, ...] = (
    PacificPowerEntityDescription(
        key="elec_forecasted_cost",
        name="Current bill forecasted cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value_fn=lambda data: data.forecasted_cost,
    ),
    PacificPowerEntityDescription(
        key="elec_forecasted_cost_low",
        name="Current bill forecasted cost low",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value_fn=lambda data: data.forecasted_cost_low,
    ),
    PacificPowerEntityDescription(
        key="elec_forecasted_cost_high",
        name="Current bill forecasted cost high",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=0,
        value_fn=lambda data: data.forecasted_cost_high,
    ),
    PacificPowerEntityDescription(
        key="elec_current_bill_energy_consumption",
        name="Current bill energy consumption",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda data: data.energy_consumption,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up the Pacific Power sensor."""

    coordinator: PacificPowerCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[PacificPowerSensor] = []
    forecasts = coordinator.data.values()
    for forecast in forecasts:
        device_id = f"pacific_power_{forecast.account.utility_account_id}"
        device = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=f"Electric account {forecast.account.utility_account_id}",
            manufacturer="Pacific Power",
            model="Pacific Power",
            entry_type=DeviceEntryType.SERVICE,
        )
        sensors: tuple[PacificPowerEntityDescription, ...] = ELEC_SENSORS
        for sensor in sensors:
            entities.append(
                PacificPowerSensor(
                    coordinator,
                    sensor,
                    forecast.account.utility_account_id,
                    device,
                    device_id,
                )
            )

    async_add_entities(entities)


class PacificPowerSensor(CoordinatorEntity[PacificPowerCoordinator], SensorEntity):
    """Representation of a Pacific Power sensor."""

    entity_description: PacificPowerEntityDescription

    def __init__(
        self,
        coordinator: PacificPowerCoordinator,
        description: PacificPowerEntityDescription,
        utility_account_id: str,
        device: DeviceInfo,
        device_id: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{device_id}_{description.key}"
        self._attr_device_info = device
        self.utility_account_id = utility_account_id

    @property
    def native_value(self) -> StateType:
        """Return the state."""
        if self.coordinator.data is not None:
            return self.entity_description.value_fn(
                self.coordinator.data[self.utility_account_id]
            )
        return None
