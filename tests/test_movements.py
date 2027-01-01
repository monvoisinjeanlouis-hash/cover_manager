"""Mouvements annoncés en journée chaude ou froide, comparés à ceux du moteur."""

import json
import unittest
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from astral import Observer
from astral.sun import azimuth, elevation

from homeassistant.util import dt as dt_util

from custom_components.cover_manager.const import (
    CONF_AZIMUTH_MAX,
    CONF_AZIMUTH_MIN,
    CONF_COLD_ENABLED,
    CONF_COLD_OPEN_ENABLED,
    CONF_HEAT_ENABLED,
    CONF_LUX_SENSOR,
    CONF_WEATHER,
    DATA_DAYLIGHT,
    DEFAULTS,
    RULE_COLD,
    RULE_COLD_OPEN,
    RULE_COLD_SUN,
    RULE_DAY,
    RULE_HEAT,
    RULE_NIGHT,
    RULE_WAITING,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator
from custom_components.cover_manager.daylight import (
    EVENING,
    MORNING,
    Estimate,
    facade_intervals,
    time_of_elevation,
)

PARIS = ZoneInfo("Europe/Paris")
OBSERVER = Observer(48.85, 2.35, 35)
WINTER = date(2026, 12, 21)
SUMMER = date(2026, 7, 15)
SOUTH, EAST, WEST, NORTH = (100, 260), (10, 170), (190, 350), (280, 80)


class House(CoverManagerCoordinator):
    """Moteur réel, sans Home Assistant : soleil et lumière calculés, ciel au choix."""

    def __init__(self, day, facade, temperature=20, forecast=20, sky="sunny", **options):
        self.sky = sky
        self.temperature = temperature
        self.options = {
            **DEFAULTS, CONF_AZIMUTH_MIN: facade[0], CONF_AZIMUTH_MAX: facade[1],
            CONF_LUX_SENSOR: "sensor.lux", "lux_open": 30, "lux_close": 20, "lux_delay": 5,
            CONF_WEATHER: "weather.home", CONF_COLD_ENABLED: True, CONF_HEAT_ENABLED: True,
            "open_time": "08:00:00", "close_time": "22:30:00", **options,
        }
        self.entry = SimpleNamespace(title="Façade")
        self.hass = SimpleNamespace(
            states=SimpleNamespace(get=self.state),
            config=SimpleNamespace(latitude=48.85, longitude=2.35, elevation=35),
            data={DATA_DAYLIGHT: SimpleNamespace(estimate=self.estimate)},
        )
        self.now = datetime(day.year, day.month, day.day, tzinfo=PARIS)
        self._day = self._cold = self._cold_sunny = None
        self._heat = False
        self._since, self._diag, self._sensor_problems, self._facade_cache = {}, {}, {}, {}
        self._forecast_max = forecast

    @property
    def opts(self):
        return self.options

    def state(self, entity_id):
        height = elevation(OBSERVER, self.now)
        if entity_id == "sun.sun":
            return SimpleNamespace(
                state="", attributes={"azimuth": azimuth(OBSERVER, self.now), "elevation": height}
            )
        if entity_id == "sensor.lux":
            # Seuils franchis à 2° (30 lx) le matin et à 1,3° (20 lx) le soir.
            return SimpleNamespace(state=str(max(0, height * 15)), attributes={})
        if entity_id == "weather.home":
            return SimpleNamespace(state=self.sky, attributes={"temperature": self.temperature})
        return None

    def estimate(self, key, kind, day):
        when = time_of_elevation(OBSERVER, day, 2 if kind == MORNING else 20 / 15, kind)
        when += timedelta(minutes=5)
        margin = timedelta(minutes=10)
        return Estimate(when, when - margin, when + margin, 14)

    def step(self):
        """Une évaluation : (cible, règle, annonces)."""
        with patch(
            "custom_components.cover_manager.coordinator.dt_util.now", side_effect=lambda: self.now
        ):
            target, rule, _ = self._evaluate()
            return target, rule, self._announced(self.now, rule)


class MovementCase(unittest.TestCase):
    def setUp(self):
        previous = dt_util.get_default_time_zone()
        dt_util.set_default_time_zone(PARIS)
        self.addCleanup(dt_util.set_default_time_zone, previous)

    def run_day(self, house, until=(23, 50), step=2):
        """Journée évaluée toutes les `step` minutes : [(heure, cible, règle, annonces)]."""
        end = house.now.replace(hour=until[0], minute=until[1])
        steps = []
        while house.now <= end:
            steps.append((house.now, *house.step()))
            house.now += timedelta(minutes=step)
        return steps

    def assert_announced(self, steps, tolerance=12):
        """Chaque mouvement réel du jour était annoncé, et rien d'autre ne l'était avant lui."""
        moves = [
            (now, target) for (_, before, *_), (now, target, *_) in zip(steps, steps[1:])
            if before is not None and target != before
        ]
        self.assertTrue(moves)
        margin = timedelta(minutes=tolerance)
        for now, _, rule, events in steps:
            following = next((m for m in moves if m[0] > now), None)
            if following is None or rule == RULE_WAITING or following[0] - now <= margin:
                continue
            self.assertTrue(events, f"{now:%H:%M} ({rule}) : rien d'annoncé avant {following}")
            first = events[0]
            self.assertLessEqual(
                abs(datetime.fromisoformat(first["heure"]) - following[0]), margin,
                f"{now:%H:%M} ({rule}) : {first} au lieu de {following}",
            )
            self.assertEqual(first["cible"], following[1], f"{now:%H:%M} ({rule}) : {first}")
        return moves


class SimulatedDayTests(MovementCase):
    def test_hot_days(self):
        for facade in (SOUTH, WEST):
            with self.subTest(facade=facade):
                steps = self.run_day(House(SUMMER, facade, forecast=32))
                self.assertIn(RULE_HEAT, {s[2] for s in steps})
                moves = self.assert_announced(steps)
                self.assertEqual([t for _, t in moves][:2], [100, 30])

    def test_sunny_cold_days(self):
        for facade in (SOUTH, EAST, WEST, NORTH):
            with self.subTest(facade=facade):
                steps = self.run_day(House(WINTER, facade, temperature=2))
                self.assert_announced(steps, tolerance=20)

    def test_sunny_cold_days_without_guaranteed_opening(self):
        for facade in (SOUTH, EAST, WEST):
            with self.subTest(facade=facade):
                steps = self.run_day(
                    House(WINTER, facade, temperature=2, **{CONF_COLD_OPEN_ENABLED: False})
                )
                self.assert_announced(steps, tolerance=20)

    def test_ordinary_day(self):
        self.assert_announced(self.run_day(House(date(2026, 4, 10), SOUTH)))


class AnnouncementTests(MovementCase):
    def at(self, house, hour, minute=0):
        self.run_day(house, (hour, minute))
        house.now -= timedelta(minutes=2)
        _, rule, events = house.step()
        return rule, [(e["type"], e["heure"][11:16], e.get("motif")) for e in events], events

    def test_closed_by_cold_does_not_announce_a_closing(self):
        rule, events, _ = self.at(House(WINTER, NORTH, temperature=2), 10)
        self.assertEqual(rule, RULE_COLD)
        self.assertEqual(events, [("ouverture", "11:00", "plage_garantie")])
        rule, events, _ = self.at(House(WINTER, NORTH, temperature=2), 16)
        self.assertEqual((rule, events), (RULE_COLD, []))

    def test_guaranteed_opening_announces_its_end(self):
        rule, events, full = self.at(House(WINTER, SOUTH, temperature=2, sky="cloudy"), 12)
        self.assertEqual(rule, RULE_COLD_OPEN)
        self.assertEqual(events, [("fermeture", "15:00", "fin_plage_garantie")])
        self.assertTrue(full[0]["sauf_soleil"])
        _, _, full = self.at(House(WINTER, NORTH, temperature=2), 12)
        self.assertFalse(full[0]["sauf_soleil"])

    def test_sun_lost_announces_the_confirmed_closing(self):
        house = House(WINTER, SOUTH, temperature=2, **{CONF_COLD_OPEN_ENABLED: False})
        self.assertEqual(self.at(house, 12)[0], RULE_COLD_SUN)
        house.sky = "cloudy"
        house.now += timedelta(minutes=1)
        _, rule, (event,) = house.step()
        self.assertEqual((rule, event["statut"], event["heure"][11:16]),
                         (RULE_COLD_SUN, "confirme", "12:16"))

    def test_hot_day_announces_heat_then_evening(self):
        rule, events, full = self.at(House(SUMMER, WEST, forecast=32), 10)
        self.assertEqual(rule, RULE_DAY)
        self.assertEqual([e[2] for e in events], ["chaleur", None])
        self.assertEqual(full[0]["cible"], 30)

    def test_evening_of_a_cold_day_announces_tomorrow_if_still_cold(self):
        rule, events, full = self.at(House(WINTER, NORTH, temperature=2), 20)
        self.assertEqual(rule, RULE_NIGHT)
        self.assertEqual(events, [("ouverture", "11:00", "plage_garantie")])
        self.assertEqual(full[0]["heure"][:10], "2026-12-22")
        self.assertTrue(full[0]["si_froid"])


class FacadeTests(MovementCase):
    def test_south_facade_has_one_period(self):
        ((start, end),) = facade_intervals(OBSERVER, WINTER, *SOUTH, 5)
        self.assertLess(start.hour, 11)
        self.assertGreater(end.hour, 14)
        self.assertAlmostEqual(elevation(OBSERVER, start), 5, delta=0.1)

    def test_north_facade_in_summer_has_two(self):
        self.assertEqual(len(facade_intervals(OBSERVER, SUMMER, *NORTH, 0)), 2)

    def test_sun_never_reaches_the_facade(self):
        self.assertEqual(facade_intervals(OBSERVER, WINTER, *NORTH, 5), [])


class RestartTests(MovementCase):
    """Annonces et mouvements après un redémarrage ou un rechargement."""

    def restart(self, house, hour, minute=0, temperature=None, **options):
        """Groupe rechargé à l'heure dite, après une journée complète."""
        self.run_day(house, (hour, minute))
        with patch(
            "custom_components.cover_manager.coordinator.dt_util.now", side_effect=lambda: house.now
        ):
            memory = json.loads(json.dumps(house.memory))
            new = House(house.now.date(), SOUTH, temperature=house.temperature)
            new.options = {**house.options, **options}
            new.now = house.now
            if temperature is not None:
                new.temperature = temperature
            new.restore_memory(memory)
        return new

    def opening(self, events):
        return next(e for e in events if e["type"] == "ouverture")

    def test_evening_restart_announces_tomorrow(self):
        house = self.restart(House(WINTER, SOUTH), 20)
        for _, _, rule, events in self.run_day(house, (20, 34)):
            if rule == RULE_WAITING and not events:
                continue
            event = self.opening(events)
            self.assertEqual((event["heure"][:10], event["statut"]), ("2026-12-22", "estime"))
        self.assertEqual(rule, RULE_NIGHT)

    def test_midday_restart_still_confirms_the_day(self):
        house = self.restart(House(WINTER, SOUTH), 12)
        house.step()
        self.assertFalse(house._night_fallen(house.now))
        self.assertEqual(self.run_day(house, (12, 30))[-1][2], RULE_DAY)

    def test_dark_morning_still_announces_today(self):
        """La nuit du matin n'est pas celle du soir."""
        house = House(WINTER, SOUTH)
        steps = self.run_day(house, (8, 30))
        self.assertEqual(steps[-1][2], RULE_NIGHT)
        self.assertEqual(self.opening(steps[-1][3])["heure"][:10], "2026-12-21")

    def test_opening_postponed_by_the_reload_stays_announced_today(self):
        for sensor in ("sensor.lux", None):
            with self.subTest(sensor=sensor):
                house = House(WINTER, SOUTH, **{CONF_LUX_SENSOR: sensor})
                house = self.restart(house, 12, open_time="14:00:00")
                event = self.opening(house.step()[2])
                self.assertEqual(event["heure"][:16], "2026-12-21T14:00")

    def test_mild_evening_does_not_reopen_after_restart(self):
        for sensor in ("sensor.lux", None):
            with self.subTest(sensor=sensor):
                house = House(WINTER, SOUTH, temperature=2, **{CONF_LUX_SENSOR: sensor})
                house = self.restart(house, 18, temperature=12)
                steps = self.run_day(house, (22, 0))
                self.assertNotIn(100, {target for _, target, *_ in steps})
                self.assertTrue(house._cold)

    def test_memory_of_another_day_is_ignored(self):
        house = House(WINTER, SOUTH)
        with patch(
            "custom_components.cover_manager.coordinator.dt_util.now", return_value=house.now
        ):
            house.restore_memory({"soir_froid": "2026-12-20"})
            house.restore_memory({})
        self.assertIsNone(house._cold)


if __name__ == "__main__":
    unittest.main()
