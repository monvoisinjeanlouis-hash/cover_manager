"""Tests des détails de décision affichés dans le panneau."""

import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components.cover import CoverEntityFeature

from custom_components.cover_manager.const import (
    CONF_LUX_SENSOR,
    DEFAULTS,
    RULE_DAY,
    RULE_PAUSED,
)
from custom_components.cover_manager.coordinator import CoverManagerCoordinator


class DetailsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 10)
        self.cover = SimpleNamespace(
            state="open",
            attributes={
                "current_position": 100,
                "supported_features": CoverEntityFeature.SET_POSITION,
            },
        )
        self.lux = SimpleNamespace(state="600")
        self.states = {"cover.test": self.cover, "sensor.lux": self.lux}
        self.coordinator = SimpleNamespace(
            opts={**DEFAULTS},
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
            "_forecast_problem", "_result", "_record", "_day_periods", "_cover_details", "_sun_time", "_window", "_upcoming", "_light_change", "_night_fallen", "_announced", "_guaranteed", "_cold_openings", "_cold_mornings", "_sun_on_facade", "_evaluate_cold", "_cold_open", "_current_temperature", "_update_cold", "_after_cold_close",
        ):
            method = getattr(CoverManagerCoordinator, name)
            setattr(self.coordinator, name, method.__get__(self.coordinator))
        clock = patch(
            "custom_components.cover_manager.coordinator.dt_util.now",
            side_effect=lambda: self.now,
        )
        clock.start()
        self.addCleanup(clock.stop)

    async def update(self):
        self.coordinator.data = await CoverManagerCoordinator._async_update_data(self.coordinator)
        return self.coordinator.data

    def status(self, data):
        return data["covers"][0]["statut"]

    async def test_schedule_and_day_state_are_reported(self):
        data = await self.update()
        self.assertEqual(data["rule"], RULE_DAY)
        schedule = data["details"]["plage_horaire"]
        self.assertEqual((schedule["ouverture"], schedule["fermeture"]), ("08:00", "20:00"))
        self.assertTrue(schedule["dans_la_plage"])
        self.assertTrue(data["details"]["jour"])
        self.assertEqual(data["since"], self.now.isoformat())
        self.assertEqual(self.status(data), "a_la_cible")

    async def test_rule_since_only_changes_with_rule_or_target(self):
        await self.update()
        start = self.now
        self.now += timedelta(minutes=5)
        data = await self.update()
        self.assertEqual(data["since"], start.isoformat())

    async def test_pending_light_confirmation_is_reported(self):
        self.coordinator.opts[CONF_LUX_SENSOR] = "sensor.lux"
        data = await self.update()
        self.assertEqual(data["details"]["luminosite"]["valeur"], 600)
        confirmation = data["details"]["confirmation"]
        self.assertEqual(confirmation["vers"], "jour")
        self.assertEqual(confirmation["echeance"], (self.now + timedelta(minutes=10)).isoformat())

    async def test_order_sent_then_manual_move(self):
        self.cover.state = "closed"
        self.cover.attributes["current_position"] = 0
        data = await self.update()
        self.assertEqual(self.status(data), "ordre_envoye")
        # Le volet n'a pas bougé (déplacement manuel) : la cible n'est pas renvoyée.
        self.now += timedelta(minutes=3)
        data = await self.update()
        self.assertEqual(self.status(data), "deplace_manuellement")
        self.assertEqual(data["covers"][0]["cible_memorisee"], 100)

    async def test_blocked_unavailable_and_moving_covers(self):
        self.now = self.now.replace(hour=21)
        self.coordinator._windows_open.return_value = ["binary_sensor.door"]
        data = await self.update()
        self.assertEqual(self.status(data), "fermeture_bloquee")
        self.cover.state = "closing"
        self.assertEqual(self.status(await self.update()), "en_mouvement")
        self.cover.state = "unavailable"
        self.assertEqual(self.status(await self.update()), "indisponible")

    async def test_pause_reports_no_order(self):
        self.coordinator.enabled = False
        data = await self.update()
        self.assertEqual((data["rule"], data["details"]), (RULE_PAUSED, {}))
        self.assertEqual(self.status(data), "sans_ordre")
        self.coordinator.hass.services.async_call.assert_not_awaited()

    async def test_unsupported_partial_position(self):
        self.cover.attributes["supported_features"] = CoverEntityFeature.OPEN
        self.coordinator._applied["cover.test"] = 30
        self.assertEqual(
            self.status({"covers": self.coordinator._cover_details(30, [], self.now)}),
            "position_non_geree",
        )
