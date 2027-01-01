"""Tests des transitions jour/nuit et des interruptions de luminosité."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components.cover import CoverEntityFeature

from custom_components.cover_manager.const import (
    CONF_LUX_DELAY,
    CONF_LUX_SENSOR,
    DEFAULTS,
    RULE_DAY,
    RULE_NIGHT,
    RULE_WAITING,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class DayNightTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 17)
        self.lux = SimpleNamespace(state="unavailable")
        self.cover = SimpleNamespace(
            state="closed",
            attributes={
                "current_position": 0,
                "supported_features": CoverEntityFeature.SET_POSITION,
            },
        )
        self.states = {"sensor.lux": self.lux, "cover.test": self.cover}
        self.coordinator = SimpleNamespace(
            opts={**DEFAULTS, CONF_LUX_SENSOR: "sensor.lux"},
            entry=SimpleNamespace(title="Salon"),
            enabled=True,
            data=None,
            covers=["cover.test"],
            hass=SimpleNamespace(
                config=SimpleNamespace(latitude=48.85, longitude=2.35, elevation=35),
                states=SimpleNamespace(get=self.states.get),
                services=SimpleNamespace(async_call=AsyncMock()),
            ),
            _day=False,
            _heat=False,
            _cold=False,
            _cold_sunny=None,
            _since={},
            _sent={},
            _diag={},
            _rule_since=None,
            _applied={},
            _sensor_problems={},
            _forecast_max=None,
            _forecast_date=None,
            _forecast_fetched=None,
            _windows_open=Mock(return_value=[]),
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
            "_float", "_sustained", "_evaluate", "_apply", "_async_refresh_forecast",
            "_forecast_problem", "_result", "_record", "_day_periods", "_cover_details", "_sun_time", "_window",
            "_upcoming", "_light_change", "_night_fallen", "_announced", "_guaranteed", "_cold_openings", "_cold_mornings", "_sun_on_facade", "_evaluate_cold", "_cold_open", "_current_temperature", "_update_cold", "_after_cold_close",
        ):
            method = getattr(CoverManagerCoordinator, name)
            setattr(self.coordinator, name, method.__get__(self.coordinator))
        clock = patch(
            "custom_components.cover_manager.coordinator.dt_util.now",
            side_effect=lambda: self.now,
        )
        clock.start()
        self.addCleanup(clock.stop)

    def evaluate(self):
        return self.coordinator._evaluate()

    def assert_night(self):
        target, rule, _ = self.evaluate()
        self.assertEqual((target, rule), (0, RULE_NIGHT))

    def assert_day(self):
        target, rule, _ = self.evaluate()
        self.assertEqual((target, rule), (100, RULE_DAY))

    async def test_restart_with_unusable_lux_never_opens_closed_cover(self):
        for value in (None, "unavailable", "unknown", "invalid", "nan", "inf", "-inf"):
            with self.subTest(value=value):
                if value is None:
                    self.states.pop("sensor.lux", None)
                else:
                    self.lux.state = value
                    self.states["sensor.lux"] = self.lux
                self.coordinator._day = False
                self.coordinator._applied.clear()
                data = await CoverManagerCoordinator._async_update_data(self.coordinator)
                self.assertEqual((data["target"], data["rule"]), (0, RULE_NIGHT))
                self.assertIn("indisponible", data["reason"])
                self.coordinator.hass.services.async_call.assert_not_awaited()

    async def test_recovery_at_night_does_not_open_then_daylight_waits_full_delay(self):
        self.assert_night()
        self.now += timedelta(minutes=20)
        self.lux.state = "50"
        self.assert_night()
        self.lux.state = "600"
        self.assert_night()
        self.now += timedelta(minutes=9, seconds=59)
        self.assert_night()
        self.now += timedelta(seconds=1)
        data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        self.assertEqual((data["target"], data["rule"]), (100, RULE_DAY))
        self.coordinator.hass.services.async_call.assert_awaited_once_with(
            "cover", "set_cover_position",
            {"entity_id": "cover.test", "position": 100}, blocking=False,
        )

    async def test_no_sensor_still_uses_schedule_without_delay(self):
        for value in (None, ""):
            with self.subTest(value=value):
                self.coordinator.opts[CONF_LUX_SENSOR] = value
                self.coordinator._day = False
                self.assert_day()
                self.now = self.now.replace(hour=21)
                self.assert_night()
                self.now = self.now.replace(hour=17)

    async def test_missing_lux_resets_bright_confirmation(self):
        self.lux.state = "600"
        self.assert_night()
        self.now += timedelta(minutes=9)
        self.lux.state = "unavailable"
        self.assert_night()
        self.now += timedelta(minutes=1)
        self.lux.state = "600"
        self.assert_night()
        self.now += timedelta(minutes=10)
        self.assert_day()

    async def test_missing_lux_keeps_day_and_resets_dark_confirmation(self):
        self.coordinator._day = True
        self.lux.state = "50"
        self.assert_day()
        self.now += timedelta(minutes=9)
        self.lux.state = "unavailable"
        self.assert_day()
        self.now += timedelta(minutes=1)
        self.lux.state = "50"
        self.assert_day()
        self.now += timedelta(minutes=10)
        self.assert_night()

    async def test_unavailable_lux_does_not_prevent_scheduled_closing(self):
        self.coordinator._day = True
        self.coordinator._heat = True
        self.now = self.now.replace(hour=20)
        self.assert_night()
        self.assertFalse(self.coordinator._heat)
        self.assertEqual(self.coordinator._since, {})

    async def test_unavailable_lux_never_becomes_day_after_waiting(self):
        self.assert_night()
        self.now += timedelta(hours=1)
        self.assert_night()
        self.assertEqual(self.coordinator._since, {})

    async def test_equal_thresholds_do_not_trigger_transitions(self):
        self.lux.state = "500"
        self.assert_night()
        self.now += timedelta(minutes=10)
        self.assert_night()
        self.coordinator._day = True
        self.lux.state = "200"
        self.assert_day()
        self.now += timedelta(minutes=10)
        self.assert_day()

    async def test_each_day_night_transition_requires_a_new_confirmation(self):
        self.lux.state = "600"
        self.assert_night()
        self.now += timedelta(minutes=10)
        self.assert_day()
        for _ in range(2):
            self.lux.state = "50"
            self.assert_day()
            self.now += timedelta(minutes=10)
            self.assert_night()
            self.lux.state = "600"
            self.assert_night()
            self.now += timedelta(minutes=10)
            self.assert_day()

    async def test_valid_brightness_with_zero_delay_opens_immediately(self):
        self.coordinator.opts[CONF_LUX_DELAY] = 0
        self.assert_night()
        self.lux.state = "600"
        self.assert_day()

    async def assert_waiting_without_commands(self):
        data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        self.assertEqual((data["target"], data["rule"]), (None, RULE_WAITING))
        self.coordinator.hass.services.async_call.assert_not_awaited()
        self.assertEqual(self.coordinator._applied, {})

    async def test_startup_never_moves_open_closed_or_partial_covers_without_light(self):
        for position in (0, 30, 100):
            for value in (None, "unavailable", "unknown", "invalid", "nan", "inf", "-inf"):
                with self.subTest(position=position, value=value):
                    self.coordinator._day = None
                    self.cover.attributes["current_position"] = position
                    self.cover.state = "closed" if position == 0 else "open"
                    if value is None:
                        self.states.pop("sensor.lux", None)
                    else:
                        self.lux.state = value
                        self.states["sensor.lux"] = self.lux
                    await self.assert_waiting_without_commands()

    async def test_startup_in_daylight_does_not_close_before_day_confirmation(self):
        self.coordinator._day = None
        self.cover.state = "open"
        self.cover.attributes["current_position"] = 100
        await self.assert_waiting_without_commands()
        self.now += timedelta(minutes=20)
        self.lux.state = "600"
        await self.assert_waiting_without_commands()
        self.now += timedelta(minutes=9, seconds=59)
        await self.assert_waiting_without_commands()
        self.now += timedelta(seconds=1)
        data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        self.assertEqual((data["target"], data["rule"]), (100, RULE_DAY))
        self.coordinator.hass.services.async_call.assert_not_awaited()
        self.assertEqual(self.coordinator._applied, {"cover.test": 100})

    async def test_startup_closes_only_after_full_night_confirmation(self):
        self.coordinator._day = None
        self.cover.state = "open"
        self.cover.attributes["current_position"] = 100
        self.lux.state = "50"
        await self.assert_waiting_without_commands()
        self.now += timedelta(minutes=9, seconds=59)
        await self.assert_waiting_without_commands()
        self.now += timedelta(seconds=1)
        data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        self.assertEqual((data["target"], data["rule"]), (0, RULE_NIGHT))
        self.coordinator.hass.services.async_call.assert_awaited_once_with(
            "cover", "set_cover_position",
            {"entity_id": "cover.test", "position": 0}, blocking=False,
        )

    async def test_startup_waits_between_thresholds_and_at_equal_thresholds(self):
        self.coordinator._day = None
        for value in ("200", "350", "500"):
            self.lux.state = value
            await self.assert_waiting_without_commands()
            self.now += timedelta(minutes=11)
            await self.assert_waiting_without_commands()

    async def test_startup_resets_confirmation_when_measurement_is_interrupted(self):
        for value in ("50", "600"):
            with self.subTest(value=value):
                self.coordinator._day = None
                self.coordinator._since.clear()
                self.lux.state = value
                await self.assert_waiting_without_commands()
                self.now += timedelta(minutes=9)
                self.lux.state = "unavailable"
                await self.assert_waiting_without_commands()
                self.assertEqual(self.coordinator._since, {})
                self.now += timedelta(minutes=1)
                self.lux.state = value
                await self.assert_waiting_without_commands()

    async def test_startup_outside_schedule_closes_even_without_light(self):
        self.coordinator._day = None
        self.now = self.now.replace(hour=20)
        self.cover.state = "open"
        self.cover.attributes["current_position"] = 100
        data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        self.assertEqual((data["target"], data["rule"]), (0, RULE_NIGHT))
        self.coordinator.hass.services.async_call.assert_awaited_once()

    async def test_startup_without_configured_sensor_still_uses_schedule(self):
        self.coordinator._day = None
        self.coordinator.opts.pop(CONF_LUX_SENSOR)
        self.assert_day()

    async def test_startup_with_zero_delay_still_requires_a_valid_measurement(self):
        self.coordinator._day = None
        self.coordinator.opts[CONF_LUX_DELAY] = 0
        await self.assert_waiting_without_commands()
        self.lux.state = "50"
        self.assert_night()
