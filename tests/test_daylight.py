"""Tests de l'estimation des passages jour / nuit d'un capteur de luminosité."""

import unittest
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

from astral import Observer

from homeassistant.util import dt as dt_util

from custom_components.cover_manager.const import DEFAULTS, CONF_LUX_SENSOR, DATA_DAYLIGHT
from custom_components.cover_manager.coordinator import CoverManagerCoordinator
from custom_components.cover_manager.daylight import (
    EVENING,
    MORNING,
    DaylightModel,
    Estimate,
    LightKey,
    _elevation,
    crossings,
    daily_elevations,
    time_of_elevation,
)

PARIS = ZoneInfo("Europe/Paris")
OBSERVER = Observer(48.85, 2.35, 35)
KEY = LightKey("sensor.lux", 30, 20, 5)


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=PARIS)


class ParisCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        previous = dt_util.get_default_time_zone()
        dt_util.set_default_time_zone(PARIS)
        self.addCleanup(dt_util.set_default_time_zone, previous)


class CrossingTests(ParisCase):
    def test_day_then_night_after_the_delay(self):
        rows = [(at(1, 0), 0.0), (at(1, 9), 40.0), (at(1, 17), 10.0)]
        self.assertEqual(
            crossings(rows, KEY, at(1, 23)),
            [(at(1, 9, 5), MORNING), (at(1, 17, 5), EVENING)],
        )

    def test_short_light_and_hysteresis_are_ignored(self):
        rows = [(at(1, 0), 0.0), (at(1, 3), 90.0), (at(1, 3, 2), 0.0),
                (at(1, 9), 40.0), (at(1, 12), 25.0)]
        self.assertEqual(crossings(rows, KEY, at(1, 23)), [(at(1, 9, 5), MORNING)])

    def test_unavailable_sensor_restarts_the_delay(self):
        rows = [(at(1, 0), 0.0), (at(1, 9), 40.0), (at(1, 9, 3), None), (at(1, 9, 10), 40.0)]
        self.assertEqual(crossings(rows, KEY, at(1, 12)), [(at(1, 9, 15), MORNING)])

    def test_initial_light_is_not_a_crossing(self):
        self.assertEqual(crossings([(at(1, 11), 400.0)], KEY, at(1, 15)), [])

    def test_pending_confirmation_is_not_a_crossing(self):
        rows = [(at(1, 0), 0.0), (at(1, 9), 40.0)]
        self.assertEqual(crossings(rows, KEY, at(1, 9, 4)), [])

    def test_storm_is_ignored_and_today_evening_is_not_final(self):
        events = [(at(1, 9), MORNING), (at(1, 14), EVENING), (at(1, 15), MORNING),
                  (at(1, 17), EVENING), (at(2, 9), MORNING), (at(2, 14), EVENING)]
        found = daily_elevations(OBSERVER, events, date(2026, 12, 2))
        self.assertEqual(list(found[MORNING]), ["2026-12-01", "2026-12-02"])
        self.assertEqual(list(found[EVENING]), ["2026-12-01"])
        self.assertAlmostEqual(
            found[EVENING]["2026-12-01"], _elevation(OBSERVER, at(1, 17)), places=1
        )


class ElevationTests(ParisCase):
    def test_round_trip(self):
        for kind, when in ((MORNING, at(1, 9, 12)), (EVENING, at(1, 16, 48))):
            found = time_of_elevation(OBSERVER, when.date(), _elevation(OBSERVER, when), kind)
            self.assertLess(abs(found - when), timedelta(minutes=1))

    def test_unreachable_elevation(self):
        self.assertIsNone(time_of_elevation(OBSERVER, date(2026, 12, 21), 60, MORNING))


