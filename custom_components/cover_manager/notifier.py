"""Notifications : fermeture bloquée, volet indisponible, journée chaude ou froide.

Chaque groupe transmet ici le résultat de ses évaluations. Une anomalie qui dure
donne un seul message, commun aux groupes touchés en même temps. Avec Telegram,
ce message est modifié quand la situation évolue, sans nouvel envoi.

Purement informatif : aucune décision n'en dépend.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

import voluptuous as vol

from homeassistant.core import HassJob, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store

from .const import (
    CONF_NOTIFY_BLOCKED,
    CONF_NOTIFY_BLOCKED_DELAY,
    CONF_NOTIFY_MODES,
    CONF_NOTIFY_TARGETS,
    CONF_NOTIFY_UNAVAILABLE,
    CONF_NOTIFY_UNAVAILABLE_DELAY,
    DATA_CENTRAL,
    DATA_NOTIFIER,
    DEFAULTS,
    DOMAIN,
    RULE_COLD,
    RULE_HEAT,
    RULE_NIGHT,
    RULE_PAUSED,
    RULE_WAITING,
)

_LOGGER = logging.getLogger(__name__)

TELEGRAM = "telegram_bot"
# Les groupes sont évalués chacun à leur tour, chaque minute : ce délai réunit
# dans un même message ce qui leur arrive en même temps.
BATCH = 60  # secondes
MAX_ATTEMPTS = 5  # Essais d'envoi, un par lot, si le service échoue.

BLOCKED = "blocked"
UNAVAILABLE = "unavailable"
HEADERS = {
    BLOCKED: ("⚠️ Fermeture bloquée", "✅ Fermeture bloquée : alerte terminée"),
    UNAVAILABLE: ("⚠️ Volet indisponible", "✅ Volet indisponible : alerte terminée"),
}
MODE_TITLES = {
    ("heat", True): "🌡️ Journée chaude",
    ("heat", False): "🌤️ Fin de la journée chaude",
    ("cold", True): "❄️ Journée froide",
    ("cold", False): "🌤️ Fin de la journée froide",
}
RULE_NAMES = {RULE_NIGHT: "nuit", RULE_HEAT: "chaleur", RULE_COLD: "froid"}
# Situations de passage : on attend leur issue avant de clore une alerte.
UNSETTLED = {"ordre_envoye", "en_mouvement", "en_attente", "indisponible"}


def _number(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0").replace(".", ",")


class Notifier:
    """Alertes de tous les groupes, conservées d'un redémarrage à l'autre."""

    def __init__(self, hass: HomeAssistant, store: Store, stored: dict) -> None:
        self._hass = hass
        self._store = store
        # Messages dont une alerte est en cours ou qui restent à envoyer.
        self._messages: list[dict] = stored.get("messages", [])
        # Dernier état connu (chaud, froid) de chaque groupe.
        self._modes: dict[str, dict[str, bool]] = stored.get("modes", {})
        self._since: dict[str, datetime] = {}
        self._new_items: list[dict] = []
        self._new_modes: list[dict] = []
        self._timer = None
        self._lock = asyncio.Lock()

    def _setting(self, key: str):
        return (self._hass.data.get(DATA_CENTRAL) or {}).get(key, DEFAULTS[key])

    def _name(self, entity_id: str) -> str:
        state = self._hass.states.get(entity_id)
        return (state and state.attributes.get("friendly_name")) or entity_id

    # ------------------------------------------------------ observation
    @callback
    def update(
        self, entry_id: str, title: str, enabled: bool, data: dict, now: datetime
    ) -> None:
        """Examine le résultat d'une évaluation d'un groupe."""
        active = enabled and bool(self._setting(CONF_NOTIFY_TARGETS))
        self._watch_modes(entry_id, title, data, active and self._setting(CONF_NOTIFY_MODES))
        if active and self._setting(CONF_NOTIFY_BLOCKED):
            self._watch_blocked(entry_id, title, data, now)
        else:
            self._forget(f"{BLOCKED}|{entry_id}|")
        if active and self._setting(CONF_NOTIFY_UNAVAILABLE):
            self._watch_unavailable(entry_id, title, data, now)
        else:
            self._forget(f"{UNAVAILABLE}|{entry_id}|")

    def _watch_blocked(self, entry_id: str, title: str, data: dict, now: datetime) -> None:
        """Fermeture empêchée par une ouverture, quelle que soit la règle.

        La nuit a sa propre alerte : une fenêtre ouverte depuis l'après-midi
        donne un nouveau message le soir, et non une mise à jour discrète.
        """
        rule, target = data["rule"], data["target"]
        if rule == RULE_WAITING:
            return  # Jour ou nuit encore inconnu : ni nouvelle alerte ni fin d'alerte.
        night = rule == RULE_NIGHT
        key = f"{BLOCKED}|{entry_id}|{'night' if night else 'day'}"
        other = f"{BLOCKED}|{entry_id}|{'day' if night else 'night'}"
        if rule == RULE_PAUSED:
            for each in (key, other):
                self._resolve(each, "automatisme mis en pause")
            return
        self._resolve(other, "la nuit est tombée" if night else "la nuit est terminée")
        item = self._item(key)
        held = [c["entity_id"] for c in data["covers"] if c["statut"] == "fermeture_bloquee"]
        if held:
            since = self._since.setdefault(key, now)
            facts = {
                "covers": held, "openings": [self._name(e) for e in data["blocked_by"]],
                "rule": rule, "target": target,
            }
            if item is not None:
                if any(item[k] != v for k, v in facts.items()):
                    item.update(facts)
                    self._schedule()
            elif now - since >= timedelta(minutes=self._setting(CONF_NOTIFY_BLOCKED_DELAY)):
                self._add(key, BLOCKED, title, since, facts)
            return
        if item is None:
            self._since.pop(key, None)
            return
        if target > item["target"]:
            self._resolve(key, f"fermeture plus nécessaire depuis {now:%H:%M}")
            return
        states = [c["statut"] for c in data["covers"] if c["entity_id"] in item["covers"]]
        if not UNSETTLED.intersection(states):
            done = all(s == "a_la_cible" for s in states)
            outcome = ("volets fermés" if target == 0 else f"volets à {target} %") if done \
                else "plus de blocage"
            self._resolve(key, f"{outcome} à {now:%H:%M}")

    def _watch_unavailable(
        self, entry_id: str, title: str, data: dict, now: datetime
    ) -> None:
        prefix = f"{UNAVAILABLE}|{entry_id}|"
        covers = {c["entity_id"]: c["statut"] for c in data["covers"]}
        for key in self._keys(prefix):
            if data["rule"] == RULE_PAUSED:
                self._resolve(key, "automatisme mis en pause")
            elif key.removeprefix(prefix) not in covers:
                self._resolve(key, "retiré du groupe")
        if data["rule"] == RULE_PAUSED:
            return
        delay = timedelta(minutes=self._setting(CONF_NOTIFY_UNAVAILABLE_DELAY))
        for entity_id, status in covers.items():
            key = prefix + entity_id
            if status != "indisponible":
                self._resolve(key, f"répond à nouveau depuis {now:%H:%M}")
                continue
            since = self._since.setdefault(key, now)
            if self._item(key) is None and now - since >= delay:
                self._add(key, UNAVAILABLE, title, since, {"name": self._name(entity_id)})

    def _watch_modes(self, entry_id: str, title: str, data: dict, announce: bool) -> None:
        """Entrées et sorties des journées chaudes et froides.

        La chaleur n'est jugée que de jour : la nuit ne met pas fin à une série
        de journées chaudes. Le froid n'est annoncé que dans la plage horaire :
        un passage nocturne l'est au matin. Une mesure absente ne change rien.
        """
        details = data["details"]
        if not details:
            return  # En pause.
        heat, cold = details["chaleur"], details["froid"]
        observed: dict[str, tuple[bool, str]] = {}
        if heat["evaluee"] and heat["max_prevu"] is not None:
            observed["heat"] = (
                bool(heat["journee_chaude"]),
                f"Maximum prévu {_number(heat['max_prevu'])} °C (seuil {_number(heat['seuil'])} °C)",
            )
        if details["plage_horaire"]["dans_la_plage"] and cold["temperature"] is not None:
            observed["cold"] = (
                bool(cold["journee_froide"]),
                f"{_number(cold['temperature'])} °C dehors (seuil {_number(cold['seuil'])} °C)",
            )
        known = self._modes.setdefault(entry_id, {})
        for mode, source in (("heat", heat), ("cold", cold)):
            if not source["active"]:
                # Désactivée par l'utilisateur : rien à lui apprendre.
                if known.get(mode):
                    known[mode] = False
                    self._save()
                continue
            if mode not in observed:
                continue
            value, info = observed[mode]
            previous = known.get(mode)
            if value == previous:
                continue
            known[mode] = value
            self._save()
            # Premier état connu : il n'y a pas encore de changement à annoncer.
            if announce and previous is not None:
                self._new_modes.append({"mode": mode, "on": value, "title": title, "info": info})
                self._schedule()

    @callback
    def remove(self, entry_id: str) -> None:
        """Groupe supprimé : clôt ses alertes."""
        self._modes.pop(entry_id, None)
        for key in (*self._keys(f"{BLOCKED}|{entry_id}|"), *self._keys(f"{UNAVAILABLE}|{entry_id}|")):
            self._resolve(key, "groupe supprimé")
        self._save()

    # ---------------------------------------------------------- alertes
    def _open_items(self) -> list[dict]:
        items = [*self._new_items, *(i for m in self._messages for i in m["items"])]
        return [i for i in items if not i["resolved"]]

    def _item(self, key: str) -> dict | None:
        return next((i for i in self._open_items() if i["key"] == key), None)

    def _keys(self, prefix: str) -> list[str]:
        return [i["key"] for i in self._open_items() if i["key"].startswith(prefix)]

    def _add(self, key: str, kind: str, title: str, since: datetime, facts: dict) -> None:
        self._new_items.append({
            "key": key, "kind": kind, "title": title, "since": f"{since:%H:%M}",
            "resolved": None, **facts,
        })
        self._schedule()

    def _resolve(self, key: str, outcome: str) -> None:
        self._since.pop(key, None)
        if (item := self._item(key)) is None:
            return
        if item in self._new_items:
            self._new_items.remove(item)  # Réglée avant l'envoi : inutile d'en parler.
            return
        item["resolved"] = outcome
        self._schedule()

    def _forget(self, prefix: str) -> None:
        """Alerte désactivée : plus de suivi, et un message en cours le dit."""
        for key in [k for k in self._since if k.startswith(prefix)]:
            del self._since[key]
        for key in self._keys(prefix):
            self._resolve(key, "alerte désactivée")

    # ------------------------------------------------------------ texte
    def _line(self, item: dict) -> str:
        name = item["title"] + (f", {item['name']}" if "name" in item else "")
        if item["resolved"]:
            return f"{name} : {item['resolved']}"
        if item["kind"] == UNAVAILABLE:
            return f"{name} : ne répond plus depuis {item['since']}"
        many = len(item["covers"]) > 1
        covers = f"{len(item['covers'])} volet{'s' if many else ''} "
        if item["target"] == 0:
            covers += "ne sont pas fermés" if many else "n'est pas fermé"
        else:
            covers += f"ne {'sont' if many else 'est'} pas descendu{'s' if many else ''} à {item['target']} %"
        openings = ", ".join(item["openings"])
        return f"{name} ({RULE_NAMES.get(item['rule'], 'jour')}), depuis {item['since']} : {covers}. Ouvert : {openings}"

    def _render(self, message: dict) -> str:
        if not message["items"]:
            return message["text"]
        pending, done = HEADERS[message["kind"]]
        header = done if all(i["resolved"] for i in message["items"]) else pending
        return "\n".join([header, *(self._line(i) for i in message["items"])])

    def _collect(self) -> None:
        """Transforme les nouveautés en messages : un par type d'alerte ou de changement."""
        def add(**message) -> None:
            self._messages.append({
                "kind": None, "items": [], "text": "", "attempts": 0, "sent": {},
                "targets": list(self._setting(CONF_NOTIFY_TARGETS)), **message,
            })

        for kind in HEADERS:
            if items := [i for i in self._new_items if i["kind"] == kind]:
                add(kind=kind, items=items)
        self._new_items = []
        groups: dict[tuple, list[str]] = {}
        for event in self._new_modes:
            groups.setdefault((event["mode"], event["on"], event["info"]), []).append(event["title"])
        for (mode, on, info), titles in groups.items():
            add(text=f"{MODE_TITLES[mode, on]} : {', '.join(titles)}\n{info}")
        self._new_modes = []

    # ------------------------------------------------------------ envoi
    @callback
    def _schedule(self) -> None:
        if self._timer is None:
            self._timer = async_call_later(
                self._hass, BATCH, HassJob(self._on_timer, cancel_on_shutdown=True)
            )

    async def _on_timer(self, _now) -> None:
        self._timer = None
        await self.async_flush()

    async def async_flush(self) -> None:
        """Envoie les nouveaux messages et met à jour ceux qui ont changé."""
        async with self._lock:
            self._collect()
            remaining = []
            for message in list(self._messages):
                retry = await self._async_deliver(message)
                # La situation a pu changer pendant l'envoi : le message reste à modifier.
                again = retry or self._outdated(message)
                if again:
                    self._schedule()
                if again or any(not i["resolved"] for i in message["items"]):
                    remaining.append(message)
            self._messages = remaining
            self._save()

    def _outdated(self, message: dict) -> bool:
        text = self._render(message)
        return any(s["id"] is not None and s["text"] != text for s in message["sent"].values())

    async def _async_deliver(self, message: dict) -> bool:
        """Envoie ou modifie un message ; vrai s'il reste un envoi à retenter."""
        text = self._render(message)
        failed = False
        for target in message["targets"]:
            sent = message["sent"].get(target)
            try:
                if sent is None:
                    if message["attempts"] >= MAX_ATTEMPTS:
                        continue
                    message["sent"][target] = {"id": await self._async_send(target, text), "text": text}
                elif sent["id"] is not None and sent["text"] != text:
                    sent["text"] = text  # Un seul essai : le message a pu être supprimé.
                    await self._hass.services.async_call(
                        TELEGRAM, "edit_message",
                        {
                            "entity_id": [target], "message_id": sent["id"],
                            "message": text, "parse_mode": "plain_text",
                        },
                        blocking=True,
                    )
            except Exception as err:  # noqa: BLE001 - un service externe ne doit rien bloquer
                _LOGGER.warning("Notification non transmise à %s : %s", target, err)
                failed = failed or sent is None
        if failed:
            message["attempts"] += 1
        return failed and message["attempts"] < MAX_ATTEMPTS

    async def _async_send(self, target: str, text: str) -> int | None:
        """Envoie un message ; retourne son identifiant s'il pourra être modifié."""
        entry = er.async_get(self._hass).async_get(target)
        if entry is not None and entry.platform == TELEGRAM:
            try:
                response = await self._hass.services.async_call(
                    TELEGRAM, "send_message",
                    {"entity_id": [target], "message": text, "parse_mode": "plain_text"},
                    blocking=True, return_response=True,
                )
            except vol.Invalid:
                pass  # Version de Home Assistant sans `entity_id` : envoi simple.
            else:
                chats = (response or {}).get("chats") or [{}]
                return chats[0].get("message_id")
        title, _, body = text.partition("\n")
        await self._hass.services.async_call(
            "notify", "send_message",
            {"entity_id": target, "title": title, "message": body or title},
            blocking=True,
        )
        return None

    async def async_test(self, targets: list[str]) -> dict[str, str]:
        """Envoie un message d'essai ; retourne les erreurs par destinataire."""
        errors = {}
        for target in targets:
            try:
                await self._async_send(
                    target, "🪟 Gestion des volets\nMessage d'essai : les notifications fonctionnent."
                )
            except Exception as err:  # noqa: BLE001 - l'erreur est affichée dans le panneau
                errors[target] = str(err) or type(err).__name__
        return errors

    def _save(self) -> None:
        self._store.async_delay_save(
            lambda: {"messages": self._messages, "modes": self._modes}, 5
        )


async def async_setup_notifier(hass: HomeAssistant) -> None:
    """Charge les alertes en cours ; appelé une seule fois."""
    store: Store = Store(hass, 1, f"{DOMAIN}.notifications")
    hass.data[DATA_NOTIFIER] = notifier = Notifier(hass, store, await store.async_load() or {})
    if notifier._messages:
        notifier._schedule()  # Envoi ou modification interrompu par un redémarrage.
