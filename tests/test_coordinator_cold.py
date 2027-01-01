"""Tests du mode froid (bêta), piloté par la température actuelle et l'ensoleillement."""

import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.cover_manager.const import (
    CONF_AZIMUTH_MAX,
    CONF_AZIMUTH_MIN,
    CONF_CLOSE_TIME,
    CONF_COLD_ENABLED,
    CONF_COLD_LUX,
    CONF_COLD_LUX_HYSTERESIS,
    CONF_COLD_LUX_SENSOR,
    CONF_COLD_MIN_ELEVATION,
    CONF_COLD_SUN_DELAY,
    CONF_COLD_TEMP_DELAY,
    CONF_COLD_HYSTERESIS,
    CONF_SUNNY_CONDITIONS,
    CONF_COLD_OPEN_ENABLED,
    CONF_COLD_OPEN_END,
    CONF_COLD_OPEN_START,
    CONF_HEAT_THRESHOLD,
    CONF_LUX_DELAY,
    CONF_LUX_SENSOR,
    CONF_COLD_THRESHOLD,
    CONF_OPEN_TIME,
    CONF_OUTDOOR_TEMP,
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
        self.weather = SimpleNamespace(state="sunny", attributes={"temperature": 3})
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
            _cold=None,
            _cold_sunny=None,
            _since={},
            _opened_on=None,
            _diag={},
            _sensor_problems={},
            _forecast_max=3,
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
            "_float", "_sustained", "_evaluate", "_sun_time", "_window", "_upcoming", "_light_change", "_night_fallen", "_announced", "_guaranteed", "_cold_openings", "_cold_mornings",
            "_sun_on_facade", "_evaluate_cold", "_cold_open", "_current_temperature", "_update_cold", "_after_cold_close",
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

    def set_temperature(self, value):
        self.weather.attributes["temperature"] = value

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
        self.set_temperature(12)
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
        self.set_temperature(4)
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

    def use_lux(self, value, threshold=20000):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator.opts[CONF_COLD_LUX] = threshold
        self.states["sensor.lux"] = SimpleNamespace(state=str(value))

    def test_lux_threshold_replaces_cloudy_weather(self):
        self.use_lux(25000)
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertEqual(self.coordinator._diag["froid"]["source_ciel"], "luminosite")

    def test_lux_below_threshold_closes_despite_sunny_weather(self):
        self.use_lux(8000)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_COLD))
        self.assertIn("luminosité 8000 lx sous 20000 lx", reason)

    def test_lux_threshold_still_requires_sun_on_facade(self):
        self.use_lux(50000)
        self.coordinator.opts[CONF_AZIMUTH_MIN] = 300
        self.coordinator.opts[CONF_AZIMUTH_MAX] = 60  # façade nord
        self.assertEqual(self.evaluate(), (0, RULE_COLD))

    def test_lux_hysteresis_keeps_sunshine_until_seventy_percent(self):
        self.coordinator.opts[CONF_COLD_OPEN_ENABLED] = False
        self.use_lux(25000)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.states["sensor.lux"].state = "15000"  # sous le seuil, au-dessus de 14 000
        self.now += timedelta(minutes=30)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertNotIn("cold_sun", self.coordinator._since)
        self.states["sensor.lux"].state = "13000"
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.now += timedelta(minutes=15)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))
        # Fermé : il faut de nouveau atteindre le seuil complet, pendant 15 min.
        self.states["sensor.lux"].state = "18000"
        self.now += timedelta(minutes=20)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))
        self.states["sensor.lux"].state = "21000"
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))
        self.now += timedelta(minutes=15)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))

    def test_custom_lux_hysteresis(self):
        self.coordinator.opts[CONF_COLD_OPEN_ENABLED] = False
        self.coordinator.opts[CONF_COLD_LUX_HYSTERESIS] = 50
        self.coordinator.opts[CONF_COLD_SUN_DELAY] = 0
        self.use_lux(25000)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.states["sensor.lux"].state = "11000"  # sous 70 %, au-dessus de 50 %
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertEqual(self.coordinator._diag["froid"]["seuil_soleil_sortie"], 10000)
        self.states["sensor.lux"].state = "9000"
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))

    def test_custom_sunny_conditions(self):
        self.weather.state = "cloudy"
        self.coordinator.opts[CONF_SUNNY_CONDITIONS] = ["sunny", "partlycloudy", "cloudy"]
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))

    def test_custom_cold_min_elevation(self):
        self.coordinator.opts[CONF_COLD_MIN_ELEVATION] = 15
        self.coordinator.opts[CONF_COLD_OPEN_ENABLED] = False
        self.assertEqual(self.evaluate(), (0, RULE_COLD))  # soleil à 12°
        self.assertEqual(self.coordinator._diag["froid"]["elevation_min"], 15)

    def test_unavailable_lux_falls_back_to_weather(self):
        self.use_lux("unavailable")
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertEqual(self.coordinator._diag["froid"]["source_ciel"], "meteo")

    def use_sun_sensor(self, value, threshold=20000):
        self.coordinator.opts[CONF_COLD_LUX_SENSOR] = "sensor.soleil"
        self.coordinator.opts[CONF_COLD_LUX] = threshold
        self.states["sensor.soleil"] = SimpleNamespace(state=str(value))

    def test_sun_sensor_works_without_daynight_lux_sensor(self):
        self.use_sun_sensor(25000)
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        froid = self.coordinator._diag["froid"]
        self.assertEqual(froid["source_ciel"], "luminosite")
        self.assertEqual(froid["capteur_soleil"], "sensor.soleil")
        # Le jour/nuit ne passe pas à la luminosité : fermeture au coucher du soleil.
        self.assertIsNone(self.coordinator._diag.get("luminosite"))

    def test_sun_sensor_takes_priority_over_daynight_sensor(self):
        self.use_lux(50000)
        self.use_sun_sensor(8000)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_COLD))
        self.assertIn("luminosité 8000 lx sous 20000 lx", reason)

    def test_unavailable_sun_sensor_falls_back_to_weather_not_daynight_sensor(self):
        self.use_lux(1000)  # capteur jour/nuit à l'ombre : ne doit pas servir
        self.use_sun_sensor("unavailable")
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertEqual(self.coordinator._diag["froid"]["source_ciel"], "meteo")

    def test_lux_sensor_without_threshold_keeps_weather(self):
        self.use_lux(50000, threshold=None)
        self.weather.state = "cloudy"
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

    def test_first_evaluation_adopts_current_temperature(self):
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        self.assertTrue(self.coordinator._cold)
        self.assertEqual(self.coordinator._diag["froid"]["temperature"], 3)

    def test_forecast_max_no_longer_decides(self):
        # Prévision froide, mais il fait doux maintenant : pas de mode froid.
        self.coordinator._forecast_max = 2
        self.set_temperature(9)
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_entering_cold_must_last_thirty_minutes(self):
        self.weather.state = "cloudy"
        self.set_temperature(8)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.set_temperature(5)
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertIsNotNone(self.coordinator._diag["froid"]["changement_temperature"])
        self.now += timedelta(minutes=29)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate(), (0, RULE_COLD))
        self.assertIsNone(self.coordinator._diag["froid"]["changement_temperature"])

    def test_short_dip_below_threshold_is_ignored(self):
        self.weather.state = "cloudy"
        self.set_temperature(8)
        self.evaluate()
        self.set_temperature(5.5)
        self.now += timedelta(minutes=20)
        self.evaluate()
        self.set_temperature(6.5)
        self.now += timedelta(minutes=20)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertNotIn("cold_temp", self.coordinator._since)

    def test_hysteresis_on_current_temperature(self):
        self.evaluate()
        self.set_temperature(7.5)  # au-dessus de 6 °C, sous 8 °C
        self.now += timedelta(hours=1)
        self.assertEqual(self.evaluate()[1], RULE_COLD_SUN)
        self.assertNotIn("cold_temp", self.coordinator._since)
        self.set_temperature(8.5)
        self.assertEqual(self.evaluate()[1], RULE_COLD_SUN)
        self.now += timedelta(minutes=30)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.set_temperature(7)  # retour sous 8 °C, mais pas sous 6 °C
        self.now += timedelta(hours=1)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_custom_cold_hysteresis_and_delay(self):
        self.coordinator.opts[CONF_COLD_HYSTERESIS] = 0.5
        self.coordinator.opts[CONF_COLD_TEMP_DELAY] = 5
        self.evaluate()
        self.set_temperature(6.8)  # au-dessus de 6,5 °C
        self.now += timedelta(minutes=1)
        self.assertEqual(self.evaluate()[1], RULE_COLD_SUN)
        self.assertEqual(self.coordinator._diag["froid"]["seuil_sortie"], 6.5)
        self.now += timedelta(minutes=5)
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_missing_temperature_keeps_cold_state(self):
        self.evaluate()
        self.weather.attributes.pop("temperature")
        self.now += timedelta(hours=1)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual(rule, RULE_COLD_SUN)
        self.assertIn("température indisponible", reason)

    def test_evening_warmup_does_not_reopen_after_cold_sunset_close(self):
        self.evaluate()
        self.now = self.now.replace(hour=17, minute=10)
        self.assertEqual(self.evaluate()[1], RULE_NIGHT)
        self.set_temperature(10)
        self.now += timedelta(hours=1)
        self.assertEqual(self.evaluate()[1], RULE_NIGHT)
        self.assertTrue(self.coordinator._cold)
        self.assertTrue(self.coordinator._diag["froid"]["maintien_soir"])

    def test_toggle_off_disables_cold_mode(self):
        self.coordinator.opts[CONF_COLD_ENABLED] = False
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertFalse(self.coordinator._diag["froid"]["active"])
        self.assertFalse(self.coordinator._diag["froid"]["journee_froide"])

    def test_no_weather_entity_disables_cold_mode(self):
        self.coordinator.opts[CONF_WEATHER] = None
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertFalse(self.coordinator._diag["froid"]["journee_froide"])

    def test_outdoor_sensor_has_priority_over_weather(self):
        self.coordinator.opts[CONF_OUTDOOR_TEMP] = "sensor.outdoor"
        self.states["sensor.outdoor"] = SimpleNamespace(state="9")
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        froid = self.coordinator._diag["froid"]
        self.assertEqual((froid["temperature"], froid["source"]), (9, "sonde"))

    def test_unavailable_outdoor_sensor_falls_back_to_weather(self):
        self.coordinator.opts[CONF_OUTDOOR_TEMP] = "sensor.outdoor"
        self.states["sensor.outdoor"] = SimpleNamespace(state="unavailable")
        self.assertEqual(self.evaluate(), (100, RULE_COLD_SUN))
        froid = self.coordinator._diag["froid"]
        self.assertEqual((froid["temperature"], froid["source"]), (3, "meteo"))

    def test_outdoor_sensor_alone_does_not_enable_cold_mode(self):
        # L'entité météo est obligatoire, même avec une sonde extérieure.
        self.coordinator.opts[CONF_WEATHER] = None
        self.coordinator.opts[CONF_OUTDOOR_TEMP] = "sensor.outdoor"
        self.states["sensor.outdoor"] = SimpleNamespace(state="2")
        self.assertEqual(self.evaluate(), (100, RULE_DAY))
        self.assertFalse(self.coordinator._diag["froid"]["journee_froide"])

    def test_no_temperature_at_startup_is_not_cold(self):
        self.weather.attributes.pop("temperature")
        self.weather.state = "cloudy"
        self.assertEqual(self.evaluate(), (100, RULE_DAY))

    def test_cold_day_closes_at_sunset(self):
        self.now = self.now.replace(hour=17, minute=5)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual((target, rule), (0, RULE_NIGHT))
        self.assertIn("(journée froide)", reason)
        self.assertTrue(self.coordinator._diag["plage_horaire"]["fermeture_froid"])

    def test_lux_sensor_has_priority_over_cold_sunset(self):
        # Avec un capteur, le coucher du soleil n'avance pas la fermeture :
        # il fait encore clair à 17:05, les volets suivent la règle de jour.
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.states["sensor.lux"] = SimpleNamespace(state="800")
        self.weather.state = "cloudy"
        self.now = self.now.replace(hour=17, minute=5)
        target, rule, reason = self.coordinator._evaluate()
        self.assertEqual(rule, RULE_COLD)
        self.assertNotIn("(journée froide)", reason)
        self.assertFalse(self.coordinator._diag["plage_horaire"]["fermeture_froid"])
        self.assertEqual(self.coordinator._diag["plage_horaire"]["fermeture"], "20:00")

    def test_lux_night_holds_cold_mode_until_tomorrow(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        self.coordinator.opts[CONF_LUX_DELAY] = 0
        lux = SimpleNamespace(state="800")
        self.states["sensor.lux"] = lux
        self.evaluate()
        lux.state = "0"
        self.now = self.now.replace(hour=17, minute=30)
        self.assertEqual(self.evaluate()[1], RULE_NIGHT)
        self.set_temperature(10)
        self.now += timedelta(hours=1)
        self.assertEqual(self.evaluate()[1], RULE_NIGHT)
        self.assertTrue(self.coordinator._cold)
        self.assertTrue(self.coordinator._diag["froid"]["maintien_soir"])

    def test_mild_day_keeps_configured_closing_time(self):
        self.set_temperature(12)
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