class ModelTests(ParisCase):
    def setUp(self):
        super().setUp()
        self.hass = SimpleNamespace(
            config=SimpleNamespace(latitude=48.85, longitude=2.35, elevation=35, components=set())
        )
        self.store = SimpleNamespace(async_save=AsyncMock())
        self.model = DaylightModel(self.hass, self.store, {})

    def rows(self, days):
        result = []
        for day in days:
            result += [(at(day, 0), 0.0), (at(day, 9, 10 + day), 50.0), (at(day, 16, 40 + day), 5.0)]
        return result

    async def learn(self, days, now):
        with patch.object(self.model, "_async_history", AsyncMock(return_value=self.rows(days))) as read:
            changed = await self.model.async_refresh(KEY, now)
        return changed, read

    async def test_learns_then_estimates_with_a_range(self):
        changed, _ = await self.learn(range(1, 8), at(8, 1))
        self.assertTrue(changed)
        self.store.async_save.assert_awaited_once()
        estimate = self.model.estimate(KEY, MORNING, date(2026, 12, 8))
        self.assertEqual(estimate.days, 7)
        self.assertLess(abs(estimate.when - at(8, 9, 20)), timedelta(minutes=10))
        self.assertLessEqual(estimate.early, estimate.when)
        self.assertLessEqual(estimate.when, estimate.late)
        self.assertEqual(estimate.when.minute % 5, 0)

    async def test_falls_back_to_the_sun_without_enough_days(self):
        await self.learn(range(1, 3), at(3, 1))
        estimate = self.model.estimate(KEY, EVENING, date(2026, 12, 3))
        self.assertEqual((estimate.days, estimate.early, estimate.late), (0, None, None))
        self.assertLess(abs(estimate.when - at(3, 17)), timedelta(minutes=10))

    async def test_polar_night_has_no_estimate(self):
        self.hass.config.latitude = 78
        self.assertIsNone(self.model.estimate(KEY, MORNING, date(2026, 12, 21)))

    async def test_history_is_read_from_the_last_learned_evening(self):
        await self.learn(range(1, 8), at(8, 1))
        self.assertFalse(self.model.needs_refresh(KEY, at(8, 2)))
        _, read = await self.learn([7, 8], at(8, 20))
        self.assertEqual(read.call_args.args[1], at(7, 0))

    async def test_keeps_only_recent_days(self):
        await self.learn(range(1, 19), at(19, 1))
        days = self.store.async_save.call_args.args[0][str(KEY)][MORNING]
        self.assertEqual((len(days), min(days)), (14, "2026-12-05"))

    async def test_unreadable_history_is_harmless(self):
        with patch.object(self.model, "_async_history", AsyncMock(side_effect=RuntimeError("x"))):
            with self.assertLogs("custom_components.cover_manager.daylight", "WARNING"):
                self.assertFalse(await self.model.async_refresh(KEY, at(8, 1)))
        self.assertFalse(self.model.needs_refresh(KEY, at(8, 2)))

    async def test_without_recorder(self):
        self.assertFalse(await self.model.async_refresh(KEY, at(8, 1)))


