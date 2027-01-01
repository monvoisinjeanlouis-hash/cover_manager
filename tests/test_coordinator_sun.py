"""Tests du mode lever/coucher du soleil, sans capteur de luminosité."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.cover_manager.const import (
    CONF_CLOSE_TIME,
    CONF_LUX_DELAY,
    CONF_LUX_SENSOR,
    CONF_OPEN_TIME,
    CONF_OPEN_TIME_WE,
    CONF_SUN_MODE,
    CONF_SUNRISE_OFFSET,
    CONF_SUNSET_OFFSET,
    DEFAULTS,
    RULE_DAY,
    RULE_NIGHT,
    RULE_WAITING,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class SunFixture(unittest.TestCase):
    """Groupe en mode soleil, horaires et heures astronomiques simulés."""

    def setUp(self):
        # Les heures astronomiques simulées sont en UTC, comme le fuseau des tests.
        self.now = datetime(2026, 12, 2, 12)
        self.lux = SimpleNamespace(state="unavailable")
        self.coordinator = SimpleNamespace(
            opts={
                **DEFAULTS,
                CONF_SUN_MODE: True,
                CONF_OPEN_TIME: "07:00:00",
                CONF_CLOSE_TIME: "21:00:00",
            },
            entry=SimpleNamespace(title="Salon"),
            hass=SimpleNamespace(states=SimpleNamespace(get={"sensor.lux": self.lux}.get)),
            _day=False,
            _heat=False,
            _cold=False,
            _cold_sunny=None,
            _since={},
            _sent={},
            _diag={},
            _rule_since=None,
            _sensor_problems={},
            _forecast_max=None,
        )
        # Sans apprentissage : les heures restent les bornes de la plage horaire.
        self.coordinator._light_estimate = lambda kind, day: None
        self.coordinator._move = CoverManagerCoordinator._move
        self.coordinator._facade_sun = lambda day, elevation: []
        self.coordinator._schedule_light_learning = lambda now: None
        self.coordinator._noted = {}
        self.events = []
        self.coordinator.log_event = lambda kind, **info: self.events.append({"type": kind, **info})
        self.coordinator._journal = lambda: list(self.events)
        self.coordinator._notify = lambda data, now: None
        for name in (
            "_float", "_sustained", "_evaluate", "_sun_time", "_result", "_record", "_day_periods", "_cover_details",
            "_window", "_upcoming", "_light_change", "_night_fallen", "_announced", "_guaranteed", "_cold_openings", "_cold_mornings", "_sun_on_facade", "_evaluate_cold", "_cold_open", "_current_temperature", "_update_cold", "_after_cold_close",
        ):
            method = getattr(CoverManagerCoordinator, name)
            setattr(self.coordinator, name, method.__get__(self.coordinator))
        clock = patch(
            "custom_components.cover_manager.coordinator.dt_util.now",
            side_effect=lambda: self.now,
        )
        clock.start()
        self.addCleanup(clock.stop)
        self.sun = {
            "sunrise": datetime(2026, 12, 2, 8, 30, tzinfo=timezone.utc),
            "sunset": datetime(2026, 12, 2, 17, 0, tzinfo=timezone.utc),
        }
        astral = patch(
            "custom_components.cover_manager.coordinator.get_astral_event_date",
            side_effect=self.astral_event,
        )
        astral.start()
        self.addCleanup(astral.stop)

    def astral_event(self, _hass, event, day):
        # Mêmes heures chaque jour, à la date demandée (aujourd'hui ou demain).
        when = self.sun[event]
        return when and when.replace(year=day.year, month=day.month, day=day.day)

    def evaluate(self):
        return self.coordinator._evaluate()

    def assert_night(self):
        target, rule, _ = self.evaluate()
        self.assertEqual((target, rule), (0, RULE_NIGHT))

    def assert_day(self):
        target, rule, _ = self.evaluate()
        self.assertEqual((target, rule), (100, RULE_DAY))

    def at(self, hour, minute=0):
        self.now = self.now.replace(hour=hour, minute=minute)



class SunModeTests(SunFixture):
    def test_opens_at_sunrise_and_closes_at_sunset(self):
        self.at(8, 29)
        self.assert_night()
        self.at(8, 30)
        self.assert_day()
        self.at(16, 59)
        self.assert_day()
        self.at(17)
        target, rule, reason = self.evaluate()
        self.assertEqual((target, rule), (0, RULE_NIGHT))
        self.assertIn("08:30–17:00", reason)
        self.assertIn("coucher du soleil", reason)

    def test_offsets_shift_opening_and_closing(self):
        self.coordinator.opts[CONF_SUNRISE_OFFSET] = 30
        self.coordinator.opts[CONF_SUNSET_OFFSET] = -15
        self.at(8, 59)
        self.assert_night()
        self.at(9)
        self.assert_day()
        self.at(16, 44)
        self.assert_day()
        self.at(16, 45)
        self.assert_night()

    def test_negative_sunrise_and_positive_sunset_offsets(self):
        self.coordinator.opts[CONF_SUNRISE_OFFSET] = -60
        self.coordinator.opts[CONF_SUNSET_OFFSET] = 45
        self.at(7, 30)
        self.assert_day()
        self.at(17, 44)
        self.assert_day()
        self.at(17, 45)
        self.assert_night()

    def test_schedule_still_bounds_sun_times(self):
        # Été : lever à 05:45 et coucher à 21:50, plage horaire 07:00–21:00.
        self.sun["sunrise"] = self.sun["sunrise"].replace(hour=5, minute=45)
        self.sun["sunset"] = self.sun["sunset"].replace(hour=21, minute=50)
        self.at(6)
        self.assert_night()
        self.at(7)
        self.assert_day()
        self.at(21)
        self.assert_night()

    def test_offset_beyond_midnight_is_clamped_to_the_day(self):
        self.coordinator.opts[CONF_CLOSE_TIME] = "23:59:00"
        self.sun["sunset"] = self.sun["sunset"].replace(hour=22, minute=30)
        self.coordinator.opts[CONF_SUNSET_OFFSET] = 120
        self.at(23, 58)
        self.assert_day()

    def test_missing_sun_event_falls_back_to_schedule(self):
        self.sun["sunrise"] = None
        self.sun["sunset"] = None
        self.at(7)
        self.assert_day()
        self.at(21)
        self.assert_night()

    def test_disabled_sun_mode_uses_schedule_only(self):
        self.coordinator.opts[CONF_SUN_MODE] = False
        self.at(7)
        self.assert_day()
        self.at(20)
        self.assert_day()

    def test_ignored_when_lux_sensor_is_configured(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator._day = True
        self.lux.state = "600"
        self.at(18)
        self.assert_day()


class UpcomingTests(SunFixture):
    """Prochains changements affichés par la carte de tableau de bord."""

    def upcoming(self):
        return [
            (e["type"], e["heure"], e["soleil"])
            for e in self.coordinator._upcoming(self.now)
        ]

    def test_next_closing_today_then_opening_tomorrow(self):
        self.at(12)
        self.assertEqual(
            self.upcoming(),
            [
                ("fermeture", "2026-12-02T17:00:00", True),
                ("ouverture", "2026-12-03T08:30:00", True),
            ],
        )

    def test_before_opening_both_changes_are_today(self):
        self.at(6)
        self.assertEqual(
            self.upcoming(),
            [
                ("ouverture", "2026-12-02T08:30:00", True),
                ("fermeture", "2026-12-02T17:00:00", True),
            ],
        )

    def test_weekend_schedule_applies_to_tomorrow(self):
        self.coordinator.opts[CONF_SUN_MODE] = False
        self.coordinator.opts[CONF_OPEN_TIME_WE] = "10:00:00"
        self.now = datetime(2026, 12, 4, 22)  # Vendredi soir.
        self.assertEqual(
            self.upcoming(),
            [
                ("ouverture", "2026-12-05T10:00:00", False),
                ("fermeture", "2026-12-05T21:00:00", False),
            ],
        )

    def test_light_sensor_marks_times_as_bounds(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator._day = True
        self.at(12)
        events = self.coordinator._upcoming(self.now)
        # Le capteur remplace le suivi du soleil : la plage horaire seule s'applique.
        self.assertEqual(events[0]["heure"], "2026-12-02T21:00:00")
        self.assertTrue(all(e["selon_luminosite"] for e in events))

    def test_light_sensor_opening_tomorrow_is_the_opening_time(self):
        # La lumière peut être confirmée avant l'heure d'ouverture.
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.at(22)
        self.assertEqual(
            self.upcoming()[0], ("ouverture", "2026-12-03T07:00:00", False)
        )

    def test_night_in_window_can_still_open_today(self):
        # Mode nuit dans la plage : au plus tôt après un délai complet.
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        for hour in (11, 15):  # Y compris un après-midi sombre.
            self.at(hour)
            self.assertEqual(
                self.upcoming()[0], ("ouverture", f"2026-12-02T{hour}:10:00", False)
            )

    def test_night_after_sunset_opens_tomorrow(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.at(18)
        self.assertIn(("ouverture", "2026-12-03T07:00:00", False), self.upcoming())

    def test_confirmation_in_progress_sets_the_opening(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.at(6, 55)
        self.coordinator._since["bright"] = self.now.replace(minute=52)
        self.assertEqual(
            self.upcoming()[0], ("ouverture", "2026-12-02T07:02:00", False)
        )

    def test_too_late_to_confirm_the_day(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator.opts[CONF_LUX_DELAY] = 30
        self.at(20, 45)
        # Une lumière tout juste apparue n'aurait pas le temps d'être confirmée.
        for since in ({}, {"bright": self.now}):
            self.coordinator._since = since
            self.assertIn(("ouverture", "2026-12-03T07:00:00", False), self.upcoming())

    def test_empty_window_has_no_change_that_day(self):
        self.coordinator.opts[CONF_SUN_MODE] = False
        self.coordinator.opts[CONF_OPEN_TIME] = "21:00:00"
        self.assertEqual(self.upcoming(), [])

    def announced(self, hour, minute=0):
        """Changements annoncés par la carte après une évaluation à cette heure."""
        self.at(hour, minute)
        self.coordinator.covers = []
        target, rule, _ = self.evaluate()
        result = self.coordinator._result(target, rule, "", [], self.now)
        return [(e["type"], e["heure"]) for e in result["details"]["prochains"]]

    def test_open_covers_announce_only_the_closing(self):
        self.assertEqual(self.announced(12), [("fermeture", "2026-12-02T17:00:00")])

    def test_closed_covers_announce_only_the_opening(self):
        self.assertEqual(self.announced(6), [("ouverture", "2026-12-02T08:30:00")])
        self.assertEqual(self.announced(22), [("ouverture", "2026-12-03T08:30:00")])

    def test_waiting_announces_nothing(self):
        self.at(12)
        self.coordinator.covers = []
        self.evaluate()
        result = self.coordinator._result(None, RULE_WAITING, "", [], self.now)
        self.assertEqual(result["details"]["prochains"], [])

    def test_dark_evening_announces_tomorrow_opening(self):
        # Ouverts dans la journée, puis nuit confirmée par la lumière avant
        # la fin de la plage : la prochaine ouverture est celle de demain.
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator.opts[CONF_LUX_DELAY] = 0
        self.lux.state = "800"
        self.assertEqual(self.announced(12)[0][0], "fermeture")
        self.lux.state = "0"
        self.assertEqual(self.announced(18), [("ouverture", "2026-12-03T07:00:00")])

    def test_dark_morning_can_still_open_today(self):
        # Matin sombre, jour pas encore atteint : l'ouverture reste possible.
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.lux.state = "0"
        self.assertEqual(self.announced(9), [("ouverture", "2026-12-02T09:10:00")])


class EarlyLightTests(SunFixture):
    """Lumière établie avant l'heure d'ouverture (07:00, délai 10 min)."""

    def setUp(self):
        super().setUp()
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator.covers = []

    def run_until_day(self, light):
        """Avance minute par minute ; `light(heure)` donne la luminosité."""
        while True:
            self.lux.state = str(light(self.now))
            target, rule, _ = self.evaluate()
            if rule == RULE_DAY:
                return self.now.strftime("%H:%M")
            self.assertEqual(target, 0)  # Jamais d'ouverture avant ce moment.
            self.now += timedelta(minutes=1)

    def announced(self):
        result = self.coordinator._result(0, RULE_NIGHT, "", [], self.now)
        return result["details"]["prochains"][0]["heure"][11:16]

    def test_light_confirmed_before_opening_opens_at_opening_time(self):
        self.at(6)
        self.assertEqual(self.run_until_day(lambda _: 800), "07:00")

    def test_light_just_before_opening_finishes_its_delay(self):
        self.at(6, 30)
        opened = self.run_until_day(
            lambda now: 800 if now >= now.replace(hour=6, minute=55) else 50
        )
        self.assertEqual(opened, "07:05")

    def test_dark_spell_before_opening_restarts_the_delay(self):
        self.at(6, 30)
        dip = lambda now: 50 if now.replace(hour=6, minute=58) <= now < now.replace(
            hour=6, minute=59
        ) else 800
        self.assertEqual(self.run_until_day(dip), "07:09")

    def test_announced_opening_matches_the_engine(self):
        # La lumière arrive à 06:55 : la carte annonce 07:05, le moteur ouvre à 07:05.
        self.at(6, 55)
        self.lux.state = "800"
        self.evaluate()
        announced = self.announced()
        self.assertEqual(announced, "07:05")
        self.assertEqual(self.run_until_day(lambda _: 800), announced)

    def test_no_confirmation_chip_before_the_window(self):
        self.at(6, 50)
        self.lux.state = "800"
        self.evaluate()
        result = self.coordinator._result(0, RULE_NIGHT, "", [], self.now)
        self.assertNotIn("confirmation", result["details"])
        self.assertEqual(self.announced(), "07:00")

    def test_closing_at_end_of_window_stays_immediate(self):
        self.coordinator._day = True
        self.lux.state = "800"
        self.at(20, 59)
        self.assertEqual(self.evaluate()[1], RULE_DAY)
        self.at(21)
        self.assertEqual(self.evaluate()[:2], (0, RULE_NIGHT))
