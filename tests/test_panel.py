"""Tests de l'API WebSocket du panneau de gestion."""

import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import Unauthorized

from custom_components.cover_manager import panel
from custom_components.cover_manager.config_flow import CoverManagerConfigFlow
from custom_components.cover_manager.const import DOMAIN


class PanelWebSocketTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(
            entry_id="abc",
            domain=DOMAIN,
            title="Salon",
            state=ConfigEntryState.LOADED,
            data={"covers": ["cover.a"]},
            options={},
            runtime_data=SimpleNamespace(
                opts={"covers": ["cover.a"], "open_time": "08:00:00"},
                reset_applied=Mock(),
                async_refresh=AsyncMock(),
            ),
        )
        self.config_entries = SimpleNamespace(
            async_get_entry=Mock(side_effect=lambda eid: self.entry if eid == "abc" else None),
            async_entries=Mock(return_value=[self.entry]),
            async_update_entry=Mock(),
        )
        self.hass = SimpleNamespace(config_entries=self.config_entries, data={})
        self.connection = SimpleNamespace(
            user=SimpleNamespace(is_admin=True),
            send_result=Mock(),
            send_error=Mock(),
        )

    def update(self, **msg):
        panel.ws_update_entry(
            self.hass, self.connection,
            {"id": 1, "type": f"{DOMAIN}/entries/update", "entry_id": "abc", **msg},
        )

    def test_update_validates_and_saves_options(self):
        self.update(
            title="Chambre",
            options={"covers": ["cover.a"], "open_time": "07:30:00", "close_time": "21:00:00"},
        )
        self.connection.send_error.assert_not_called()
        kwargs = self.config_entries.async_update_entry.call_args.kwargs
        self.assertEqual(kwargs["title"], "Chambre")
        self.assertEqual(kwargs["options"]["open_time"], "07:30:00")
        # Les valeurs par défaut sont complétées comme dans le formulaire natif.
        self.assertEqual(kwargs["options"]["lux_open"], 500)

    def test_update_rejects_invalid_options(self):
        self.update(options={"covers": ["cover.a"], "open_time": "nope", "close_time": "21:00:00"})
        self.config_entries.async_update_entry.assert_not_called()
        self.assertEqual(self.connection.send_error.call_args.args[1], "invalid_format")

    def test_update_unknown_entry(self):
        self.update(entry_id="zzz", options={})
        self.assertEqual(self.connection.send_error.call_args.args[1], "not_found")

    def test_list_entries_exposes_entities(self):
        registry = SimpleNamespace(
            async_get_entity_id=Mock(side_effect=lambda dom, _p, uid: f"{dom}.{uid}")
        )
        with patch.object(panel.er, "async_get", return_value=registry):
            panel.ws_list_entries(self.hass, self.connection, {"id": 2, "type": f"{DOMAIN}/entries"})
        (result,) = self.connection.send_result.call_args.args[1]
        self.assertEqual(result["switch_entity"], "switch.abc_enabled")
        self.assertEqual(result["sensor_entity"], "sensor.abc_rule")
        self.assertEqual(result["state"], "loaded")
        self.assertEqual(result["options"]["open_time"], "08:00:00")

    async def test_reapply_forgets_targets_and_refreshes(self):
        # Fonction asynchrone d'origine, sans l'ordonnancement en tâche de fond.
        handler = inspect.unwrap(panel.ws_reapply)
        await handler(
            self.hass, self.connection, {"id": 3, "type": f"{DOMAIN}/reapply", "entry_id": "abc"}
        )
        self.entry.runtime_data.reset_applied.assert_called_once()
        self.entry.runtime_data.async_refresh.assert_awaited_once()

    def test_update_refuses_group_without_cover(self):
        self.update(options={"covers": [], "open_time": "08:00:00", "close_time": "21:00:00"})
        self.config_entries.async_update_entry.assert_not_called()
        self.assertEqual(self.connection.send_error.call_args.args[1], "invalid_format")

    def test_update_reloads_group_that_failed_to_load(self):
        self.entry.state = ConfigEntryState.SETUP_ERROR
        self.config_entries.async_schedule_reload = Mock()
        self.update(options={"covers": ["cover.b"], "open_time": "08:00:00", "close_time": "21:00:00"})
        self.config_entries.async_schedule_reload.assert_called_once_with("abc")

    async def create(self, **msg):
        handler = inspect.unwrap(panel.ws_create_entry)
        await handler(self.hass, self.connection, {"id": 4, "type": f"{DOMAIN}/entries/create", **msg})

    async def test_create_starts_flow_with_validated_options(self):
        new_entry = SimpleNamespace(entry_id="new", title="Étage")
        self.config_entries.flow = SimpleNamespace(
            async_init=AsyncMock(
                return_value={"type": FlowResultType.CREATE_ENTRY, "result": new_entry}
            )
        )
        await self.create(title="Étage", options={"covers": ["cover.b", "cover.c"]})
        self.connection.send_error.assert_not_called()
        self.connection.send_result.assert_called_once_with(4, {"entry_id": "new"})
        args, kwargs = self.config_entries.flow.async_init.call_args
        self.assertEqual(args, (DOMAIN,))
        self.assertEqual(kwargs["context"], {"source": "panel"})
        self.assertEqual(kwargs["data"]["title"], "Étage")
        options = kwargs["data"]["options"]
        self.assertEqual(options["covers"], ["cover.b", "cover.c"])
        # Valeurs par défaut complétées pour les options non fournies.
        self.assertEqual(options["open_time"], "08:00:00")

    async def test_create_requires_a_cover(self):
        self.config_entries.flow = SimpleNamespace(async_init=AsyncMock())
        await self.create(title="Vide", options={"covers": []})
        self.config_entries.flow.async_init.assert_not_awaited()
        self.assertEqual(self.connection.send_error.call_args.args[1], "invalid_format")

    async def test_delete_removes_entry(self):
        self.config_entries.async_remove = AsyncMock(return_value={})
        handler = inspect.unwrap(panel.ws_delete_entry)
        await handler(self.hass, self.connection, {"id": 5, "type": f"{DOMAIN}/entries/delete", "entry_id": "abc"})
        self.config_entries.async_remove.assert_awaited_once_with("abc")
        self.connection.send_result.assert_called_once_with(5)

    async def test_delete_unknown_entry(self):
        self.config_entries.async_remove = AsyncMock()
        handler = inspect.unwrap(panel.ws_delete_entry)
        await handler(self.hass, self.connection, {"id": 6, "type": f"{DOMAIN}/entries/delete", "entry_id": "zzz"})
        self.config_entries.async_remove.assert_not_awaited()
        self.assertEqual(self.connection.send_error.call_args.args[1], "not_found")

    async def test_config_flow_panel_step_creates_entry_with_options(self):
        flow = CoverManagerConfigFlow()
        flow.async_create_entry = Mock(return_value={"type": "create_entry"})
        options = {"covers": ["cover.a"], "open_time": "08:00:00"}
        await flow.async_step_panel({"title": "Salon", "options": options})
        flow.async_create_entry.assert_called_once_with(
            title="Salon", data={"covers": ["cover.a"]}, options=options
        )

    def test_non_admin_is_refused(self):
        self.connection.user.is_admin = False
        with self.assertRaises(Unauthorized):
            self.update(options={})
        self.config_entries.async_update_entry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