class UpcomingEstimateTests(ParisCase):
    """Plage 08:00 – 22:00 ; jour estimé à 09:20 (09:05 – 09:50), nuit à 17:20 (17:00 – 17:35)."""

    def setUp(self):
        super().setUp()
        self.estimates = {MORNING: ((9, 20), (9, 5), (9, 50)), EVENING: ((17, 20), (17, 0), (17, 35))}
        self.days = 14
        self.coordinator = SimpleNamespace(
            opts={**DEFAULTS, CONF_LUX_SENSOR: "sensor.lux", "lux_delay": 5,
                  "open_time": "08:00:00", "close_time": "22:00:00"},
            entry=SimpleNamespace(title="Salon"), hass=SimpleNamespace(
                data={}, config=SimpleNamespace(latitude=48.85, longitude=2.35, elevation=35),
            ),
            _day=False, _cold=False, _since={},
        )
        for name in ("_sun_time", "_window", "_upcoming", "_light_change", "_night_fallen", "_light_key", "_light_estimate"):
            setattr(self.coordinator, name,
                    getattr(CoverManagerCoordinator, name).__get__(self.coordinator))
        self.coordinator.hass.data[DATA_DAYLIGHT] = SimpleNamespace(estimate=self.estimate)

    def estimate(self, key, kind, day):
        self.assertEqual(key.sensor, "sensor.lux")
        when, early, late = (datetime(day.year, day.month, day.day, *t, tzinfo=PARIS)
                             for t in self.estimates[kind])
        return Estimate(when, early, late, self.days) if self.days else Estimate(when, None, None, 0)

    def next(self, now, only):
        (event,) = self.coordinator._upcoming(now, only)
        return event

    def test_closing_is_estimated_instead_of_the_end_of_the_window(self):
        self.coordinator._day = True
        event = self.next(at(2, 14), "fermeture")
        self.assertEqual((event["statut"], event["heure"][11:16]), ("estime", "17:20"))
        self.assertEqual((event["au_plus_tot"][11:16], event["au_plus_tard"][11:16]), ("17:00", "17:35"))

    def test_opening_does_not_slide_while_it_is_dark(self):
        for hour, minute in ((5, 0), (8, 30), (9, 10), (9, 18)):
            event = self.next(at(2, hour, minute), "ouverture")
            self.assertEqual((event["statut"], event["heure"][11:16]), ("estime", "09:20"))

    def test_late_opening_is_reported_as_such(self):
        event = self.next(at(2, 9, 30), "ouverture")
        self.assertEqual((event["statut"], event["inhabituel"]), ("retard", False))
        event = self.next(at(2, 10), "ouverture")
        self.assertEqual((event["statut"], event["inhabituel"]), ("retard", True))

    def test_late_closing_is_reported_as_such(self):
        self.coordinator._day = True
        event = self.next(at(2, 17, 40), "fermeture")
        self.assertEqual((event["statut"], event["inhabituel"]), ("retard", True))

    def test_confirmation_gives_the_exact_time(self):
        self.coordinator._since["bright"] = at(2, 9)
        event = self.next(at(2, 9, 2), "ouverture")
        self.assertEqual((event["statut"], event["heure"][11:16]), ("confirme", "09:05"))
        self.coordinator._day = True
        self.coordinator._since = {"dark": at(2, 16, 50)}
        event = self.next(at(2, 16, 52), "fermeture")
        self.assertEqual((event["statut"], event["heure"][11:16]), ("confirme", "16:55"))

    def test_schedule_wins_when_light_comes_outside_the_window(self):
        self.coordinator.opts |= {"open_time": "10:00:00", "close_time": "16:30:00"}
        self.assertEqual(
            [(e["statut"], e["heure"][11:16]) for e in self.coordinator._upcoming(at(2, 5))],
            [("horaire", "10:00"), ("horaire", "16:30")],
        )

    def test_early_light_is_not_late_before_the_opening_time(self):
        self.coordinator.opts["open_time"] = "10:00:00"
        event = self.next(at(2, 9, 55), "ouverture")
        self.assertEqual((event["statut"], event["heure"][11:16]), ("horaire", "10:00"))

    def test_range_is_clamped_to_the_window(self):
        self.coordinator.opts["open_time"] = "09:15:00"
        event = self.next(at(2, 5), "ouverture")
        self.assertEqual(event["au_plus_tot"][11:16], "09:15")

    def test_approximate_estimate_has_no_range(self):
        self.days = 0
        event = self.next(at(2, 5), "ouverture")
        self.assertEqual((event["statut"], event["jours_observes"]), ("estime", 0))
        self.assertNotIn("au_plus_tot", event)

    def test_after_night_tomorrow_is_estimated(self):
        event = self.next(at(2, 19), "ouverture")
        self.assertEqual(event["heure"][:16], "2026-12-03T09:20")


if __name__ == "__main__":
    unittest.main()
