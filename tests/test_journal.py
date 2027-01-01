"""Journal des mouvements, frise de la journée et ordre de chargement d'un groupe."""

import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.const import Platform

from custom_components import cover_manager
from custom_components.cover_manager.const import CONF_COLD_OPEN_ENABLED, DATA_JOURNAL
from custom_components.cover_manager.journal import MAX_ENTRIES, Journal
import test_coordinator_details as _details
from test_movements import NORTH, SOUTH, SUMMER, WINTER, House, MovementCase


class JournalStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = SimpleNamespace(async_delay_save=Mock())
        self.journal = Journal(self.store, {})

    def test_latest_first_and_bounded(self):
        for n in range(MAX_ENTRIES + 5):
            self.journal.add("a", {"n": n})
        events = self.journal.get("a")
        self.assertEqual(len(events), MAX_ENTRIES)
        self.assertEqual(events[0], {"n": MAX_ENTRIES + 4})
        self.assertEqual(self.journal.get("b"), [])

    def test_removed_group_is_forgotten_and_saved(self):
        self.journal.add("a", {})
        self.journal.remove("a")
        self.assertEqual(self.store.async_delay_save.call_args.args[0](), {})

    def test_returned_list_is_a_copy(self):
        before = self.journal.get("a")
        self.journal.add("a", {})
        self.assertEqual(before, [])


class RecordTests(unittest.IsolatedAsyncioTestCase):
    setUp = _details.DetailsTests.setUp
    update = _details.DetailsTests.update

    def types(self):
        return [e["type"] for e in self.events]

    async def test_order_is_recorded_once_with_its_reason(self):
        self.cover.state = "closed"
        self.cover.attributes["current_position"] = 0
        data = await self.update()
        await self.update()
        (event,) = self.events
        self.assertEqual(
            (event["type"], event["cible"], event["volets"], event["raison"]),
            ("ouverture", 100, ["cover.test"], data["reason"]),
        )
        self.assertTrue(event["renvoi"])
        self.assertEqual(data["journal"], [event])

    async def test_cover_already_at_target_records_nothing(self):
        await self.update()
        self.assertEqual(self.events, [])

    async def test_evening_closing_is_not_a_resend(self):
        await self.update()
        self.now = self.now.replace(hour=21)
        await self.update()
        self.assertEqual(self.types(), ["fermeture"])
        self.assertFalse(self.events[0]["renvoi"])

    async def test_manual_move_is_recorded_once_per_position(self):
        await self.update()
        for state, position in (
            ("open", 50), ("open", 50), ("unavailable", 50), ("open", 50), ("open", 20),
        ):
            self.cover.state = state
            self.cover.attributes["current_position"] = position
            self.now += timedelta(minutes=5)
            await self.update()
        self.assertEqual([(e["type"], e["position"]) for e in self.events],
                         [("manuel", 50), ("manuel", 20)])

    async def test_blocked_closing_is_recorded_once_then_sent(self):
        await self.update()
        self.now = self.now.replace(hour=21)
        self.coordinator._windows_open.return_value = ["binary_sensor.door"]
        await self.update()
        await self.update()
        self.assertEqual(self.types(), ["bloque"])
        self.assertEqual(self.events[0]["ouvertures"], ["binary_sensor.door"])
        self.coordinator._windows_open.return_value = []
        await self.update()
        self.assertEqual(self.types(), ["bloque", "fermeture"])


class DayPeriodsTests(MovementCase):
    def periods(self, house):
        house.now = house.now.replace(hour=10)
        house.step()
        return house._day_periods(house.now)

    def test_cold_day_has_sun_and_guaranteed_opening(self):
        result = self.periods(House(WINTER, SOUTH, temperature=2))
        self.assertEqual(result["garantie"], ["11:00", "15:00"])
        ((start, end),) = result["soleil"]
        self.assertLess(start, "11:00")
        self.assertGreater(end, "14:00")

    def test_no_guaranteed_opening_when_disabled_or_not_cold(self):
        cold = House(WINTER, NORTH, temperature=2, **{CONF_COLD_OPEN_ENABLED: False})
        self.assertEqual(self.periods(cold), {"soleil": [], "garantie": None})
        self.assertIsNone(self.periods(House(SUMMER, SOUTH))["garantie"])

    def test_period_reaching_midnight_ends_at_24(self):
        house = House(date(2026, 6, 21), (0, 360), min_elevation=-90)
        self.assertEqual(self.periods(house)["soleil"], [["00:00", "24:00"]])


class SetupOrderTests(unittest.IsolatedAsyncioTestCase):
    """L'état de pause est restauré avant la première évaluation."""

    async def setup_entry(self, refresh_error=None):
        calls = []
        entries = SimpleNamespace(
            async_forward_entry_setups=AsyncMock(side_effect=lambda _e, p: calls.append(list(p))),
            async_unload_platforms=AsyncMock(side_effect=lambda _e, p: calls.append(["unload", *p])),
        )

        async def refresh():
            calls.append("refresh")
            if refresh_error:
                raise refresh_error

        coordinator = SimpleNamespace(
            async_config_entry_first_refresh=refresh,
            async_start_listeners=Mock(), async_stop_listeners=Mock(),
        )
        entry = SimpleNamespace(
            title="Salon", async_on_unload=Mock(), add_update_listener=Mock()
        )
        with (
            patch.object(cover_manager, "CoverManagerCoordinator", return_value=coordinator),
            patch.object(cover_manager, "async_ensure_panel", AsyncMock()),
        ):
            try:
                await cover_manager.async_setup_entry(SimpleNamespace(config_entries=entries), entry)
            except ValueError:
                calls.append("error")
        return calls

    async def test_switches_are_restored_before_first_evaluation(self):
        self.assertEqual(
            await self.setup_entry(), [[Platform.SWITCH], "refresh", [Platform.SENSOR]]
        )

    async def test_switches_are_unloaded_if_first_evaluation_fails(self):
        self.assertEqual(
            await self.setup_entry(ValueError()),
            [[Platform.SWITCH], "refresh", ["unload", Platform.SWITCH], "error"],
        )

    async def test_removed_group_leaves_the_journal(self):
        journal = Mock()
        hass = SimpleNamespace(
            data={DATA_JOURNAL: journal},
            config_entries=SimpleNamespace(async_entries=Mock(return_value=[SimpleNamespace(entry_id="b")])),
        )
        await cover_manager.async_remove_entry(hass, SimpleNamespace(entry_id="a"))
        journal.remove.assert_called_once_with("a")


if __name__ == "__main__":
    unittest.main()
