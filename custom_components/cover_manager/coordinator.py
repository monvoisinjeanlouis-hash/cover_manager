"""Moteur de règles : décide de la position cible et pilote les volets."""
from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta
from math import isfinite
from typing import TypeAlias, TypedDict

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import *  # noqa: F403
from .const import (
    DATA_CENTRAL,
    DATA_DAYLIGHT,
    DATA_JOURNAL,
    DATA_NOTIFIER,
    DEFAULTS,
    ADVANCED_KEYS,
    DOMAIN,
    FORECAST_RETRY,
    INHERITABLE_SECTIONS,
)
from .daylight import (
    EVENING,
    MORNING,
    Estimate,
    LightKey,
    facade_intervals,
    get_observer,
    round_time,
)
from .journal import BLOCKED, CLOSING, MANUAL, OPENING

# Un ordre envoyé récemment explique qu'un volet ne soit pas encore à la cible.
ORDER_GRACE = timedelta(minutes=2)

_LOGGER = logging.getLogger(__name__)


def resolve_options(own: dict, central: dict) -> dict:
    """Options effectives d'un groupe : ses propres réglages, complétés par les
    sections héritées de la configuration commune.

    Une section héritée remplace entièrement celle du groupe : une option
    facultative absente de la configuration commune (capteur, horaires du
    week-end…) est aussi absente du résultat.

    Les réglages avancés sont globaux : ils viennent toujours de la
    configuration commune, quelles que soient les options du groupe.
    """
    result = {**DEFAULTS, **own}
    for key in ADVANCED_KEYS:
        result[key] = central.get(key, DEFAULTS[key])
    for flag, keys in INHERITABLE_SECTIONS.items():
        if not own.get(flag):
            continue
        for key in keys:
            if key in central:
                result[key] = central[key]
            elif key in DEFAULTS:
                result[key] = DEFAULTS[key]
            else:
                result.pop(key, None)
    return result


class CoordinatorData(TypedDict):
    """Computed target and diagnostic details shared with the entities."""

    target: int | None
    rule: str
    reason: str
    blocked_by: list[str]
    forecast_max: float | None
    since: str | None
    details: dict
    covers: list[dict]
    journal: list[dict]


CoverManagerConfigEntry: TypeAlias = ConfigEntry["CoverManagerCoordinator"]


