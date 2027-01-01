"""Notifications : déclenchement, regroupement, mise à jour et envoi."""

import inspect
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.exceptions import HomeAssistantError

import voluptuous as vol  # noqa: E402 - après Home Assistant (voir test_central)

from custom_components.cover_manager import notifier as module, panel
from custom_components.cover_manager.config_flow import _central_schema, _options_schema
from custom_components.cover_manager.const import (
    CONF_NOTIFY_ENABLED, DATA_CENTRAL, DATA_NOTIFIER, NOTIFY_KEYS, RULE_DAY, RULE_NIGHT,
    RULE_PAUSED, RULE_WAITING,
)
from custom_components.cover_manager.notifier import MAX_ATTEMPTS, Notifier

TELEGRAM, PHONE = "notify.telegram", "notify.phone"


def result(rule=RULE_NIGHT, covers=None, heat=None, cold=None, window=True, target=None):
    """Résultat d'une évaluation ; `heat` et `cold` : (journée chaude ou froide, mesure)."""
    heat_on, fmax = heat or (False, None)
    cold_on, temperature = cold or (False, None)
    return {
        "rule": rule,
        "target": {RULE_DAY: 100, "heat": 30}.get(rule, 0) if target is None else target,
        "covers": [{"entity_id": k, "statut": v} for k, v in (covers or {}).items()],
        "blocked_by": ["binary_sensor.door"],
        "details": {} if rule == RULE_PAUSED else {
            "plage_horaire": {"dans_la_plage": window},
            "chaleur": {"active": True, "evaluee": heat is not None, "max_prevu": fmax,
                        "seuil": 28, "journee_chaude": heat_on},
            "froid": {"active": True, "temperature": temperature, "seuil": 6,
                      "journee_froide": cold_on},
        },
    }


class NotifierCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 21, 30)
        self.calls = []
        self.fail = None
        self.central = {"notify_targets": [TELEGRAM]}

        async def call(domain, service, data, **kwargs):
            if self.fail:
                raise self.fail
            self.calls.append((f"{domain}.{service}", data))
            if kwargs.get("return_response"):
                return {"chats": [{"chat_id": 1, "message_id": 40 + len(self.calls)}]}

        names = {"binary_sensor.door": "Baie", "cover.a": "Volet A"}
        self.hass = SimpleNamespace(
            data={DATA_CENTRAL: self.central},
            services=SimpleNamespace(async_call=call),
            states=SimpleNamespace(get=lambda e: e in names and SimpleNamespace(
                attributes={"friendly_name": names[e]})),
        )
        registry = SimpleNamespace(async_get=lambda e: SimpleNamespace(
            platform="telegram_bot" if e == TELEGRAM else "mobile_app"))
        for target, value in (("er.async_get", Mock(return_value=registry)),
                              ("async_call_later", Mock())):
            patcher = patch.object(module, target.split(".")[0], value) if "." not in target \
                else patch.object(module.er, "async_get", value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.store = SimpleNamespace(async_delay_save=Mock())
        self.notifier = Notifier(self.hass, self.store, {})

    async def step(self, data, minutes=0, group="a", enabled=True, flush=True):
        self.now += timedelta(minutes=minutes)
        self.notifier.update(group, {"a": "Salon", "b": "Chambre"}[group], enabled, data, self.now)
        if flush:
            await self.notifier.async_flush()

    def texts(self):
        return [(name, data["message"]) for name, data in self.calls]


class BlockedTests(NotifierCase):
    HELD = {"cover.a": "fermeture_bloquee", "cover.b": "fermeture_bloquee"}

    async def block(self):
        await self.step(result(covers=self.HELD))
        await self.step(result(covers=self.HELD), 15)

    async def test_one_message_after_the_delay_then_edited(self):
        await self.step(result(covers=self.HELD))
        await self.step(result(covers=self.HELD), 14)
        self.assertEqual(self.calls, [])
        await self.step(result(covers=self.HELD), 1)
        await self.step(result(covers=self.HELD), 60)
        ((service, text),) = self.texts()
        self.assertEqual(service, "telegram_bot.send_message")
        self.assertEqual(text, "⚠️ Fermeture bloquée\n"
                         "Salon (nuit), depuis 21:30 : 2 volets ne sont pas fermés. Ouvert : Baie")
        # Ordre envoyé puis mouvement : on attend que les volets soient fermés.
        await self.step(result(covers={"cover.a": "en_mouvement", "cover.b": "a_la_cible"}))
        self.assertEqual(len(self.calls), 1)
        await self.step(result(covers={"cover.a": "a_la_cible", "cover.b": "a_la_cible"}), 1)
        service, data = self.calls[1]
        self.assertEqual((service, data["message_id"]), ("telegram_bot.edit_message", 41))
        self.assertIn("Salon : volets fermés à 22:46", data["message"])
        # Une nouvelle alerte donne un nouveau message.
        await self.block()
        self.assertEqual(self.calls[-1][0], "telegram_bot.send_message")

    async def test_short_opening_restarts_the_delay(self):
        await self.step(result(covers=self.HELD))
        await self.step(result(covers={"cover.a": "a_la_cible"}), 10)
        await self.step(result(covers=self.HELD), 1)
        await self.step(result(covers=self.HELD), 10)
        self.assertEqual(self.calls, [])

    async def test_daytime_blocking_then_lowered(self):
        for minutes in (0, 15):
            await self.step(result("heat", covers=self.HELD), minutes)
        self.assertIn("Salon (chaleur), depuis 21:30 : 2 volets ne sont pas descendus à 30 %. Ouvert : Baie",
                      self.texts()[0][1])
        await self.step(result("heat", covers={"cover.a": "a_la_cible", "cover.b": "a_la_cible"}), 1)
        self.assertIn("volets à 30 % à 21:46", self.texts()[1][1])

    async def test_closing_no_longer_needed(self):
        for rule, minutes in (("cold", 0), ("cold", 15)):
            await self.step(result(rule, covers=self.HELD), minutes)
        await self.step(result("cold_sun", covers={"cover.a": "a_la_cible"}, target=100), 5)
        self.assertIn("fermeture plus nécessaire depuis 21:50", self.texts()[-1][1])

    async def test_night_sends_its_own_message(self):
        for rule, minutes in (("heat", 0), ("heat", 15), (RULE_NIGHT, 30), (RULE_NIGHT, 15)):
            await self.step(result(rule, covers=self.HELD), minutes)
        self.assertEqual([name.split(".")[1] for name, _ in self.calls],
                         ["send_message", "edit_message", "send_message"])
        self.assertIn("la nuit est tombée", self.texts()[1][1])

    async def test_morning_and_pause_end_the_alert(self):
        for rule, outcome in ((RULE_DAY, "la nuit est terminée"), (RULE_PAUSED, "mis en pause")):
            with self.subTest(rule=rule):
                await self.block()
                await self.step(result(rule, covers={"cover.a": "a_la_cible"}), 1)
                self.assertIn(outcome, self.texts()[-1][1])

    async def test_restart_keeps_the_alert(self):
        await self.block()
        saved = self.store.async_delay_save.call_args.args[0]()
        self.notifier = Notifier(self.hass, self.store, saved)
        await self.step(result(RULE_WAITING, covers={"cover.a": "sans_ordre"}), 1)
        await self.step(result(covers={"cover.a": "indisponible", "cover.b": "indisponible"}), 1)
        await self.step(result(covers=self.HELD), 30)
        self.assertEqual(len(self.calls), 1)

    async def test_groups_share_one_message(self):
        for group in "ab":
            await self.step(result(covers=self.HELD), group=group, flush=False)
        self.now += timedelta(minutes=15)
        for group in "ab":
            await self.step(result(covers=self.HELD), group=group, flush=False)
        await self.notifier.async_flush()
        ((_, text),) = self.texts()
        self.assertIn("Salon", text)
        self.assertIn("Chambre", text)
        await self.step(result(covers={"cover.a": "a_la_cible", "cover.b": "a_la_cible"}), 1)
        self.assertTrue(self.texts()[-1][1].startswith("⚠️"))  # Chambre encore bloquée.

    async def test_muted_group_or_no_recipient_sends_nothing(self):
        for minutes in (0, 60):
            await self.step(result(covers=self.HELD), minutes, enabled=False)
        self.central["notify_targets"] = []
        for minutes in (0, 60):
            await self.step(result(covers=self.HELD), minutes)
        self.assertEqual(self.calls, [])

    async def test_removed_group_closes_its_alert(self):
        await self.block()
        self.notifier.remove("a")
        await self.notifier.async_flush()
        self.assertIn("groupe supprimé", self.texts()[-1][1])


class UnavailableTests(NotifierCase):
    async def test_alert_then_recovery(self):
        gone = {"cover.a": "indisponible", "cover.b": "a_la_cible"}
        await self.step(result(RULE_DAY, covers=gone))
        await self.step(result(RULE_DAY, covers=gone), 29)
        self.assertEqual(self.calls, [])
        await self.step(result(RULE_DAY, covers=gone), 1)
        self.assertIn("Salon, Volet A : ne répond plus depuis 21:30", self.texts()[0][1])
        await self.step(result(RULE_DAY, covers={"cover.a": "a_la_cible"}), 5)
        self.assertIn("répond à nouveau depuis 22:05", self.texts()[1][1])

    async def test_cover_removed_from_group(self):
        for minutes in (0, 30):
            await self.step(result(RULE_DAY, covers={"cover.a": "indisponible"}), minutes)
        await self.step(result(RULE_DAY, covers={"cover.b": "a_la_cible"}))
        self.assertIn("retiré du groupe", self.texts()[1][1])


class ModeTests(NotifierCase):
    async def test_heat_wave_is_announced_once(self):
        await self.step(result(RULE_DAY, heat=(False, 25)))
        self.assertEqual(self.calls, [])  # Premier état connu.
        await self.step(result(RULE_DAY, heat=(True, 31.5)))
        await self.step(result(RULE_NIGHT))  # La nuit, la chaleur n'est pas évaluée.
        await self.step(result(RULE_DAY, heat=(True, 32)))
        await self.step(result(RULE_DAY, heat=(False, None)))  # Prévision absente.
        await self.step(result(RULE_DAY, heat=(False, 24)))
        self.assertEqual([t for _, t in self.texts()], [
            "🌡️ Journée chaude : Salon\nMaximum prévu 31,5 °C (seuil 28 °C)",
            "🌤️ Fin de la journée chaude : Salon\nMaximum prévu 24 °C (seuil 28 °C)",
        ])

    async def test_cold_at_night_is_announced_in_the_morning(self):
        await self.step(result(RULE_DAY, cold=(False, 9)))
        await self.step(result(RULE_NIGHT, cold=(True, 3), window=False))
        self.assertEqual(self.calls, [])
        await self.step(result(RULE_NIGHT, cold=(True, 2), window=True))
        self.assertIn("❄️ Journée froide : Salon\n2 °C dehors", self.texts()[0][1])

    async def test_same_change_in_two_groups_is_one_message(self):
        for state in ((False, 25), (True, 31)):
            for group in "ab":
                await self.step(result(RULE_DAY, heat=state), group=group, flush=False)
        await self.notifier.async_flush()
        ((_, text),) = self.texts()
        self.assertIn("Salon, Chambre", text)

    async def test_mode_switched_off_by_the_user_is_silent(self):
        for state in ((False, 25), (True, 31)):
            await self.step(result(RULE_DAY, heat=state))
        off = result(RULE_DAY, heat=(False, 31))
        off["details"]["chaleur"]["active"] = False
        await self.step(off)
        self.assertEqual(len(self.calls), 1)

    async def test_changes_while_muted_are_not_announced_later(self):
        await self.step(result(RULE_DAY, heat=(False, 25)))
        await self.step(result(RULE_DAY, heat=(True, 31)), enabled=False)
        await self.step(result(RULE_DAY, heat=(True, 31)))
        self.assertEqual(self.calls, [])


class DeliveryTests(NotifierCase):
    async def alert(self):
        for minutes in (0, 30):
            await self.step(result(RULE_DAY, covers={"cover.a": "indisponible"}), minutes)

    async def test_phone_gets_the_alert_but_no_update(self):
        self.central["notify_targets"] = [PHONE]
        await self.alert()
        await self.step(result(RULE_DAY, covers={"cover.a": "a_la_cible"}))
        ((service, data),) = self.calls
        self.assertEqual((service, data["entity_id"]), ("notify.send_message", PHONE))
        self.assertEqual(data["title"], "⚠️ Volet indisponible")

    async def test_failed_sending_is_retried_then_abandoned(self):
        self.fail = HomeAssistantError("hors ligne")
        with self.assertLogs(module._LOGGER, "WARNING"):
            await self.alert()
            self.fail = None
            await self.notifier.async_flush()
            self.assertEqual(len(self.calls), 1)
        self.calls.clear()
        self.fail = HomeAssistantError("hors ligne")
        self.now += timedelta(hours=1)
        with self.assertLogs(module._LOGGER, "WARNING") as logs:
            for minutes in (0, 30):
                await self.step(
                    result(RULE_DAY, covers={"cover.a": "indisponible"}), minutes, group="b")
            for _ in range(MAX_ATTEMPTS + 3):
                await self.notifier.async_flush()
        self.assertEqual(len(logs.output), MAX_ATTEMPTS)

    async def test_test_message_reports_errors(self):
        self.assertEqual(await self.notifier.async_test([TELEGRAM, PHONE]), {})
        self.fail = HomeAssistantError("refusé")
        self.assertEqual(await self.notifier.async_test([PHONE]), {PHONE: "refusé"})
        connection = SimpleNamespace(user=SimpleNamespace(is_admin=True), send_result=Mock())
        self.hass.data[DATA_NOTIFIER] = SimpleNamespace(async_test=AsyncMock(return_value={}))
        await inspect.unwrap(panel.ws_test_notification)(
            self.hass, connection, {"id": 1, "targets": [PHONE]})
        connection.send_result.assert_called_once_with(1, {"errors": {}})


class SchemaTests(unittest.TestCase):
    def test_settings_are_global_except_group_activation(self):
        group = {k.schema for k in _options_schema({}).schema}
        self.assertFalse(NOTIFY_KEYS & group)
        self.assertIn(CONF_NOTIFY_ENABLED, group)
        with self.assertRaises(vol.Invalid):
            _central_schema({})({CONF_NOTIFY_ENABLED: True})

    def test_last_recipient_can_be_removed(self):
        current = {"notify_targets": [TELEGRAM]}
        self.assertEqual(_central_schema(current)(current)["notify_targets"], [TELEGRAM])
        self.assertNotIn("notify_targets", _central_schema(current)({}))


if __name__ == "__main__":
    unittest.main()
