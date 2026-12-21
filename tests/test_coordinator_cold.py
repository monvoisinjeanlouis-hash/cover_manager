"""Tests du mode froid (bêta), piloté par les prévisions et l'ensoleillement."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.cover_manager.const import (
    CONF_AZIMUTH_MAX,
    CONF_AZIMUTH_MIN,
    CONF_CLOSE_TIME,
    CONF_COLD_ENABLED,
    CONF_COLD_OPEN_ENABLED,
    CONF_COLD_OPEN_END,
    CONF_COLD_OPEN_START,
    CONF_HEAT_THRESHOLD,
    CONF_LUX_SENSOR,
    CONF_COLD_THRESHOLD,
    CONF_OPEN_TIME,
    CONF_WEATHER,
    DEFAULTS,
    RULE_COLD,
    RULE_COLD_OPEN,
    RULE_COLD_SUN,
    RULE_HEAT,
    RULE_DAY,
    RULE_NIGHT,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class ColdDayTests(unittest.TestCase):
    def setUp(self):
        # Matinée d'hiver : façade sud, soleil bas au sud-est.
        self.now = datetime(2026, 12, 15, 10, tzinfo=timezone.utc)
        self.sun = SimpleNamespace(attributes={"azimuth": 150, "elevation": 12})
        self.weather = SimpleNamespace(state="sunny")
        self.states = {"sun.sun": self.sun, "weather.home": self.weather}
        self.coordinator = SimpleNamespace(
            opts={
                **DEFAULTS,
                CONF_WEATHER: "weather.home",
                CONF_COLD_ENABLED: True,
                CONF_COLD_THRESHOLD: 6,
                CONF_OPEN_TIME: "07:30:00",
                CONF_CLOSE_TIME: "20:00:00",
            },
            entry=SimpleNamespace(title="Sud"),
            hass=SimpleNamespace(states=SimpleNamespace(get=self.states.get)),
            _day=True,
            _heat=False,
            _cold=False,
            _cold_sunny=None,
            _since={},
            _diag={},
            _sensor_problems={},
            _forecast_max=3,
        )
        for name in (
            "_float", "_sustained", "_evaluate", "_sun_time", "_window", "_upcoming",
            "_sun_on_facade", "_evaluate_cold", "_cold_open",
        ):
            method = getattr(CoverManagerCoordinator, name)
            setattr(self.coordinator, name, method.__get__(self.coordinator))
        clock = patch(
            "custom_components.cover_manager.coordinator.dt_util.now",
            side_effect=lambda: self.now,
        )
        clock.start()
        self.addCleanup(clock.stop)
        astral = patch(
            "custom_components.cover_manager.coordinator.get_astral_event_date",
            side_effect=lambda _h, event, day: datetime(
                day.year, day.month, day.day, *((8, 30) if event == "sunrise" else (17, 0)),
                tzinfo=timezone.utc,
            ),
        )
        astral.start()
        self.addCleanup(astral.stop)

    def evaluate(self):
        target, rule, _ = self.coordinator._evaluate()
        return target, rule

    def test_sunny_facade_opens_fully(self):
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertTrue(self.coordinator._diag["froid"]["facade_ensoleillee"])

    def test_low_winter_sun_counts_below_heat_min_elevation(self):
        self.sun.attributes["elevation"] = 8  # sous les 15° de la protection chaleur
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))

    def test_cloudy_sky_closes_outside_open_window(self):
        self.weather.state = "cloudy"
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_COLD))
        self.assertIn("ciel couvert (cloudy)", reason)

    def test_shaded_facade_closes_outside_open_window(self):
        self.coordinator.opts[CONF_AZIMUTH_MIN] = 300
        self.coordinator.opts[CONF_AZIMUTH_MAX] = 60  # façade nord
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_COLD))
        self.assertIn("façade à l'ombre", reason)

    def test_open_window_opens_without_sun(self):
        self.weather.state = "cloudy"
        self.now = self.now.replace(hour=11)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_OPEN))
        self.assertTrue(self.coordinator._diag["froid"]["dans_plage_ouverte"])
        self.now = self.now.replace(hour=15)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))

    def test_custom_open_window(self):
        self.weather.state = "cloudy"
        self.coordinator.opts[CONF_COLD_OPEN_START] = "09:30:00"
        self.coordinator.opts[CONF_COLD_OPEN_END] = "16:00:00"
        self.assertEqual(self.evaluate(), (100, RULE_COLD_OPEN))

    def test_open_window_overrides_dark_lux(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.states["sensor.lux"] = SimpleNamespace(state="5")
        self.coordinator._day = False
        self.weather.state = "rainy"
        self.now = self.now.replace(hour=12)
        target, rule, _ = self.coordinator._evaluate()
        self.assertEqual((target, rule), (100, RULE_COLD_OPEN))

    def test_disabled_open_window_keeps_covers_closed(self):
        self.coordinator.opts[CONF_COLD_OPEN_ENABLED] = False
        self.weather.state = "cloudy"
        self.now = self.now.replace(hour=12)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))
        self.assertFalse(self.coordinator._diag["froid"]["dans_plage_ouverte"])
        self.assertIsNone(self.coordinator._diag["froid"]["plage_ouverte"])

    def test_disabled_open_window_does_not_override_dark_lux(self):
        self.coordinator.opts[CONF_COLD_OPEN_ENABLED] = False
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.states["sensor.lux"] = SimpleNamespace(state="5")
        self.coordinator._day = False
        self.now = self.now.replace(hour=12)
        self.assertEqual(self.evaluate(), (0, RULE_NIGHT))

    def test_open_window_is_on_by_default(self):
        self.coordinator.opts.pop(CONF_COLD_OPEN_ENABLED)
        self.weather.state = "cloudy"
        self.now = self.now.replace(hour=12)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_OPEN))

    def test_open_window_does_not_override_dark_lux_on_mild_day(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.states["sensor.lux"] = SimpleNamespace(state="5")
        self.coordinator._day = False
        self.coordinator._forecast_max = 12
        self.now = self.now.replace(hour=12)
        self.assertEqual(self.evaluate(), (0, RULE_NIGHT))

    def test_cold_mode_is_off_by_default(self):
        self.coordinator.opts.pop(CONF_COLD_ENABLED)
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_hot_day_has_priority_over_cold(self):
        # Seuils qui se chevauchent : la chaleur l'emporte, même dans la plage garantie.
        self.coordinator.opts[CONF_HEAT_THRESHOLD] = 10
        self.coordinator.opts[CONF_COLD_THRESHOLD] = 12
        self.coordinator._forecast_max = 11
        self.sun.attributes["elevation"] = 20
        self.now = self.now.replace(hour=12)
        self.assertEqual(self.evaluate(), (30, RULE_HEAT))

    def test_sunshine_change_must_last_fifteen_minutes(self):
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.weather.state = "cloudy"
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertIsNotNone(self.coordinator._diag["froid"]["changement_prevu"])
        self.now += timedelta(minutes=14)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))

    def test_short_cloud_is_ignored(self):
        self.evaluate()
        self.weather.state = "cloudy"
        self.now += timedelta(minutes=10)
        self.evaluate()
        self.weather.state = "partlycloudy"
        self.now += timedelta(minutes=10)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertNotIn("cold_sun", self.coordinator._since)

    def test_hysteresis_on_forecast(self):
        self.evaluate()
        self.coordinator._forecast_max = 7.5  # au-dessus de 6 °C, sous 8 °C
        self.assertEqual(self.evaluate()[1], RULE_COLD_SUN)
        self.coordinator._forecast_max = 8.5
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.coordinator._forecast_max = 7
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_toggle_off_disables_cold_mode(self):
        self.coordinator.opts[CONF_COLD_ENABLED] = False
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertFalse(self.coordinator._diag["froid"]["active"])
        self.assertFalse(self.coordinator._diag["froid"]["journee_froide"])

    def test_no_forecast_disables_cold_mode(self):
        self.coordinator._forecast_max = None
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_cold_day_closes_at_sunset(self):
        self.now = self.now.replace(hour=17, minute=5)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_NIGHT))
        self.assertIn("(journée froide)", reason)
        self.assertTrue(self.coordinator._diag["plage_horaire"]["fermeture_froid"])

    def test_mild_day_keeps_configured_closing_time(self):
        self.coordinator._forecast_max = 12
        self.now = self.now.replace(hour=17, minute=5)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_cold_day_does_not_delay_opening(self):
        # 7h45 : avant le lever du soleil (8h30) mais dans la plage horaire.
        self.now = self.now.replace(hour=7, minute=45)
        self.coordinator._day = False
        self.sun.attributes.update(azimuth=120, elevation=-3)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))

    def test_upcoming_closing_uses_sunset_today_only(self):
        self.evaluate()
        closings = [
            e for e in self.coordinator._upcoming(self.now) if e["type"] == "fermeture"
        ]
        self.assertEqual(closings[0]["heure"], "2026-12-15T17:00:00+00:00")


if __name__ == "__main__":
    unittest.main()