class CoverManagerCoordinator(DataUpdateCoordinator[CoordinatorData]):
    """Évalue les règles chaque minute et à chaque changement de capteur."""

    def __init__(self, hass: HomeAssistant, entry: CoverManagerConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(minutes=1),
            config_entry=entry,
            always_update=False,
        )
        self.entry = entry
        self.enabled = True

        # États internes conservés entre les évaluations successives.
        # Ils évitent de basculer jour/nuit ou chaleur au moindre bruit de capteur.
        self._day: bool | None = None
        # Dernier jour où le mode jour a été atteint : une nuit tombée ensuite
        # (soir sombre dans la plage) n'annonce plus d'ouverture avant demain.
        # Conservé d'un démarrage à l'autre (voir `memory`).
        self._opened_on: date | None = None
        self._heat = False
        # Journée froide (bêta), d'après la température actuelle (None : pas
        # encore évaluée), et ensoleillement confirmé de la façade.
        self._cold: bool | None = None
        self._cold_sunny: bool | None = None
        self._since: dict[str, datetime] = {}  # Début des périodes de condition soutenue.
        self._applied: dict[str, int] = {}  # Dernière cible demandée à chaque volet.
        self._sent: dict[str, datetime] = {}  # Heure du dernier ordre envoyé à chaque volet.
        # Anomalie déjà inscrite au journal pour chaque volet : (type, position ou cible).
        self._noted: dict[str, tuple[str, int | None]] = {}
        self._diag: dict = {}  # Détails de la dernière évaluation, pour comprendre la décision.
        self._rule_since: datetime | None = None  # Début de la règle et de la cible actuelles.
        self._sensor_problems: dict[str, str] = {}
        # Température maximale prévue aujourd'hui, pour anticiper une journée chaude.
        self._forecast_max: float | None = None
        self._forecast_date: date | None = None
        self._forecast_fetched: datetime | None = None
        # Périodes de soleil sur la façade, calculées une fois par jour et par réglage.
        self._facade_cache: dict[tuple, list[tuple[datetime, datetime]]] = {}
        self._unsub = None

    # ----------------------------------------------------------- mémoire
    @property
    def memory(self) -> dict:
        """Ce qu'un redémarrage ou un rechargement ne doit pas faire oublier."""
        return {
            "jour_atteint": self._opened_on.isoformat() if self._opened_on else None,
            # Fermés pour le soir d'une journée froide : un redoux ne rouvre pas.
            "soir_froid": bool(self._cold) and self._after_cold_close(dt_util.now()),
        }

    def restore_memory(self, memory: dict) -> None:
        """Reprend `memory`, avant la première évaluation ; ne vaut que le jour même."""
        today = dt_util.now().date()
        if memory.get("jour_atteint") != today.isoformat():
            return
        self._opened_on = today
        if memory.get("soir_froid"):
            self._cold = True

    def _night_fallen(self, now: datetime) -> bool:
        """Vrai quand la nuit est tombée après le jour d'aujourd'hui.

        Après un démarrage, le jour et la nuit sont encore inconnus : une
        lumière en cours de confirmation indique qu'il fait toujours jour.
        """
        if self._day or self._opened_on != now.date():
            return False
        return self._day is False or "bright" not in self._since

    # ------------------------------------------------------------ config
    @property
    def opts(self) -> dict:
        return resolve_options(
            {**self.entry.data, **self.entry.options},
            self.hass.data.get(DATA_CENTRAL) or {},
        )

    @property
    def covers(self) -> list[str]:
        return self.opts.get(CONF_COVERS, [])

    def reset_applied(self) -> None:
        self._applied.clear()
        self._sent.clear()

    # --------------------------------------------------------- listeners
    @callback
    def async_start_listeners(self) -> None:
        o = self.opts
        ids = [o.get(CONF_LUX_SENSOR), o.get(CONF_COLD_LUX_SENSOR), *o.get(CONF_WINDOW_SENSORS, [])]
        ids = list(dict.fromkeys(i for i in ids if i))
        if ids:
            self._unsub = async_track_state_change_event(self.hass, ids, self._on_change)
            _LOGGER.debug("%s : surveillance des capteurs %s", self.entry.title, ids)

    @callback
    def async_stop_listeners(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @callback
    def _on_change(self, _event) -> None:
        _LOGGER.debug(
            "%s : changement du capteur %s, réévaluation demandée",
            self.entry.title, _event.data.get("entity_id"),
        )
        self.hass.async_create_task(self.async_request_refresh())

    # ----------------------------------------------------------- helpers
    def _float(self, entity_id: str | None) -> float | None:
        """Lit un capteur numérique en ignorant les entités absentes ou invalides."""
        if not entity_id:
            return None
        st = self.hass.states.get(entity_id)
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            problem = "absent ou indisponible"
            if self._sensor_problems.get(entity_id) != problem:
                _LOGGER.warning(
                    "%s : capteur %s %s ; sa mesure ne sera pas utilisée",
                    self.entry.title, entity_id, problem,
                )
                self._sensor_problems[entity_id] = problem
            return None
        try:
            value = float(st.state)
        except ValueError:
            problem = "valeur non numérique"
            if self._sensor_problems.get(entity_id) != problem:
                _LOGGER.warning(
                    "%s : capteur %s avec une valeur non numérique (%s) ; "
                    "sa mesure ne sera pas utilisée",
                    self.entry.title, entity_id, st.state,
                )
                self._sensor_problems[entity_id] = problem
            return None
        if not isfinite(value):
            problem = "valeur non finie"
            if self._sensor_problems.get(entity_id) != problem:
                _LOGGER.warning(
                    "%s : capteur %s avec une valeur non finie (%s) ; "
                    "sa mesure ne sera pas utilisée",
                    self.entry.title, entity_id, st.state,
                )
                self._sensor_problems[entity_id] = problem
            return None
        if self._sensor_problems.pop(entity_id, None) is not None:
            _LOGGER.info("%s : capteur %s à nouveau utilisable", self.entry.title, entity_id)
        return value

    def _sustained(self, key: str, cond: bool, minutes: float, now: datetime) -> bool:
        """Vrai si `cond` est vraie depuis au moins `minutes` minutes.

        Chaque clé possède son propre horodatage dans ``_since`` : dès que la
        condition devient fausse, son horodatage est supprimé. Elle doit donc
        rester vraie pendant toute la durée du délai pour être confirmée.
        """
        if not cond:
            self._since.pop(key, None)
            return False
        since = self._since.setdefault(key, now)
        return now - since >= timedelta(minutes=minutes)

    def _windows_open(self) -> list[str]:
        """Retourne les portes ou fenêtres configurées qui sont actuellement ouvertes."""
        return [
            e for e in self.opts.get(CONF_WINDOW_SENSORS, [])
            if (s := self.hass.states.get(e)) and s.state == STATE_ON
        ]

    def _sun_time(self, event: str, offset: float, now: datetime) -> time | None:
        """Heure locale du lever ou du coucher du soleil du jour, décalée de `offset` minutes.

        Retourne None si l'événement n'a pas lieu aujourd'hui (nuit ou jour
        polaire). Un décalage qui sort de la journée est borné à minuit pour
        que la plage reste comprise dans la journée.
        """
        when = get_astral_event_date(self.hass, event, now.date())
        if when is None:
            return None
        local = dt_util.as_local(when + timedelta(minutes=offset))
        if local.date() < now.date():
            return time.min
        if local.date() > now.date():
            return time.max
        return local.time().replace(microsecond=0)

    # -------------------------------------------------------- prévisions
    async def _async_refresh_forecast(self, now: datetime) -> None:
        """Lit la température maximale prévue aujourd'hui, à l'intervalle réglé (30 min par défaut).

        Le résultat est mis en cache : ``_evaluate`` reste synchrone, et une
        prévision momentanément illisible conserve la dernière valeur du jour.
        Après un échec, la lecture est retentée dès la minute suivante : au
        redémarrage, l'entité météo peut ne pas encore être chargée.
        """
        weather = self.opts.get(CONF_WEATHER)
        today = now.date()
        if not weather or self._forecast_date not in (None, today):
            # Option retirée ou nouvelle journée : l'ancienne prévision ne s'applique plus.
            self._forecast_max = None
            self._forecast_date = None
            self._forecast_fetched = None
        if not weather:
            return
        refresh = (
            FORECAST_RETRY if weather in self._sensor_problems
            else self.opts[CONF_FORECAST_REFRESH]
        )
        if self._forecast_fetched and now - self._forecast_fetched < timedelta(minutes=refresh):
            return
        self._forecast_fetched = now
        try:
            response = await self.hass.services.async_call(
                "weather", "get_forecasts",
                {"entity_id": weather, "type": "daily"},
                blocking=True, return_response=True,
            )
        except (HomeAssistantError, ValueError) as err:
            self._forecast_problem(weather, f"prévisions indisponibles ({err})")
            return
        value = None
        for item in ((response or {}).get(weather) or {}).get("forecast") or []:
            when = dt_util.parse_datetime(str(item.get("datetime", "")))
            if when is None or dt_util.as_local(when).date() != today:
                continue
            try:
                value = float(item.get("temperature"))
            except (TypeError, ValueError):
                value = None
            break
        if value is None or not isfinite(value):
            self._forecast_problem(weather, "aucune température maximale prévue aujourd'hui")
            return
        if self._sensor_problems.pop(weather, None) is not None:
            _LOGGER.info("%s : prévisions de %s à nouveau utilisables", self.entry.title, weather)
        if value != self._forecast_max:
            _LOGGER.debug(
                "%s : température maximale prévue aujourd'hui %s °C (%s)",
                self.entry.title, value, weather,
            )
        self._forecast_max = value
        self._forecast_date = today

    def _forecast_problem(self, weather: str, problem: str) -> None:
        if self._sensor_problems.get(weather) != problem:
            _LOGGER.warning(
                "%s : %s pour %s ; dernière prévision du jour conservée (%s °C)",
                self.entry.title, problem, weather, self._forecast_max,
            )
            self._sensor_problems[weather] = problem

    # ------------------------------------------------------------ règles
    def _window(self, when: datetime, cold: bool = False) -> dict:
        """Plage horaire effective du jour de `when`.

        Les horaires du week-end remplacent les horaires standard lorsqu'ils
        sont renseignés. Sans capteur de luminosité, le lever et le coucher du
        soleil (décalés) resserrent la plage : on ouvre au plus tard des deux
        heures d'ouverture et on ferme au plus tôt des deux heures de fermeture.

        Sans capteur de luminosité, une journée froide (`cold`) avance la
        fermeture au coucher du soleil : après le coucher, le vitrage ne fait
        plus que perdre de la chaleur. Avec un capteur, la luminosité reste
        prioritaire : elle ferme à la nuit tombée. L'ouverture n'est jamais
        retardée.
        """
        o = self.opts
        # Les jours 5 et 6 représentent samedi et dimanche.
        weekend = when.weekday() >= 5
        open_s = (o.get(CONF_OPEN_TIME_WE) if weekend else None) or o[CONF_OPEN_TIME]
        close_s = (o.get(CONF_CLOSE_TIME_WE) if weekend else None) or o[CONF_CLOSE_TIME]
        open_t, close_t = dt_util.parse_time(open_s), dt_util.parse_time(close_s)
        sun_open = sun_close = False
        if o.get(CONF_SUN_MODE) and not o.get(CONF_LUX_SENSOR):
            sunrise = self._sun_time("sunrise", o[CONF_SUNRISE_OFFSET], when)
            sunset = self._sun_time("sunset", o[CONF_SUNSET_OFFSET], when)
            _LOGGER.debug(
                "%s : %s lever décalé=%s, coucher décalé=%s (décalages %s/%s min)",
                self.entry.title, when.date(), sunrise, sunset,
                o[CONF_SUNRISE_OFFSET], o[CONF_SUNSET_OFFSET],
            )
            if sunrise is not None and sunrise > open_t:
                open_t, sun_open = sunrise, True
            if sunset is not None and sunset < close_t:
                close_t, sun_close = sunset, True
        cold_close = False
        if cold and not o.get(CONF_LUX_SENSOR):
            offset = o[CONF_SUNSET_OFFSET] if o.get(CONF_SUN_MODE) else 0
            sunset = self._sun_time("sunset", offset, when)
            if sunset is not None and sunset < close_t:
                close_t, sun_close, cold_close = sunset, True, True
        return {
            "open": open_t, "close": close_t, "weekend": weekend,
            "sun_open": sun_open, "sun_close": sun_close, "cold_close": cold_close,
        }

    def _upcoming(self, now: datetime, only: str | None = None) -> list[dict]:
        """Prochaine ouverture et prochaine fermeture, avec leur degré de certitude.

        Sans capteur de luminosité, la plage horaire donne l'heure exacte. Avec
        un capteur, elle ne donne que des bornes : ouverture au plus tôt,
        fermeture au plus tard. L'heure annoncée est alors estimée d'après les
        jours précédents (voir `_light_change`). Une nuit tombée après le jour
        d'aujourd'hui ne rouvre que demain.

        `only` restreint le résultat à l'action possible depuis l'état actuel :
        "ouverture" quand les volets sont fermés, "fermeture" sinon.
        """
        lux = bool(self.opts.get(CONF_LUX_SENSOR))
        delay = timedelta(minutes=self.opts[CONF_LUX_DELAY])
        found: dict[str, dict] = {}
        for offset in (0, 1):
            day = now + timedelta(days=offset)
            # Le mode froid, tiré de la température actuelle, ne vaut que pour aujourd'hui.
            w = self._window(day, cold=bool(self._cold) and offset == 0)
            opening = datetime.combine(day.date(), w["open"], tzinfo=now.tzinfo)
            closing = datetime.combine(day.date(), w["close"], tzinfo=now.tzinfo)
            window_open = opening
            if opening >= closing:
                continue  # Plage vide ce jour-là : les volets restent fermés.
            if offset == 0 and window_open <= now and self._night_fallen(now):
                opening = None  # Nuit tombée après le jour : ouverture demain.
            elif offset == 0 and lux:
                if self._day and opening <= now:
                    opening = None  # Déjà ouverts : seule la fermeture reste.
                else:
                    start = self._since.get("bright", now)
                    opening = max(opening, start + delay)
                    if opening >= closing:
                        continue  # Le jour ne peut plus être confirmé aujourd'hui.
            light: dict[str, dict] = {}
            if lux:
                bright = offset == 0 and "bright" in self._since
                dark = offset == 0 and "dark" in self._since
                if opening is not None:
                    change = self._light_change("ouverture", window_open, opening, now, bright)
                    if change["when"] >= closing:
                        opening = None  # La lumière viendrait après la fin de la plage.
                    else:
                        opening, light["ouverture"] = change.pop("when"), change
                if dark:
                    closing = min(closing, self._since["dark"] + delay)
                change = self._light_change("fermeture", closing, closing, now, dark)
                closing, light["fermeture"] = change.pop("when"), change
            for kind, when, sun in (
                ("ouverture", opening, w["sun_open"]),
                ("fermeture", closing, w["sun_close"]),
            ):
                if only not in (None, kind):
                    continue
                if when is not None and when > now and kind not in found:
                    found[kind] = {
                        "type": kind,
                        "heure": when.replace(microsecond=0).isoformat(),
                        "cible": 100 if kind == "ouverture" else 0,
                        "soleil": sun,
                        "selon_luminosite": lux,
                        "statut": "horaire",
                        **light.get(kind, {}),
                    }
        return sorted(found.values(), key=lambda e: e["heure"])

    def _announced(self, now: datetime, rule: str) -> list[dict]:
        """Prochains mouvements possibles depuis la règle actuelle, dans l'ordre.

        La nuit, la prochaine ouverture ; le jour, la fermeture du soir, précédée
        du mouvement dû au soleil sur la façade (chaleur) ou remplacée par
        celui du mode froid. En attente, l'état jour / nuit est inconnu : rien
        n'est annoncé. `motif` distingue ces mouvements du rythme jour / nuit.
        """
        if rule == RULE_WAITING:
            return []
        if rule == RULE_NIGHT:
            morning = self._upcoming(now, "ouverture")
            return self._cold_mornings(now, morning) if self._cold else morning
        evening = self._upcoming(now, "fermeture")
        limit = datetime.fromisoformat(evening[0]["heure"]) if evening else None
        o = self.opts

        def before_evening(event: dict | None) -> list[dict]:
            if event is None or (limit and datetime.fromisoformat(event["heure"]) >= limit):
                return []
            return [event]

        if rule in (RULE_HEAT, RULE_DAY):
            if not self._heat:
                return evening
            spans = self._facade_sun(now, o[CONF_MIN_ELEVATION])
            if rule == RULE_HEAT:
                end = next((b for a, b in spans if a <= now < b), None)
                move = end and self._move("ouverture", end, 100, "fin_chaleur")
            else:
                start = next((a for a, _ in spans if a > now), None)
                move = start and self._move(
                    "fermeture", start, int(o[CONF_HEAT_POSITION]), "chaleur"
                )
            return [*before_evening(move), *evening]

        if rule == RULE_COLD:
            # Déjà fermés : la fermeture du soir ne changerait rien.
            return [
                e for e in self._cold_openings(now, now)
                if not limit or datetime.fromisoformat(e["heure"]) < limit
            ]

        # Ouverts par le mode froid : ils se ferment quand sa raison disparaît.
        spans = self._facade_sun(now, o[CONF_COLD_MIN_ELEVATION])
        guaranteed = self._guaranteed(now)
        delay = timedelta(minutes=o[CONF_COLD_SUN_DELAY])
        event = None
        closing = None
        if rule == RULE_COLD_SUN:
            pending = self._since.get("cold_sun")
            if pending is not None:
                closing = pending + delay
                event = self._move("fermeture", closing, 0, "fin_soleil", "confirme")
            elif end := next((b for a, b in spans if a <= now < b), None):
                closing = end + delay
                event = self._move("fermeture", closing, 0, "fin_soleil")
        if guaranteed and (
            rule == RULE_COLD_OPEN
            or (closing is not None and guaranteed[0] <= closing < guaranteed[1])
        ):
            # Le soleil, s'il est confirmé d'ici là, prend le relais de la plage.
            sun_end = next(
                (b for a, b in spans if a + delay <= guaranteed[1] < b), None
            )
            if sun_end and self._diag["froid"].get("ciel_degage"):
                event = self._move("fermeture", sun_end + delay, 0, "fin_soleil")
            else:
                event = self._move(
                    "fermeture", guaranteed[1], 0, "fin_plage_garantie", "horaire"
                )
                event["sauf_soleil"] = sun_end is not None
        return before_evening(event) or evening

    @staticmethod
    def _move(
        kind: str, when: datetime, target: int, reason: str, status: str = "calcule"
    ) -> dict:
        """Mouvement dû au soleil ou au mode froid ; `calcule` : d'après la course du soleil."""
        if status == "calcule":
            when = round_time(when, 1)
        return {
            "type": kind, "heure": when.replace(microsecond=0).isoformat(), "cible": target,
            "soleil": False, "selon_luminosite": False, "statut": status, "motif": reason,
        }

    def _facade_sun(
        self, day: datetime, min_elevation: float
    ) -> list[tuple[datetime, datetime]]:
        """Périodes où le soleil éclaire la façade ce jour-là."""
        o = self.opts
        key = (day.date(), o[CONF_AZIMUTH_MIN], o[CONF_AZIMUTH_MAX], min_elevation)
        if key not in self._facade_cache:
            self._facade_cache = {
                k: v for k, v in self._facade_cache.items() if k[0] >= dt_util.now().date()
            }
            self._facade_cache[key] = facade_intervals(get_observer(self.hass), *key)
        return self._facade_cache[key]

    def _guaranteed(self, day: datetime) -> tuple[datetime, datetime] | None:
        """Plage d'ouverture garantie ce jour-là, dans les limites de la plage horaire."""
        start, end, _ = self._cold_open(day)
        if start is None or end is None:
            return None
        window = self._window(day, cold=True)
        begin, finish = (
            datetime.combine(day.date(), t, tzinfo=day.tzinfo)
            for t in (max(start, window["open"]), min(end, window["close"]))
        )
        return (begin, finish) if begin < finish else None

    def _cold_openings(
        self, now: datetime, earliest: datetime, light: dict | None = None
    ) -> list[dict]:
        """Ouvertures possibles en mode froid à partir de `earliest`, le même jour.

        `light` est l'ouverture que la lumière du matin permettrait : elle est
        reprise telle quelle si le soleil est alors déjà sur la façade.
        """
        o = self.opts
        delay = timedelta(minutes=o[CONF_COLD_SUN_DELAY])
        found = []
        pending = self._since.get("cold_sun")
        if light is None and pending is not None:
            found.append(
                self._move("ouverture", pending + delay, 100, "soleil_froid", "confirme")
            )
        else:
            for start, end in self._facade_sun(earliest, o[CONF_COLD_MIN_ELEVATION]):
                if start <= earliest < end and light is not None:
                    found.append({**light, "motif": "soleil_froid"})
                    break
                if start > earliest and start + delay < end:
                    found.append(self._move("ouverture", start + delay, 100, "soleil_froid"))
                    break
        guaranteed = self._guaranteed(earliest)
        if guaranteed and guaranteed[0] > now:
            opening = self._move(
                "ouverture", guaranteed[0], 100, "plage_garantie", "horaire"
            )
            # Après le début de la plage garantie, le soleil n'ouvre plus rien.
            found = [e for e in found if e["heure"] < opening["heure"]] + [opening]
        return found

    def _cold_mornings(self, now: datetime, morning: list[dict]) -> list[dict]:
        """Prochaine ouverture quand la nuit tombe ou s'achève en mode froid."""
        # Après un ciel très sombre, la plage garantie rouvre encore aujourd'hui.
        guaranteed = self._guaranteed(now)
        today = guaranteed is not None and guaranteed[0] > now
        if not morning:
            return [
                self._move("ouverture", guaranteed[0], 100, "plage_garantie", "horaire")
            ] if today else []
        light = datetime.fromisoformat(morning[0]["heure"])
        if light.date() > now.date() and today:
            return [self._move("ouverture", guaranteed[0], 100, "plage_garantie", "horaire")]
        found = self._cold_openings(now, light, morning[0])
        if light.date() > now.date():
            # Le mode froid de demain dépendra de la température de demain.
            for event in found:
                event["si_froid"] = True
        return found

    def _light_change(
        self, kind: str, limit: datetime, bound: datetime, now: datetime, confirming: bool
    ) -> dict:
        """Heure annoncée pour un passage décidé par la lumière, et sa certitude.

        `limit` est l'ouverture ou la fermeture de la plage horaire ; `bound`,
        l'heure au plus tôt (ouverture) ou au plus tard (fermeture) compte tenu
        du délai de confirmation.
        Statuts : `confirme` (seuil franchi, délai en cours), `horaire` (la plage
        décidera presque sûrement), `estime`, `retard` (heure estimée dépassée
        sans que le seuil soit franchi : `when` n'est plus qu'une borne) et
        `borne` (aucune estimation possible).
        """
        if confirming:
            return {"when": bound, "statut": "confirme"}
        opening = kind == "ouverture"
        estimate = self._light_estimate(MORNING if opening else EVENING, limit)
        if estimate is None:
            return {"when": bound, "statut": "borne"}
        info = {"jours_observes": estimate.days}
        early, late = estimate.early or estimate.when, estimate.late or estimate.when
        if limit > now and (late <= limit if opening else early >= limit):
            return {"when": limit, "statut": "horaire", **info}

        def clamp(when: datetime) -> datetime:
            return max(when, limit) if opening else min(when, limit)

        if clamp(estimate.when) <= now:
            return {"when": bound, "statut": "retard", "inhabituel": late <= now, **info}
        if estimate.days:
            info["au_plus_tot"] = clamp(early).isoformat()
            info["au_plus_tard"] = clamp(late).isoformat()
        return {"when": clamp(estimate.when), "statut": "estime", **info}

    def _light_key(self) -> LightKey | None:
        o = self.opts
        if not o.get(CONF_LUX_SENSOR):
            return None
        return LightKey(
            o[CONF_LUX_SENSOR], o[CONF_LUX_OPEN], o[CONF_LUX_CLOSE], o[CONF_LUX_DELAY]
        )

    def _light_estimate(self, kind: str, day: datetime) -> Estimate | None:
        """Passage probable au jour ou à la nuit, d'après les jours précédents."""
        model, key = self.hass.data.get(DATA_DAYLIGHT), self._light_key()
        return model.estimate(key, kind, day.date()) if model and key else None

    @callback
    def _schedule_light_learning(self, now: datetime) -> None:
        """Relit l'historique du capteur en tâche de fond, sans retarder l'évaluation."""
        model, key = self.hass.data.get(DATA_DAYLIGHT), self._light_key()
        if model is None or key is None or not model.needs_refresh(key, now):
            return

        async def learn() -> None:
            if await model.async_refresh(key, now):
                await self.async_request_refresh()

        self.entry.async_create_background_task(
            self.hass, learn(), f"{DOMAIN}_daylight_{self.entry.entry_id}"
        )

    def _evaluate(self) -> tuple[int | None, str, str]:
        """Évalue l'ensemble de l'algorithme et retourne (position, règle, motif).

        La priorité est la suivante : pause extérieure (traitée avant cet appel),
        plage horaire/nuit, luminosité jour/nuit, puis protection thermique solaire.
        """
        o = self.opts
        now = dt_util.now()
        lux_sensor = o.get(CONF_LUX_SENSOR)
        fmax = self._forecast_max
        # Journée froide : évaluée avant la plage horaire, qu'elle peut raccourcir.
        cold_diag = self._update_cold(now)
        window = self._window(now, cold=bool(self._cold))
        open_t, close_t = window["open"], window["close"]
        sun_note = (", lever du soleil" if window["sun_open"] else "") + (
            ", coucher du soleil" if window["sun_close"] else ""
        ) + (" (journée froide)" if window["cold_close"] else "")
        in_window = open_t <= now.time() < close_t
        span = f"{open_t:%H:%M}–{close_t:%H:%M}{sun_note}"
        self._diag = {
            "plage_horaire": {
                "ouverture": f"{open_t:%H:%M}",
                "fermeture": f"{close_t:%H:%M}",
                "week_end": window["weekend"],
                "dans_la_plage": in_window,
                "ouverture_soleil": window["sun_open"],
                "fermeture_soleil": window["sun_close"],
                "fermeture_froid": window["cold_close"],
            },
            "luminosite": None,
            # Complété de jour seulement : la nuit, la chaleur n'est pas évaluée.
            "chaleur": {
                "max_prevu": fmax, "seuil": o[CONF_HEAT_THRESHOLD], "journee_chaude": False,
                "active": o.get(CONF_HEAT_ENABLED, True), "evaluee": False,
            },
            # Prévision du jour et cause de son absence, pour expliquer pourquoi
            # ni la journée chaude ni la journée froide ne s'appliquent.
            "prevision": {
                "entite": o.get(CONF_WEATHER),
                "max_prevu": fmax,
                "probleme": self._sensor_problems.get(o.get(CONF_WEATHER) or ""),
            },
            "froid": cold_diag,
        }

        # La lumière confirme les transitions jour/nuit après le délai configuré.
        lux = self._float(lux_sensor)
        delay = o[CONF_LUX_DELAY]
        if lux_sensor:
            self._diag["luminosite"] = {
                "capteur": lux_sensor, "valeur": lux,
                "seuil_ouverture": o[CONF_LUX_OPEN], "seuil_fermeture": o[CONF_LUX_CLOSE],
                "delai": delay,
            }
        _LOGGER.debug(
            "%s : évaluation horaire=%s, dans la plage=%s, "
            "jour précédent=%s, luminosité=%s lx, seuils=%s/%s lx, délai=%s min",
            self.entry.title, span, in_window, self._day, lux,
            o[CONF_LUX_OPEN], o[CONF_LUX_CLOSE], delay,
        )

        # --- Jour / nuit : horaires + luminosité (avec délai et hystérésis)
        reason = ""
        # Hors plage horaire : passage forcé à la nuit. La confirmation du jour
        # continue d'être suivie, sans rien ouvrir : une lumière déjà établie
        # avant l'heure d'ouverture ouvre les volets dès le début de la plage.
        if not in_window:
            self._day = False
            self._since.pop("dark", None)
            self._sustained(
                "bright", lux is not None and lux > o[CONF_LUX_OPEN], delay, now
            )
            reason = f"hors plage horaire ({span})"
        elif lux_sensor and lux is None:
            # Une mesure manquante n'est pas une confirmation de jour ou de nuit.
            self._since.clear()
            if self._day is None:
                return None, RULE_WAITING, "luminosité indisponible : aucun ordre au démarrage"
            reason = "luminosité indisponible : maintien du mode " + (
                "jour" if self._day else "nuit"
            )
        elif self._day is None and lux is not None:
            # Au démarrage, ne déduire ni le jour ni la nuit sans confirmation.
            bright = self._sustained("bright", lux > o[CONF_LUX_OPEN], delay, now)
            dark = self._sustained("dark", lux < o[CONF_LUX_CLOSE], delay, now)
            if bright:
                self._day = True
                reason = f"luminosité > {o[CONF_LUX_OPEN]} lx depuis {delay:.0f} min"
            elif dark:
                self._day = False
                reason = f"luminosité < {o[CONF_LUX_CLOSE]} lx depuis {delay:.0f} min"
            else:
                return (
                    None, RULE_WAITING,
                    "en attente de confirmation lumineuse du jour ou de la nuit : aucun ordre",
                )
        elif self._day:
            self._since.pop("bright", None)
            # Déjà en mode jour : une luminosité basse doit persister pour passer la nuit.
            if self._sustained(
                "dark", lux is not None and lux < o[CONF_LUX_CLOSE], delay, now
            ):
                self._day = False
                reason = f"luminosité < {o[CONF_LUX_CLOSE]} lx depuis {delay:.0f} min"
            else:
                reason = "plage horaire de jour"
        else:
            self._since.pop("dark", None)
            # Déjà en mode nuit : confirmer un passage au jour.
            # Seule l'absence de capteur configuré permet le mode horaires seul.
            bright = not lux_sensor or (lux is not None and lux > o[CONF_LUX_OPEN])
            if self._sustained("bright", bright, delay if lux_sensor else 0, now):
                self._day = True
                reason = "plage horaire de jour" + (
                    f", luminosité > {o[CONF_LUX_OPEN]} lx" if lux is not None else ""
                )
            else:
                reason = "en attente de luminosité suffisante"

        if self._day:
            self._opened_on = now.date()

        # Un passage nuit remet immédiatement le mode chaleur à zéro : la
        # protection thermique ne peut s'appliquer qu'en période de jour.
        # Journée froide : la plage d'ouverture garantie l'emporte sur une
        # luminosité basse (temps sombre), mais pas sur la plage horaire.
        if not self._day and in_window and self._cold and self._cold_open(now)[2]:
            reason = "plage d'ouverture garantie (journée froide)"
        elif not self._day:
            self._heat = False
            self._cold_sunny = None
            self._since.pop("cold_sun", None)
            return 0, RULE_NIGHT, reason

        # --- Chaleur : fermeture partielle si le soleil tape sur la façade.
        # Une journée chaude prévue ferme les volets dès que le soleil atteint
        # la façade, avant que la chaleur ne s'accumule dans la pièce.
        # Hystérésis : une prévision révisée légèrement à la baisse ne rouvre pas.
        heat_enabled = o.get(CONF_HEAT_ENABLED, True)
        if fmax is None or not heat_enabled:
            self._heat = False
        elif self._heat:
            self._heat = fmax >= o[CONF_HEAT_THRESHOLD] - o[CONF_HEAT_HYSTERESIS]
        else:
            self._heat = fmax >= o[CONF_HEAT_THRESHOLD]
        sun = self.hass.states.get("sun.sun")
        self._diag["chaleur"].update(journee_chaude=self._heat, evaluee=True)
        if self._heat and sun is not None:
            az, el, facing = self._sun_on_facade(sun)
            lo, hi = o[CONF_AZIMUTH_MIN], o[CONF_AZIMUTH_MAX]
            # Le soleil doit être dans la plage de la façade et assez haut.
            sunny = facing and el >= o[CONF_MIN_ELEVATION]
            self._diag["chaleur"].update(
                azimut=round(az), elevation=round(el),
                azimut_min=lo, azimut_max=hi, elevation_min=o[CONF_MIN_ELEVATION],
                facade_ensoleillee=sunny,
            )
            _LOGGER.debug(
                "%s : max prévu=%s °C, seuil=%s °C, journée chaude=%s, "
                "azimut=%s°, élévation=%s°, façade ensoleillée=%s",
                self.entry.title, fmax, o[CONF_HEAT_THRESHOLD], self._heat,
                az, el, sunny,
            )
            # Cette position remplace la position jour normale (100 %) uniquement
            # lorsque toutes les conditions ci-dessus sont réunies.
            if sunny:
                return (
                    int(o[CONF_HEAT_POSITION]), RULE_HEAT,
                    f"journée chaude prévue (max {fmax:.0f} °C), "
                    f"soleil sur la façade (az {az:.0f}°, élév. {el:.0f}°)",
                )
        else:
            _LOGGER.debug(
                "%s : pas de protection chaleur (max prévu=%s °C, seuil=%s °C, "
                "sun.sun présent=%s)",
                self.entry.title, fmax, o[CONF_HEAT_THRESHOLD], sun is not None,
            )
        if self._cold:
            return self._evaluate_cold(sun, now)
        self._cold_sunny = None
        self._since.pop("cold_sun", None)
        # Aucun déclenchement thermique : les volets suivent la règle normale du jour.
        return 100, RULE_DAY, reason

    def _sun_on_facade(self, sun) -> tuple[float, float, bool]:
        """Azimut, élévation du soleil et présence dans l'axe de la façade."""
        o = self.opts
        # L'azimut indique la direction du soleil ; l'élévation détermine sa hauteur.
        az = float(sun.attributes.get("azimuth", 0))
        el = float(sun.attributes.get("elevation", -90))
        lo, hi = o[CONF_AZIMUTH_MIN], o[CONF_AZIMUTH_MAX]
        # La seconde forme gère une plage qui traverse 0°/360°.
        facing = (lo <= az <= hi) if lo <= hi else (az >= lo or az <= hi)
        return az, el, facing

    def _cold_open(self, now: datetime) -> tuple[time | None, time | None, bool]:
        """Plage d'ouverture garantie d'une journée froide, et si `now` y est.

        Plage désactivée : ni début ni fin, et `now` n'y est jamais.
        """
        o = self.opts
        if not o.get(CONF_COLD_OPEN_ENABLED, True):
            return None, None, False
        start = dt_util.parse_time(o[CONF_COLD_OPEN_START])
        end = dt_util.parse_time(o[CONF_COLD_OPEN_END])
        inside = start is not None and end is not None and start <= now.time() < end
        return start, end, inside

    def _current_temperature(self) -> tuple[float | None, str | None]:
        """Température extérieure actuelle et sa source (``sonde`` ou ``meteo``).

        La sonde extérieure, si elle est configurée, est prioritaire. Absente,
        indisponible ou invalide, la température actuelle de l'entité météo
        prend le relais.
        """
        o = self.opts
        value = self._float(o.get(CONF_OUTDOOR_TEMP))
        if value is not None:
            return value, "sonde"
        weather = o.get(CONF_WEATHER)
        st = self.hass.states.get(weather) if weather else None
        if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None, None
        try:
            value = float(st.attributes.get("temperature"))
        except (TypeError, ValueError):
            return None, None
        return (value, "meteo") if isfinite(value) else (None, None)

    def _update_cold(self, now: datetime) -> dict:
        """Met à jour le mode froid d'après la température actuelle.

        Entrée à la température seuil ou en dessous, sortie au-dessus du seuil
        plus l'hystérésis. Un changement doit se maintenir le délai de
        confirmation réglé, sauf à la première évaluation, adoptée directement. Une mesure
        manquante ne change rien. Une fois les volets fermés pour le soir
        (coucher du soleil, ou nuit tombée avec un capteur de luminosité), le
        mode froid est maintenu jusqu'au lendemain : un redoux du
        soir ne les rouvre pas. Retourne les détails pour le diagnostic.
        """
        o = self.opts
        # L'entité météo est obligatoire, comme pour la journée chaude : elle
        # fournit l'état du ciel, et la température si la sonde fait défaut.
        enabled = bool(o.get(CONF_COLD_ENABLED)) and bool(o.get(CONF_WEATHER))
        threshold = o[CONF_COLD_THRESHOLD]
        exit_threshold = threshold + o[CONF_COLD_HYSTERESIS]
        temp_delay = o[CONF_COLD_TEMP_DELAY]
        temp, source = self._current_temperature() if enabled else (None, None)
        held = False
        if not enabled:
            self._cold = False
            self._since.pop("cold_temp", None)
        elif temp is None:
            # Ni confirmation ni changement sans mesure.
            self._since.pop("cold_temp", None)
        else:
            limit = exit_threshold if self._cold else threshold
            wanted = temp <= limit
            if self._cold is None:
                self._cold = wanted
            elif wanted == self._cold:
                self._since.pop("cold_temp", None)
            elif not wanted and self._after_cold_close(now):
                held = True
                self._since.pop("cold_temp", None)
            elif self._sustained("cold_temp", True, temp_delay, now):
                self._cold = wanted
                self._since.pop("cold_temp", None)
                _LOGGER.debug(
                    "%s : %s du mode froid (température %s °C, seuil %s °C)",
                    self.entry.title, "entrée" if wanted else "sortie", temp, threshold,
                )
        pending = self._since.get("cold_temp")
        return {
            "temperature": temp, "source": source, "sonde": o.get(CONF_OUTDOOR_TEMP),
            "seuil": threshold,
            "seuil_sortie": exit_threshold,
            "journee_froide": bool(self._cold), "active": bool(o.get(CONF_COLD_ENABLED)),
            "maintien_soir": held,
            "changement_temperature": (
                None if pending is None
                else (pending + timedelta(minutes=temp_delay)).isoformat()
            ),
        }

    def _after_cold_close(self, now: datetime) -> bool:
        """Vrai après la fermeture du soir d'une journée froide.

        Avec un capteur de luminosité : une fois la nuit tombée après le jour
        d'aujourd'hui. Sans capteur : après le coucher du soleil.
        """
        if self.opts.get(CONF_LUX_SENSOR):
            return self._night_fallen(now)
        window = self._window(now, cold=True)
        return window["cold_close"] and now.time() >= window["close"]

    def _evaluate_cold(self, sun, now: datetime) -> tuple[int, str, str]:
        """Journée froide (bêta) : profiter du soleil, sinon fermer.

        Soleil sur la façade et ciel dégagé : ouverture complète pour les
        apports solaires et la lumière. Dans la plage d'ouverture garantie :
        ouverture complète, pour ne pas rester dans le noir. Sinon : volets
        fermés. Un changement d'ensoleillement doit se maintenir quelques
        minutes pour éviter de réagir à chaque nuage.

        Avec un seuil de luminosité et un capteur de luminosité, le ciel est
        jugé dégagé d'après la mesure plutôt que d'après l'entité météo : au
        seuil ou au-dessus, et tant que les volets sont ouverts pour le
        soleil, jusqu'au pourcentage réglé de ce seuil (hystérésis). Le capteur
        de soleil dédié est prioritaire ; sans lui, celui du jour/nuit sert.
        Si le capteur retenu est indisponible, l'entité météo prend le relais,
        sans repli sur l'autre capteur, qui peut être mal exposé.
        """
        o = self.opts
        weather = self.hass.states.get(o.get(CONF_WEATHER) or "")
        condition = weather.state if weather is not None else None
        lux_threshold = o.get(CONF_COLD_LUX) or None
        lux_exit = None if lux_threshold is None else lux_threshold * o[CONF_COLD_LUX_HYSTERESIS] / 100
        min_elevation = o[CONF_COLD_MIN_ELEVATION]
        sun_delay = o[CONF_COLD_SUN_DELAY]
        lux_sensor = o.get(CONF_COLD_LUX_SENSOR) or o.get(CONF_LUX_SENSOR)
        lux = self._float(lux_sensor) if lux_threshold else None
        lux_limit = None
        if lux is not None:
            lux_limit = lux_exit if self._cold_sunny else lux_threshold
            clear = lux >= lux_limit
        else:
            clear = condition in o[CONF_SUNNY_CONDITIONS]
        az = el = None
        facing = False
        if sun is not None:
            az, el, facing = self._sun_on_facade(sun)
        sunny = clear and facing and el >= min_elevation
        if self._cold_sunny is None:
            # Premier passage de la journée : pas d'état antérieur à confirmer.
            self._cold_sunny = sunny
            self._since.pop("cold_sun", None)
        elif sunny != self._cold_sunny:
            if self._sustained("cold_sun", True, sun_delay, now):
                self._cold_sunny = sunny
                self._since.pop("cold_sun", None)
        else:
            self._since.pop("cold_sun", None)
        pending = self._since.get("cold_sun")
        open_start, open_end, in_open = self._cold_open(now)
        self._diag["froid"].update(
            meteo=condition, ciel_degage=clear,
            source_ciel="luminosite" if lux is not None else "meteo",
            luminosite=None if lux is None else round(lux),
            capteur_soleil=lux_sensor if lux_threshold else None,
            seuil_soleil=lux_threshold,
            seuil_soleil_sortie=None if lux_exit is None else round(lux_exit),
            azimut=None if az is None else round(az),
            elevation=None if el is None else round(el),
            azimut_min=o[CONF_AZIMUTH_MIN], azimut_max=o[CONF_AZIMUTH_MAX],
            elevation_min=min_elevation,
            soleil_mesure=sunny, facade_ensoleillee=self._cold_sunny,
            plage_ouverte=f"{open_start:%H:%M}–{open_end:%H:%M}" if open_start and open_end else None,
            dans_plage_ouverte=in_open,
            changement_prevu=(
                None if pending is None
                else (pending + timedelta(minutes=sun_delay)).isoformat()
            ),
        )
        temp = self._diag["froid"].get("temperature")
        _LOGGER.debug(
            "%s : mode froid (température %s °C), météo=%s, luminosité=%s (seuil %s), "
            "azimut=%s°, élévation=%s°, dans l'axe=%s, ensoleillé mesuré=%s, retenu=%s",
            self.entry.title, temp, condition, lux, lux_limit, az, el, facing, sunny,
            self._cold_sunny,
        )
        head = "froid (" + (
            f"{temp:.0f} °C" if temp is not None else "température indisponible"
        ) + ")"
        if self._cold_sunny:
            return 100, RULE_COLD_SUN, f"{head}, soleil sur la façade : apports solaires"
        if in_open:
            return (
                100, RULE_COLD_OPEN,
                f"{head}, plage d'ouverture garantie ({open_start:%H:%M}–{open_end:%H:%M})",
            )
        if not clear and lux is not None:
            why = f"luminosité {lux:.0f} lx sous {lux_limit:.0f} lx"
        elif not clear:
            why = f"ciel couvert ({condition})" if condition else "météo inconnue"
        elif not facing:
            why = "façade à l'ombre"
        else:
            why = "soleil trop bas"
        return 0, RULE_COLD, f"{head}, {why} : volets fermés pour limiter les pertes"

    # ----------------------------------------------------------- action
    async def _async_update_data(self) -> CoordinatorData:
        """Exécute une évaluation complète puis retourne son résultat au sensor."""
        # Retourner None comme cible conserve les volets dans leur position actuelle.
        now = dt_util.now()
        if not self.enabled:
            _LOGGER.debug("%s : automatisme en pause, aucun ordre", self.entry.title)
            target, rule, reason = None, RULE_PAUSED, "automatisme en pause"
            blocked_by: list[str] = []
            self._diag = {}
        else:
            await self._async_refresh_forecast(now)
            self._schedule_light_learning(now)
            # 1. Calcul de la position idéale selon les règles de l'intégration.
            target, rule, reason = self._evaluate()
            # 2. Vérification des protections physiques avant chaque fermeture.
            blocked_by = self._windows_open()
        if not self.data or (self.data["rule"], self.data["target"]) != (rule, target):
            self._rule_since = now
            if rule != RULE_PAUSED:
                _LOGGER.info(
                    "%s : règle %s, cible %s %% (%s)",
                    self.entry.title, rule, target, reason,
                )
        if rule == RULE_PAUSED:
            self._noted.clear()
            data = self._result(target, rule, reason, blocked_by, now)
            data["journal"] = self._journal()
            self._notify(data, now)
            return data
        _LOGGER.debug(
            "%s : décision règle=%s, cible=%s %%, raison=%s, ouvertures=%s",
            self.entry.title, rule, target, reason, blocked_by,
        )
        sent = await self._apply(target, blocked_by) if target is not None else []
        data = self._result(target, rule, reason, blocked_by, now)
        self._record(data, sent)
        data["journal"] = self._journal()
        self._notify(data, now)
        return data

    def _notify(self, data: CoordinatorData, now: datetime) -> None:
        """Transmet le résultat aux notifications, qui ne doivent jamais gêner le pilotage."""
        try:
            self.hass.data[DATA_NOTIFIER].update(
                self.entry.entry_id, self.entry.title,
                self.opts.get(CONF_NOTIFY_ENABLED, True), data, now,
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("%s : notifications non évaluées", self.entry.title)

    # ---------------------------------------------------------- journal
    @callback
    def log_event(self, kind: str, **info) -> None:
        """Ajoute un événement au journal du groupe."""
        self.hass.data[DATA_JOURNAL].add(
            self.entry.entry_id,
            {"heure": dt_util.now().replace(microsecond=0).isoformat(), "type": kind, **info},
        )

    def _journal(self) -> list[dict]:
        return self.hass.data[DATA_JOURNAL].get(self.entry.entry_id)

    def _record(self, data: CoordinatorData, sent: list[dict]) -> None:
        """Inscrit au journal les ordres envoyés, puis les anomalies nouvelles.

        Une fermeture bloquée ou un volet déplacé à la main n'est inscrit
        qu'une fois, même si la situation dure.
        """
        decision = {"regle": data["rule"], "cible": data["target"], "raison": data["reason"]}
        for kind in (OPENING, CLOSING):
            orders = [o for o in sent if o["type"] == kind]
            if orders:
                self.log_event(
                    kind, **decision, volets=[o["entity_id"] for o in orders],
                    # Cible inconnue auparavant : démarrage, réglage modifié, réapplication…
                    renvoi=all(o["renvoi"] for o in orders),
                )
        blocked = []
        for cover in data["covers"]:
            eid, status = cover["entity_id"], cover["statut"]
            if status == "deplace_manuellement":
                note = (MANUAL, cover["position"])
            elif status == "fermeture_bloquee":
                note = (BLOCKED, data["target"])
            else:
                # Un volet en mouvement ou momentanément indisponible ne clôt pas l'anomalie.
                if status not in ("en_mouvement", "indisponible"):
                    self._noted.pop(eid, None)
                continue
            if self._noted.get(eid) == note:
                continue
            self._noted[eid] = note
            if note[0] == BLOCKED:
                blocked.append(eid)
            else:
                self.log_event(
                    MANUAL, cible=data["target"], position=cover["position"], volets=[eid]
                )
        if blocked:
            self.log_event(BLOCKED, **decision, volets=blocked, ouvertures=data["blocked_by"])

    def _result(
        self, target: int | None, rule: str, reason: str, blocked_by: list[str],
        now: datetime,
    ) -> CoordinatorData:
        """Assemble la décision et les détails qui permettent de la comprendre."""
        details = dict(self._diag)
        if details:
            details["jour"] = self._day
            # Une confirmation lumineuse en cours annonce le prochain changement.
            # Hors plage horaire, l'ouverture attend l'heure d'ouverture : elle
            # figure alors dans les prochains changements.
            delay = timedelta(minutes=self.opts[CONF_LUX_DELAY])
            in_window = details["plage_horaire"]["dans_la_plage"]
            for key, label in (("bright", "jour"), ("dark", "nuit")):
                if (since := self._since.get(key)) is not None and in_window and (
                    details.get("luminosite") is not None
                ):
                    details["confirmation"] = {
                        "vers": label,
                        "depuis": since.isoformat(),
                        "echeance": (since + delay).isoformat(),
                    }
            details["prochains"] = self._announced(now, rule)
            details["frise"] = self._day_periods(now)
        return {
            "target": target, "rule": rule, "reason": reason, "blocked_by": blocked_by,
            "forecast_max": self._forecast_max,
            "since": self._rule_since.isoformat() if self._rule_since else None,
            "details": details,
            "covers": self._cover_details(target, blocked_by, now),
        }

    def _day_periods(self, now: datetime) -> dict:
        """Périodes du jour affichées sur la frise : soleil sur la façade, plage garantie.

        Le soleil est calculé d'après sa course, quel que soit le ciel. Une
        période qui finit à minuit se termine à « 24:00 ».
        """
        def span(start: datetime, end: datetime) -> list[str]:
            return [
                f"{start:%H:%M}", f"{end:%H:%M}" if end.date() == start.date() else "24:00"
            ]

        elevation = self.opts[CONF_COLD_MIN_ELEVATION if self._cold else CONF_MIN_ELEVATION]
        guaranteed = self._guaranteed(now) if self._cold else None
        return {
            "soleil": [span(a, b) for a, b in self._facade_sun(now, elevation)],
            "garantie": span(*guaranteed) if guaranteed else None,
        }

    def _cover_details(
        self, target: int | None, windows_open: list[str], now: datetime
    ) -> list[dict]:
        """Explique pour chaque volet pourquoi il est, ou n'est pas, à la cible."""
        result = []
        for eid in self.covers:
            st = self.hass.states.get(eid)
            applied = self._applied.get(eid)
            item = {"entity_id": eid, "position": None, "cible_memorisee": applied}
            result.append(item)
            if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                item["statut"] = "indisponible"
                continue
            current = st.attributes.get("current_position")
            item["position"] = current
            if st.state in ("opening", "closing"):
                item["statut"] = "en_mouvement"
                continue
            if target is None:
                item["statut"] = "sans_ordre"
                continue
            if current is None:
                at_target = (target == 0 and st.state == "closed") or (
                    target == 100 and st.state == "open"
                )
                estimated = 0 if st.state == "closed" else 100
            else:
                at_target = current == target
                estimated = current
            features = st.attributes.get("supported_features", 0)
            if at_target:
                item["statut"] = "a_la_cible"
            elif not features & CoverEntityFeature.SET_POSITION and 0 < target < 100:
                item["statut"] = "position_non_geree"
            elif applied == target:
                sent = self._sent.get(eid)
                if sent is not None and now - sent < ORDER_GRACE:
                    item["statut"] = "ordre_envoye"
                elif current is None and 0 < target < 100:
                    item["statut"] = "non_verifiable"
                else:
                    # Cible déjà demandée mais volet ailleurs : déplacement manuel respecté.
                    item["statut"] = "deplace_manuellement"
            elif windows_open and target < estimated:
                item["statut"] = "fermeture_bloquee"
            else:
                item["statut"] = "en_attente"
        return result

    async def _apply(self, target: int, windows_open: list[str]) -> list[dict]:
        """Applique la cible à chaque volet, après les protections de sécurité.

        Retourne les ordres envoyés, pour le journal.
        """
        orders: list[dict] = []
        # On n'envoie un ordre que si la cible change : un déplacement manuel
        # reste donc respecté jusqu'au prochain changement de règle.
        for eid in self.covers:
            if self._applied.get(eid) == target:
                _LOGGER.debug("%s : cible %s %% déjà mémorisée, aucun ordre", eid, target)
                continue
            st = self.hass.states.get(eid)
            if st is None or st.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
                _LOGGER.debug(
                    "%s : volet absent ou indisponible, cible %s %% non appliquée",
                    eid, target,
                )
                continue

            current = st.attributes.get("current_position")
            # Ne pas considérer une position transitoire comme une cible atteinte.
            if st.state not in ("opening", "closing") and (
                current == target
                or (
                    current is None
                    and (
                        (target == 0 and st.state == "closed")
                        or (target == 100 and st.state == "open")
                    )
                )
            ):
                _LOGGER.debug("%s : déjà à la cible %s %%, aucun ordre", eid, target)
                self._applied[eid] = target
                continue

            # Position inconnue : approximation utilisée pour la sécurité.
            if current is None:
                current = 0 if st.state == "closed" else 100
                _LOGGER.debug("%s : position inconnue, estimation à %s %%", eid, current)

            # Sécurité : jamais de fermeture si une ouverture est ouverte.
            # On ne mémorise pas la cible -> nouvelle tentative à la fermeture de la porte.
            if windows_open and target < current:
                _LOGGER.debug(
                    "%s : fermeture de %s %% à %s %% bloquée par %s",
                    eid, current, target, windows_open,
                )
                continue

            features = st.attributes.get("supported_features", 0)
            self._sent[eid] = dt_util.now()
            if features & CoverEntityFeature.SET_POSITION:
                await self.hass.services.async_call(
                    "cover", "set_cover_position",
                    {"entity_id": eid, "position": target}, blocking=False,
                )
                _LOGGER.info("%s : position %s %% demandée", eid, target)
            elif target <= 0:
                await self.hass.services.async_call("cover", "close_cover", {"entity_id": eid})
                _LOGGER.info("%s : fermeture demandée", eid)
            elif target >= 100:
                await self.hass.services.async_call("cover", "open_cover", {"entity_id": eid})
                _LOGGER.info("%s : ouverture demandée", eid)
            else:
                _LOGGER.warning("%s ne gère pas la position : %s %% ignoré", eid, target)
                self._applied[eid] = target
                continue
            orders.append({
                "entity_id": eid,
                "type": OPENING if target > current or target == 100 else CLOSING,
                "renvoi": eid not in self._applied,
            })
            self._applied[eid] = target
        return orders
