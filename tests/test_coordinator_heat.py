"""Tests de la règle chaleur, pilotée par les prévisions météo."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.cover_manager.const import (
    CONF_FORECAST_REFRESH,
    CONF_HEAT_ENABLED,
    CONF_HEAT_HYSTERESIS,
    CONF_HEAT_THRESHOLD,
    CONF_WEATHER,
    DEFAULTS,
    RULE_DAY,
    RULE_HEAT,
    RULE_NIGHT,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class HeatAnticipationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # En matinée, il fait encore frais, mais le soleil atteint la façade.
        self.now = dt_util.as_local(datetime(2026, 7, 15, 8, tzinfo=dt_util.UTC))
        self.sun = SimpleNamespace(attributes={"azimuth": 120, "elevation": 30})
        self.states = {"sun.sun": self.sun}
        self.forecast = [
            {"datetime": self.now.replace(hour=12).isoformat(), "temperature": 32},
            {"datetime": (self.now + timedelta(days=1)).isoformat(), "temperature": 24},
        ]
        self.services = SimpleNamespace(async_call=AsyncMock(side_effect=self._service))
        self.coordinator = SimpleNamespace(
            opts={**DEFAULTS, CONF_WEATHER: "weather.home"},
            entry=SimpleNamespace(title="Salon"),
            enabled=True,
            data=None,
            covers=[],
            hass=SimpleNamespace(
                config=SimpleNamespace(latitude=48.85, longitude=2.35, elevation=35),
                states=SimpleNamespace(get=self.states.get), services=self.services,
            ),
            _day=True,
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

    async def _service(self, domain, service, data, **kwargs):
        if isinstance(self.forecast, Exception):
            raise self.forecast
        return {data["entity_id"]: {"forecast": self.forecast}}

    async def update(self):
        return await CoverManagerCoordinator._async_update_data(self.coordinator)

    def forecast_calls(self):
        return [c for c in self.services.async_call.await_args_list if c.args[0] == "weather"]

    async def test_hot_forecast_closes_when_sun_reaches_facade_before_threshold(self):
        data = await self.update()
        self.assertEqual((data["target"], data["rule"]), (30, RULE_HEAT))
        self.assertIn("journée chaude prévue (max 32 °C)", data["reason"])
        self.assertEqual(data["forecast_max"], 32)
        self.services.async_call.assert_any_await(
            "weather", "get_forecasts", {"entity_id": "weather.home", "type": "daily"},
            blocking=True, return_response=True,
        )

    async def test_hot_forecast_waits_for_sun_on_facade(self):
        self.sun.attributes["azimuth"] = 300
        data = await self.update()
        self.assertEqual((data["target"], data["rule"]), (100, RULE_DAY))
        self.sun.attributes["azimuth"] = 120
        data = await self.update()
        self.assertEqual(data["rule"], RULE_HEAT)

    async def test_mild_forecast_keeps_covers_open(self):
        self.forecast[0]["temperature"] = 27.5
        data = await self.update()
        self.assertEqual((data["target"], data["rule"]), (100, RULE_DAY))
        self.forecast[0]["temperature"] = 28
        self.now += timedelta(minutes=30)
        self.assertEqual((await self.update())["rule"], RULE_HEAT)

    async def test_legacy_temperature_sensor_option_is_ignored(self):
        self.coordinator.opts["temp_sensor"] = "sensor.temp"
        self.states["sensor.temp"] = SimpleNamespace(state="40")
        self.forecast[0]["temperature"] = 20
        self.assertEqual((await self.update())["rule"], RULE_DAY)

    async def test_forecast_hysteresis(self):
        await self.update()
        self.forecast[0]["temperature"] = 27  # sous 28 °C mais au-dessus de 26 °C
        self.now += timedelta(minutes=30)
        self.assertEqual((await self.update())["rule"], RULE_HEAT)
        self.forecast[0]["temperature"] = 25.5
        self.now += timedelta(minutes=30)
        self.assertEqual((await self.update())["rule"], RULE_DAY)

    async def test_custom_forecast_hysteresis(self):
        self.coordinator.opts[CONF_HEAT_HYSTERESIS] = 0
        await self.update()
        self.forecast[0]["temperature"] = 27.5
        self.now += timedelta(minutes=30)
        self.assertEqual((await self.update())["rule"], RULE_DAY)

    async def test_custom_forecast_refresh(self):
        self.coordinator.opts[CONF_FORECAST_REFRESH] = 60
        await self.update()
        self.now += timedelta(minutes=59)
        await self.update()
        self.assertEqual(len(self.forecast_calls()), 1)
        self.now += timedelta(minutes=1)
        await self.update()
        self.assertEqual(len(self.forecast_calls()), 2)

    async def test_forecast_is_cached_for_thirty_minutes(self):
        await self.update()
        self.now += timedelta(minutes=29)
        await self.update()
        self.assertEqual(len(self.forecast_calls()), 1)
        self.now += timedelta(minutes=1)
        await self.update()
        self.assertEqual(len(self.forecast_calls()), 2)

    async def test_failed_refresh_keeps_todays_value(self):
        await self.update()
        self.forecast = HomeAssistantError("timeout")
        self.now += timedelta(minutes=30)
        with self.assertLogs("custom_components.cover_manager.coordinator", "WARNING"):
            data = await self.update()
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_HEAT, 32))

    async def test_failed_first_read_is_retried_next_minute(self):
        # Au redémarrage, l'entité météo n'est pas encore chargée.
        self.forecast = HomeAssistantError("did not match any entities")
        with self.assertLogs("custom_components.cover_manager.coordinator", "WARNING"):
            data = await self.update()
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_DAY, None))
        self.assertIn("did not match", data["details"]["prevision"]["probleme"])
        self.forecast = [{"datetime": self.now.replace(hour=12).isoformat(), "temperature": 32}]
        self.now += timedelta(minutes=1)
        data = await self.update()
        self.assertEqual(len(self.forecast_calls()), 2)
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_HEAT, 32))
        self.assertIsNone(data["details"]["prevision"]["probleme"])
        # Une fois la prévision lue, le rythme normal de 30 min reprend.
        self.now += timedelta(minutes=1)
        await self.update()
        self.assertEqual(len(self.forecast_calls()), 2)

    async def test_forecast_without_today_is_ignored(self):
        self.forecast = self.forecast[1:]
        with self.assertLogs("custom_components.cover_manager.coordinator", "WARNING"):
            data = await self.update()
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_DAY, None))

    async def test_previous_day_forecast_is_discarded(self):
        await self.update()
        self.now += timedelta(days=1)
        self.forecast = HomeAssistantError("timeout")
        with self.assertLogs("custom_components.cover_manager.coordinator", "WARNING"):
            data = await self.update()
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_DAY, None))

    async def test_no_weather_entity_keeps_previous_behaviour(self):
        self.coordinator.opts.pop(CONF_WEATHER)
        data = await self.update()
        self.assertEqual((data["rule"], data["forecast_max"]), (RULE_DAY, None))
        self.assertEqual(self.forecast_calls(), [])

    async def test_heat_toggle_off_keeps_covers_open(self):
        self.coordinator.opts[CONF_HEAT_ENABLED] = False
        data = await self.update()
        self.assertEqual((data["target"], data["rule"]), (100, RULE_DAY))
        self.assertFalse(data["details"]["chaleur"]["active"])

    async def test_custom_threshold_and_night_priority(self):
        self.coordinator.opts[CONF_HEAT_THRESHOLD] = 33
        self.assertEqual((await self.update())["rule"], RULE_DAY)
        self.coordinator.opts[CONF_HEAT_THRESHOLD] = 30
        self.now = self.now.replace(hour=21)
        self.assertEqual((await self.update())["rule"], RULE_NIGHT)


if __name__ == "__main__":
    unittest.main()
