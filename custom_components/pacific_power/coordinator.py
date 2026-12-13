"""Coordinator to handle Pacific Power connections."""

import logging
from datetime import UTC, datetime, timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    StatisticsRow,
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, UnitOfEnergy
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .pacific_power import (
    AggregateType,
    CostRead,
    Forecast,
    InvalidAuth,
    PacificPower,
)

_LOGGER = logging.getLogger(__name__)


class PacificPowerCoordinator(DataUpdateCoordinator[dict[str, Forecast]]):
    """Handle fetching Pacific Power data, updating sensors and inserting statistics."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the data handler."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name="Pacific Power",
            # Data is updated daily on Pacific Power.
            # Refresh every 12h to be at most 12h behind.
            update_interval=timedelta(hours=12),
        )
        self.api = PacificPower(
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        )

        @callback
        def _dummy_listener() -> None:
            pass

        # Keep polling even when the account has no forecast sensors.
        entry.async_on_unload(self.async_add_listener(_dummy_listener, context=DOMAIN))

    async def _async_update_data(
        self,
    ) -> dict[str, Forecast]:
        """Fetch data from API endpoint."""
        try:
            # Login expires after a few minutes.
            # Given the infrequent updating (every 12h)
            # assume previous session has expired and re-login.
            await self.hass.async_add_executor_job(self.api.login)
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed from err
        else:
            forecasts: list[Forecast] = await self.hass.async_add_executor_job(
                self.api.get_forecast
            )
            _LOGGER.debug("Updating sensor data with: %s", forecasts)
            # Because Pacific Power provides historical usage/cost with a delay of a couple of days
            # we need to insert data into statistics.
            await self._insert_statistics()
        finally:
            await self.hass.async_add_executor_job(self.api.end_session)
        return {forecast.account.utility_account_id: forecast for forecast in forecasts}

    async def _insert_statistics(self) -> None:
        """Insert Pacific Power statistics."""
        account = await self.hass.async_add_executor_job(self.api.get_account)
        id_prefix = f"elec_{account.utility_account_id}"
        cost_statistic_id = f"{DOMAIN}:{id_prefix}_energy_cost".replace("-", "_")
        consumption_statistic_id = f"{DOMAIN}:{id_prefix}_energy_consumption".replace(
            "-", "_"
        )
        _LOGGER.debug(
            "Updating Statistics for %s and %s",
            cost_statistic_id,
            consumption_statistic_id,
        )

        recorder = get_instance(self.hass)
        # The series can be created or purged independently. An older usage
        # row is still a valid cumulative baseline, even outside the replay window.
        saved_usage = await recorder.async_add_executor_job(
            get_last_statistics,
            self.hass,
            7 * 24 + 1,
            consumption_statistic_id,
            True,
            {"sum", "state"},
        )
        saved_cost = await recorder.async_add_executor_job(
            get_last_statistics, self.hass, 1, cost_statistic_id, True, {"sum"}
        )
        usage_rows = saved_usage.get(consumption_statistic_id, [])
        cost_rows = saved_cost.get(cost_statistic_id, [])

        # Hourly usage has no price. Keep daily (or older monthly) charges
        # independent rather than replacing them with synthetic zeroes.
        monthly = []
        if not usage_rows or not cost_rows:
            monthly = await self.hass.async_add_executor_job(
                self.api.get_cost_reads, AggregateType.MONTH
            )
        months = 24
        if usage_rows and cost_rows:
            last_charge = datetime.fromtimestamp(cost_rows[0]["start"], UTC)
            months = min(24, max(1, (datetime.now(UTC) - last_charge).days // 31 + 1))
        daily = await self.hass.async_add_executor_job(
            self.api.get_cost_reads, AggregateType.DAY, months
        )
        days = 60
        if usage_rows:
            latest = max(row["start"] for row in usage_rows)
            age = datetime.now(UTC) - datetime.fromtimestamp(latest, UTC)
            # Keep the usual seven-day correction window. If polling stopped,
            # request enough additional dates to bridge the outage (up to 60).
            days = min(60, max(7, age.days + 2))
        hourly = await self.hass.async_add_executor_job(
            self.api.get_cost_reads, AggregateType.HOUR, days
        )

        usage = hourly
        if not usage_rows:
            usage = _before(monthly, daily + hourly) + _before(daily, hourly) + hourly
        elif hourly and min(r.start_time.timestamp() for r in hourly) > latest + 3600:
            _LOGGER.warning("Hourly usage unavailable for part of the Recorder gap")

        consumption_statistics = _usage_statistics(usage, usage_rows)
        costs = [r for r in daily if r.provided_cost is not None]
        costs = _before(monthly, costs) + costs
        cost_statistics = _cost_statistics(costs, cost_rows)

        name_prefix = f"Pacific Power elec {account.utility_account_id}"
        cost_metadata = StatisticMetaData(
            has_mean=False,
            has_sum=True,
            mean_type=StatisticMeanType.NONE,
            name=f"{name_prefix} cost",
            source=DOMAIN,
            statistic_id=cost_statistic_id,
            unit_class="unitless",
            unit_of_measurement=None,
        )
        consumption_metadata = StatisticMetaData(
            has_mean=False,
            has_sum=True,
            mean_type=StatisticMeanType.NONE,
            name=f"{name_prefix} consumption",
            source=DOMAIN,
            statistic_id=consumption_statistic_id,
            unit_class="energy",
            unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        )

        if cost_statistics:
            async_add_external_statistics(self.hass, cost_metadata, cost_statistics)
        if consumption_statistics:
            async_add_external_statistics(
                self.hass, consumption_metadata, consumption_statistics
            )


def _before(coarse: list[CostRead], fine: list[CostRead]) -> list[CostRead]:
    """Keep only whole intervals that precede the finer data."""
    if not fine:
        return coarse
    cutoff = min(read.start_time for read in fine)
    return [read for read in coarse if read.end_time < cutoff]


def _cost_statistics(
    reads: list[CostRead], saved: list[StatisticsRow]
) -> list[StatisticData]:
    """Append actual provider charges without rewriting legacy hourly history."""
    total = 0.0
    if saved:
        previous = saved[0].get("sum")
        if previous is None:
            _LOGGER.warning("Skipping cost import: Recorder has no cumulative sum")
            return []
        total = previous
    result = []
    charges = {
        r.start_time.timestamp(): r for r in reads if r.provided_cost is not None
    }
    for timestamp, read in sorted(charges.items()):
        if saved and timestamp <= saved[0]["start"]:
            continue
        charge = read.provided_cost
        assert charge is not None
        total += charge
        result.append(StatisticData(start=read.start_time, state=charge, sum=total))
    return result


def _usage_statistics(
    reads: list[CostRead], saved: list[StatisticsRow]
) -> list[StatisticData]:
    """Replay corrections from a known total; retain hours missing from the API."""
    if not reads:
        return []
    values = {r.start_time.timestamp(): r.consumption for r in reads}
    total = 0.0
    if saved:
        # Start from the nearest earlier total. If every saved row is newer
        # than the window's start, keep the first row as our fixed anchor.
        rows = sorted(saved, key=lambda row: row["start"])
        first = min(values)
        anchor = next((r for r in reversed(rows) if r["start"] < first), rows[0])
        previous = anchor.get("sum")
        if previous is None:
            _LOGGER.warning("Skipping usage import: Recorder has no cumulative sum")
            return []
        total = previous
        values = {t: v for t, v in values.items() if t > anchor["start"]}
        for row in rows:
            timestamp = row["start"]
            if timestamp <= anchor["start"] or timestamp in values:
                continue
            # A partial response must not erase an existing hour's contribution.
            state = row.get("state")
            if state is None:
                _LOGGER.warning("Skipping usage import: incomplete Recorder history")
                return []
            values[timestamp] = state

    result = []
    for timestamp, usage in sorted(values.items()):
        total += usage
        result.append(
            StatisticData(
                start=datetime.fromtimestamp(timestamp, UTC), state=usage, sum=total
            )
        )
    return result
