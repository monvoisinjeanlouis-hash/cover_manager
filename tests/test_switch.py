"""Interrupteurs Journée chaude et Journée froide, propres à chaque groupe."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from custom_components.cover_manager import async_migrate_entry
from custom_components.cover_manager.config_flow import _central_schema
from custom_components.cover_manager.const import (
    CONF_COLD_ENABLED,
    CONF_HEAT_ENABLED,
    CONF_INHERIT_HEAT,
    DATA_CENTRAL,
    INHERITABLE_KEYS,
)
from custom_components.cover_manager.coordinator import resolve_options
from custom_components.cover_manager.switch import CoverManagerOptionSwitch


class _Coordinator:
    """Options effectives recalculées à chaque lecture, comme le coordinateur."""

    def __init__(self, test):
        self._test = test

    @property
    def opts(self):
        entry = self._test.entry
        return resolve_options({**entry.data, **entry.options}, self._test.central)


class OptionSwitchTests(unittest.IsolatedAsyncioTestCase):
    def make(self, key, options=None, central=None):
        self.entry = SimpleNamespace(
            entry_id="abc", title="Salon",
            data={"covers": ["cover.a"]}, options=options or {},
        )
        self.central = central or {}
        switch = CoverManagerOptionSwitch(
            _Coordinator(self), self.entry, key, "Journée froide", "mdi:snowflake"
        )
        self.update = Mock()
        switch.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_update_entry=self.update)
        )
        return switch

    def test_unique_id_and_state_follow_group_option(self):
        switch = self.make(CONF_COLD_ENABLED, options={CONF_COLD_ENABLED: True})
        self.assertEqual(switch.unique_id, "abc_cold_enabled")
        self.assertTrue(switch.is_on)

    def test_defaults_when_option_missing(self):
        self.assertTrue(self.make(CONF_HEAT_ENABLED).is_on)
        self.assertFalse(self.make(CONF_COLD_ENABLED).is_on)

    async def test_turn_on_updates_group_option(self):
        switch = self.make(CONF_COLD_ENABLED, options={"open_time": "07:00:00"})
        await switch.async_turn_on()
        self.update.assert_called_once_with(
            self.entry, options={"open_time": "07:00:00", CONF_COLD_ENABLED: True}
        )

    async def test_no_update_when_unchanged(self):
        switch = self.make(CONF_HEAT_ENABLED)
        await switch.async_turn_on()
        self.update.assert_not_called()

    async def test_works_when_section_is_inherited(self):
        switch = self.make(
            CONF_HEAT_ENABLED,
            options={CONF_INHERIT_HEAT: True, CONF_HEAT_ENABLED: True},
            central={CONF_HEAT_ENABLED: False, "heat_threshold": 30},
        )
        # La valeur du groupe s'applique, pas une éventuelle valeur commune.
        self.assertTrue(switch.is_on)
        await switch.async_turn_off()
        self.update.assert_called_once_with(
            self.entry, options={CONF_INHERIT_HEAT: True, CONF_HEAT_ENABLED: False}
        )


class OwnActivationTests(unittest.TestCase):
    def test_activation_is_never_inherited(self):
        for key in (CONF_HEAT_ENABLED, CONF_COLD_ENABLED):
            self.assertNotIn(key, INHERITABLE_KEYS)
        own = {CONF_INHERIT_HEAT: True, CONF_COLD_ENABLED: True}
        result = resolve_options(own, {CONF_COLD_ENABLED: False, "cold_threshold": 2})
        self.assertTrue(result[CONF_COLD_ENABLED])
        self.assertEqual(result["cold_threshold"], 2)

    def test_central_schema_no_longer_accepts_activation(self):
        self.assertNotIn(CONF_HEAT_ENABLED, _central_schema({})({}))


class MigrationTests(unittest.IsolatedAsyncioTestCase):
    async def migrate(self, options, central, minor=1):
        entry = SimpleNamespace(
            title="Salon", version=1, minor_version=minor,
            data={"covers": ["cover.a"]}, options=options,
        )
        update = Mock()
        hass = SimpleNamespace(
            data={DATA_CENTRAL: central},
            config_entries=SimpleNamespace(async_update_entry=update),
        )
        self.assertTrue(await async_migrate_entry(hass, entry))
        return entry, update

    async def test_inheriting_group_keeps_central_activation(self):
        entry, update = await self.migrate(
            {CONF_INHERIT_HEAT: True, CONF_HEAT_ENABLED: True},
            {CONF_HEAT_ENABLED: False, CONF_COLD_ENABLED: True},
        )
        update.assert_called_once_with(
            entry,
            options={CONF_INHERIT_HEAT: True, CONF_HEAT_ENABLED: False, CONF_COLD_ENABLED: True},
            minor_version=2,
        )

    async def test_inheriting_group_without_central_values_takes_defaults(self):
        entry, update = await self.migrate({CONF_INHERIT_HEAT: True}, {})
        options = update.call_args.kwargs["options"]
        self.assertTrue(options[CONF_HEAT_ENABLED])
        self.assertFalse(options[CONF_COLD_ENABLED])

    async def test_own_section_is_unchanged(self):
        entry, update = await self.migrate(
            {CONF_HEAT_ENABLED: False}, {CONF_HEAT_ENABLED: True},
        )
        update.assert_called_once_with(entry, options={CONF_HEAT_ENABLED: False}, minor_version=2)

    async def test_already_migrated(self):
        _, update = await self.migrate({CONF_INHERIT_HEAT: True}, {}, minor=2)
        update.assert_not_called()


if __name__ == "__main__":
    unittest.main()
