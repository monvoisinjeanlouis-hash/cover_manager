"""Tests de la configuration commune et de l'héritage par section."""

import inspect
import unittest

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.config_entries import ConfigEntryState

# Après Home Assistant, qui remplace voluptuous par sa couche de compatibilité
# (probatio) à son import : importé avant, `vol.Invalid` serait une autre
# classe que celle levée par les schémas de l'intégration.
import voluptuous as vol  # noqa: E402

from custom_components.cover_manager import panel
from custom_components.cover_manager.config_flow import _central_schema, _options_schema
from custom_components.cover_manager.const import (
    ADVANCED_KEYS,
    DATA_CENTRAL,
    DEFAULTS,
    DOMAIN,
    INHERITABLE_KEYS,
)
from custom_components.cover_manager.coordinator import resolve_options

CENTRAL = {
    "open_time": "07:00:00",
    "close_time": "22:00:00",
    "sun_mode": False,
    "lux_sensor": "sensor.lux",
    "lux_open": 800,
    "heat_threshold": 30,
    "min_elevation": 20,
}


class ResolveOptionsTests(unittest.TestCase):
    def test_without_inheritance_group_values_are_kept(self):
        own = {"covers": ["cover.a"], "open_time": "09:00:00", "lux_sensor": "sensor.mine"}
        o = resolve_options(own, CENTRAL)
        self.assertEqual(o["open_time"], "09:00:00")
        self.assertEqual(o["lux_sensor"], "sensor.mine")
        self.assertEqual(o["lux_open"], DEFAULTS["lux_open"])

    def test_inherited_section_takes_central_values(self):
        own = {
            "covers": ["cover.a"], "open_time": "09:00:00", "open_time_weekend": "10:00:00",
            "inherit_schedule": True,
        }
        o = resolve_options(own, CENTRAL)
        self.assertEqual(o["open_time"], "07:00:00")
        self.assertEqual(o["close_time"], "22:00:00")
        # Absente de la configuration commune : l'option du groupe ne s'applique plus.
        self.assertNotIn("open_time_weekend", o)

    def test_only_inherited_sections_are_replaced(self):
        own = {
            "covers": ["cover.a"], "open_time": "09:00:00", "heat_threshold": 25,
            "azimuth_min": 180, "inherit_daynight": True,
        }
        o = resolve_options(own, CENTRAL)
        self.assertEqual(o["lux_sensor"], "sensor.lux")
        self.assertEqual(o["lux_open"], 800)
        # Valeur absente de la configuration commune : valeur par défaut.
        self.assertEqual(o["lux_close"], DEFAULTS["lux_close"])
        self.assertEqual(o["open_time"], "09:00:00")
        self.assertEqual(o["heat_threshold"], 25)
        self.assertEqual(o["azimuth_min"], 180)

    def test_group_specific_settings_are_never_inherited(self):
        for key in ("covers", "azimuth_min", "azimuth_max", "window_sensors"):
            self.assertNotIn(key, INHERITABLE_KEYS)


class SchemaTests(unittest.TestCase):
    def test_group_options_keep_inherit_flags(self):
        options = _options_schema({})({"covers": ["cover.a"], "inherit_heat": True})
        self.assertTrue(options["inherit_heat"])
        self.assertFalse(options["inherit_schedule"])

    def test_central_schema_only_accepts_inheritable_settings(self):
        central = _central_schema({})({"open_time": "07:00:00"})
        self.assertEqual(central["open_time"], "07:00:00")
        self.assertEqual(central["heat_position"], DEFAULTS["heat_position"])
        self.assertNotIn("azimuth_min", central)
        self.assertNotIn("covers", central)

    def test_advanced_settings_always_come_from_central(self):
        own = {"covers": ["cover.a"], "cold_temp_delay": 10}
        resolved = resolve_options(own, {"cold_temp_delay": 45})
        self.assertEqual(resolved["cold_temp_delay"], 45)
        self.assertEqual(resolved["sunny_conditions"], DEFAULTS["sunny_conditions"])
        # Sans valeur commune : la valeur par défaut, jamais celle du groupe.
        self.assertEqual(resolve_options(own, {})["cold_temp_delay"], DEFAULTS["cold_temp_delay"])

    def test_advanced_settings_belong_to_central_only(self):
        group = {k.schema for k in _options_schema({}).schema}
        central = _central_schema({})({})
        for key in ADVANCED_KEYS:
            self.assertNotIn(key, group)
            self.assertEqual(central[key], DEFAULTS[key])
        with self.assertRaises(vol.Invalid):
            _options_schema({})({"covers": ["cover.a"], "cold_hysteresis": 1})


class CentralWebSocketTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        def entry(eid, title, options):
            return SimpleNamespace(
                entry_id=eid, domain=DOMAIN, title=title, state=ConfigEntryState.LOADED,
                data={"covers": ["cover.a"]}, options=options,
            )

        self.inheriting = entry("a", "Salon", {"inherit_schedule": True})
        self.own = entry("b", "Chambre", {"open_time": "09:00:00"})
        self.store = SimpleNamespace(async_save=AsyncMock())
        self.config_entries = SimpleNamespace(
            async_entries=Mock(return_value=[self.inheriting, self.own]),
            async_schedule_reload=Mock(),
        )
        self.hass = SimpleNamespace(
            config_entries=self.config_entries,
            data={
                DATA_CENTRAL: dict(CENTRAL),
                panel.DATA_PANEL: panel.PanelState(
                    store=self.store, show_in_sidebar=True, module_url="x"
                ),
            },
        )
        self.connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=True), send_result=Mock(), send_error=Mock(),
        )

    async def update_central(self, options):
        handler = inspect.unwrap(panel.ws_update_central)
        await handler(
            self.hass, self.connection,
            {"id": 1, "type": f"{DOMAIN}/central/update", "options": options},
        )

    async def test_update_saves_and_reloads_inheriting_groups(self):
        await self.update_central({"open_time": "06:30:00", "close_time": "21:00:00"})
        self.connection.send_error.assert_not_called()
        central = self.hass.data[DATA_CENTRAL]
        self.assertEqual(central["open_time"], "06:30:00")
        # Capteur omis : retiré de la configuration commune.
        self.assertNotIn("lux_sensor", central)
        self.store.async_save.assert_awaited_once_with(
            {"show_in_sidebar": True, "central": central}
        )
        self.config_entries.async_schedule_reload.assert_called_once_with("a")
        result = self.connection.send_result.call_args.args[1]
        self.assertEqual(result["reloaded"], ["Salon"])

    async def test_advanced_change_reloads_every_group(self):
        await self.update_central({**CENTRAL, "cold_temp_delay": 10})
        self.connection.send_error.assert_not_called()
        self.assertEqual(self.hass.data[DATA_CENTRAL]["cold_temp_delay"], 10)
        reloaded = [c.args[0] for c in self.config_entries.async_schedule_reload.call_args_list]
        self.assertEqual(reloaded, ["a", "b"])

    async def test_update_rejects_invalid_values(self):
        await self.update_central({"open_time": "nope", "close_time": "21:00:00"})
        self.assertEqual(self.connection.send_error.call_args.args[1], "invalid_format")
        self.assertEqual(self.hass.data[DATA_CENTRAL], CENTRAL)
        self.store.async_save.assert_not_awaited()

    async def test_sidebar_setting_keeps_central_configuration(self):
        handler = inspect.unwrap(panel.ws_set_settings)
        with patch.object(panel, "async_register_panel", AsyncMock()):
            await handler(
                self.hass, self.connection,
                {"id": 2, "type": f"{DOMAIN}/settings/update", "show_in_sidebar": False},
            )
        self.store.async_save.assert_awaited_once_with(
            {"show_in_sidebar": False, "central": CENTRAL}
        )

    def test_settings_expose_central_configuration(self):
        panel.ws_get_settings(self.hass, self.connection, {"id": 3, "type": f"{DOMAIN}/settings"})
        result = self.connection.send_result.call_args.args[1]
        self.assertEqual(result["central"], CENTRAL)

    def test_list_entries_exposes_own_and_effective_options(self):
        registry = SimpleNamespace(async_get_entity_id=Mock(return_value=None))
        with patch.object(panel.er, "async_get", return_value=registry):
            panel.ws_list_entries(self.hass, self.connection, {"id": 4, "type": f"{DOMAIN}/entries"})
        salon, chambre = self.connection.send_result.call_args.args[1]
        self.assertEqual(salon["options"]["open_time"], DEFAULTS["open_time"])
        self.assertEqual(salon["effective"]["open_time"], "07:00:00")
        self.assertEqual(chambre["effective"]["open_time"], "09:00:00")


if __name__ == "__main__":
    unittest.main()
