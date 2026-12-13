"""Offline integration test against a real Home Assistant SQLite Recorder."""

from __future__ import annotations

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from importlib.util import find_spec
from pathlib import Path
from types import MappingProxyType
from unittest.mock import patch

if find_spec("homeassistant"):
    from homeassistant import bootstrap, core, loader
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import get_last_statistics
    from homeassistant.config_entries import ConfigEntry, ConfigEntryState

    from custom_components.pacific_power.pacific_power import (
        Account,
        AggregateType,
        CostRead,
        Customer,
        PacificPower,
    )


@unittest.skipUnless(find_spec("homeassistant"), "install Home Assistant and Recorder")
class RecorderTest(unittest.IsolatedAsyncioTestCase):
    """Drive entry setup, repeated refreshes, and unloading without a real account."""

    async def test_history_recovery(self):
        """Preserve cumulative usage across outages and independent cost imports."""
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "custom_components").symlink_to(
                Path(__file__).resolve().parents[1] / "custom_components",
                target_is_directory=True,
            )
            hass = core.HomeAssistant(directory)
            hass.config.skip_pip = True
            loader.async_setup(hass)
            try:
                # Boot a temporary database, with no network discovery.
                with patch("ifaddr.get_adapters", return_value=[]):
                    self.assertIsNotNone(
                        await bootstrap.async_from_config_dict(
                            {
                                "homeassistant": {
                                    "time_zone": "UTC",
                                    "country": "US",
                                    "latitude": 0,
                                    "longitude": 0,
                                    "elevation": 0,
                                    "currency": "USD",
                                    "unit_system": "us_customary",
                                },
                                "recorder": {},
                            },
                            hass,
                        )
                    )
                    await hass.async_start()
                await self._exercise_history(hass)
            finally:
                await hass.async_stop(force=True)

    async def _exercise_history(self, hass):
        recorder = get_instance(hass)
        entry = ConfigEntry(
            data={"username": "test", "password": "test"},
            discovery_keys=MappingProxyType({}),
            domain="pacific_power",
            minor_version=1,
            options={},
            source="user",
            subentries_data=(),
            title="Pacific Power",
            unique_id=None,
            version=1,
        )
        account = Account(Customer("test"), "test", "test")
        day = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        day -= timedelta(days=1)

        def read(hours, usage, cost=None, duration=1):
            start = day + timedelta(hours=hours)
            return CostRead(
                start, start + timedelta(hours=duration, seconds=-1), usage, cost
            )

        usage = [read(-10 * 24, 12.5)]
        charges = []
        requests = []

        def get_reads(kind, period=1):
            if kind == AggregateType.HOUR:
                requests.append(period)
                return usage
            if kind == AggregateType.DAY:
                return charges
            return []

        async def history(kind):
            await hass.async_add_executor_job(recorder.block_till_done)
            await recorder.async_block_till_done()
            key = f"pacific_power:elec_test_energy_{kind}"
            result = await recorder.async_add_executor_job(
                get_last_statistics, hass, 100, key, True, {"sum", "state"}
            )
            return [
                (row["state"], row["sum"])
                for row in sorted(result.get(key, []), key=lambda row: row["start"])
            ]

        with (
            patch.object(PacificPower, "login"),
            patch.object(PacificPower, "get_account", return_value=account),
            patch.object(PacificPower, "get_forecast", return_value=[]),
            patch.object(PacificPower, "get_cost_reads", side_effect=get_reads),
            patch.object(PacificPower, "end_session"),
        ):
            await hass.config_entries.async_add(entry)
            self.assertEqual(entry.state, ConfigEntryState.LOADED)
            coordinator = hass.data["pacific_power"][entry.entry_id]
            self.assertEqual(await history("consumption"), [(12.5, 12.5)])
            self.assertEqual(await history("cost"), [])

            # Usage from ten days earlier but no cost series or recent baseline.
            usage[:] = [read(0, 1), read(1, 2), read(2, 3)]
            charges[:] = [read(0, 6, 1.25, 24)]
            await coordinator.async_refresh()
            self.assertTrue(coordinator.last_update_success)
            self.assertGreater(requests[-1], 7)
            self.assertEqual((await history("consumption"))[-1], (3, 18.5))
            self.assertEqual(await history("cost"), [(1.25, 1.25)])

            # Replaying a partial correction must preserve the omitted hour,
            # ignore duplicate intervals, and leave the billed amount intact.
            usage[:] = [read(0, 2), read(2, 3), read(2, 3), read(3, 1)]
            for _ in range(2):
                await coordinator.async_refresh()
                self.assertTrue(coordinator.last_update_success)
                self.assertEqual(requests[-1], 7)
                self.assertEqual(
                    await history("consumption"),
                    [(12.5, 12.5), (2, 14.5), (2, 16.5), (3, 19.5), (1, 20.5)],
                )
                self.assertEqual(await history("cost"), [(1.25, 1.25)])

            # New daily costs should still import when there are no hourly
            # reads. Missing prices stay absent; a real zero is an observation.
            usage.clear()
            charges[:] = [read(24, 0, None, 24)]
            await coordinator.async_refresh()
            self.assertEqual(await history("cost"), [(1.25, 1.25)])
            charges[:] = [read(24, 0, 0, 24)]
            await coordinator.async_refresh()
            self.assertEqual(await history("cost"), [(1.25, 1.25), (0, 1.25)])
            self.assertEqual((await history("consumption"))[-1], (1, 20.5))

            self.assertEqual(list(coordinator.async_contexts()), ["pacific_power"])
            self.assertTrue(await hass.config_entries.async_unload(entry.entry_id))
            self.assertEqual(list(coordinator.async_contexts()), [])
            self.assertNotIn(entry.entry_id, hass.data["pacific_power"])
