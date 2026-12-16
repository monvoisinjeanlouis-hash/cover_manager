"""Tests du mode lever/coucher du soleil, sans capteur de luminosité."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from custom_components.cover_manager.const import (
    CONF_CLOSE_TIME,
    CONF_LUX_SENSOR,
    CONF_OPEN_TIME,
    CONF_SUN_MODE,
    CONF_SUNRISE_OFFSET,
    CONF_SUNSET_OFFSET,
    DEFAULTS,
    RULE_DAY,
    RULE_NIGHT,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class SunModeTests(unittest.TestCase):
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
            _since={},
            _sent={},
            _diag={},
            _rule_since=None,
            _sensor_problems={},
            _forecast_max=None,
        )
        for name in ("_float", "_sustained", "_evaluate", "_sun_time", "_result", "_cover_details"):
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
            side_effect=lambda _hass, event, _date: self.sun[event],
        )
        astral.start()
        self.addCleanup(astral.stop)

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
