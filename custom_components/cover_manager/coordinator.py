"""Moteur de règles : décide de la position cible et pilote les volets."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from math import isfinite
from typing import TypeAlias, TypedDict

from homeassistant.components.cover import CoverEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import *  # noqa: F403
from .const import DEFAULTS, DOMAIN, FORECAST_REFRESH, HEAT_HYSTERESIS

_LOGGER = logging.getLogger(__name__)


class CoordinatorData(TypedDict):
    """Computed target and diagnostic details shared with the entities."""

    target: int | None
    rule: str
    reason: str
    blocked_by: list[str]
    forecast_max: float | None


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
        self._heat = False
        self._since: dict[str, datetime] = {}  # Début des périodes de condition soutenue.
        self._applied: dict[str, int] = {}  # Dernière cible demandée à chaque volet.
        self._sensor_problems: dict[str, str] = {}
        # Température maximale prévue aujourd'hui, pour anticiper une journée chaude.
        self._forecast_max: float | None = None
        self._forecast_date: date | None = None
        self._forecast_fetched: datetime | None = None
        self._unsub = None

    # ------------------------------------------------------------ config
    @property
    def opts(self) -> dict:
        return {**DEFAULTS, **self.entry.data, **self.entry.options}

    @property
    def covers(self) -> list[str]:
        return self.opts.get(CONF_COVERS, [])

    def reset_applied(self) -> None:
        self._applied.clear()

    # --------------------------------------------------------- listeners
    @callback
    def async_start_listeners(self) -> None:
        o = self.opts
        ids = [o.get(CONF_LUX_SENSOR), *o.get(CONF_WINDOW_SENSORS, [])]
        ids = [i for i in ids if i]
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

    # -------------------------------------------------------- prévisions
    async def _async_refresh_forecast(self, now: datetime) -> None:
        """Lit la température maximale prévue aujourd'hui, au plus toutes les 30 min.

        Le résultat est mis en cache : ``_evaluate`` reste synchrone, et une
        prévision momentanément illisible conserve la dernière valeur du jour.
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
        if self._forecast_fetched and now - self._forecast_fetched < timedelta(
            minutes=FORECAST_REFRESH
        ):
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
    def _evaluate(self) -> tuple[int | None, str, str]:
        """Évalue l'ensemble de l'algorithme et retourne (position, règle, motif).

        La priorité est la suivante : pause extérieure (traitée avant cet appel),
        plage horaire/nuit, luminosité jour/nuit, puis protection thermique solaire.
        """
        o = self.opts
        now = dt_util.now()
        # Les jours 5 et 6 représentent samedi et dimanche.
        weekend = now.weekday() >= 5

        # Les horaires du week-end remplacent les horaires standard lorsqu'ils
        # sont renseignés ; sinon, on conserve les horaires de semaine.
        open_s = (o.get(CONF_OPEN_TIME_WE) if weekend else None) or o[CONF_OPEN_TIME]
        close_s = (o.get(CONF_CLOSE_TIME_WE) if weekend else None) or o[CONF_CLOSE_TIME]
        open_t, close_t = dt_util.parse_time(open_s), dt_util.parse_time(close_s)
        in_window = open_t <= now.time() < close_t

        # La lumière confirme les transitions jour/nuit après le délai configuré.
        lux_sensor = o.get(CONF_LUX_SENSOR)
        lux = self._float(lux_sensor)
        delay = o[CONF_LUX_DELAY]
        _LOGGER.debug(
            "%s : évaluation horaire=%s–%s, dans la plage=%s, "
            "jour précédent=%s, luminosité=%s lx, seuils=%s/%s lx, délai=%s min",
            self.entry.title, open_s, close_s, in_window, self._day, lux,
            o[CONF_LUX_OPEN], o[CONF_LUX_CLOSE], delay,
        )

        # --- Jour / nuit : horaires + luminosité (avec délai et hystérésis)
        reason = ""
        # Hors plage horaire : passage forcé à la nuit et remise à zéro des délais.
        if not in_window:
            self._day = False
            self._since.clear()
            reason = f"hors plage horaire ({open_s[:5]}–{close_s[:5]})"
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

        # Un passage nuit remet immédiatement le mode chaleur à zéro : la
        # protection thermique ne peut s'appliquer qu'en période de jour.
        if not self._day:
            self._heat = False
            return 0, RULE_NIGHT, reason

        # --- Chaleur : fermeture partielle si le soleil tape sur la façade.
        # Une journée chaude prévue ferme les volets dès que le soleil atteint
        # la façade, avant que la chaleur ne s'accumule dans la pièce.
        fmax = self._forecast_max
        # Hystérésis : une prévision révisée légèrement à la baisse ne rouvre pas.
        if fmax is None:
            self._heat = False
        elif self._heat:
            self._heat = fmax >= o[CONF_HEAT_THRESHOLD] - HEAT_HYSTERESIS
        else:
            self._heat = fmax >= o[CONF_HEAT_THRESHOLD]
        sun = self.hass.states.get("sun.sun")
        if self._heat and sun is not None:
            # L'azimut indique la direction du soleil ; l'élévation détermine sa hauteur.
            az = float(sun.attributes.get("azimuth", 0))
            el = float(sun.attributes.get("elevation", -90))
            lo, hi = o[CONF_AZIMUTH_MIN], o[CONF_AZIMUTH_MAX]
            # La seconde forme gère une plage qui traverse 0°/360°.
            facing = (lo <= az <= hi) if lo <= hi else (az >= lo or az <= hi)
            # Le soleil doit être dans la plage de la façade et assez haut.
            sunny = facing and el >= o[CONF_MIN_ELEVATION]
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
        # Aucun déclenchement thermique : les volets suivent la règle normale du jour.
        return 100, RULE_DAY, reason

    # ----------------------------------------------------------- action
    async def _async_update_data(self) -> CoordinatorData:
        """Exécute une évaluation complète puis retourne son résultat au sensor."""
        # Retourner None comme cible conserve les volets dans leur position actuelle.
        if not self.enabled:
            _LOGGER.debug("%s : automatisme en pause, aucun ordre", self.entry.title)
            return {"target": None, "rule": RULE_PAUSED, "reason": "automatisme en pause",
                    "blocked_by": [], "forecast_max": self._forecast_max}

        await self._async_refresh_forecast(dt_util.now())
        # 1. Calcul de la position idéale selon les règles de l'intégration.
        target, rule, reason = self._evaluate()
        # 2. Vérification des protections physiques avant chaque fermeture.
        blocked_by = self._windows_open()
        if not self.data or (self.data["rule"], self.data["target"]) != (rule, target):
            _LOGGER.info(
                "%s : règle %s, cible %s %% (%s)",
                self.entry.title, rule, target, reason,
            )
        _LOGGER.debug(
            "%s : décision règle=%s, cible=%s %%, raison=%s, ouvertures=%s",
            self.entry.title, rule, target, reason, blocked_by,
        )
        if target is not None:
            await self._apply(target, blocked_by)
        return {
            "target": target, "rule": rule, "reason": reason, "blocked_by": blocked_by,
            "forecast_max": self._forecast_max,
        }

    async def _apply(self, target: int, windows_open: list[str]) -> None:
        """Applique la cible à chaque volet, après les protections de sécurité."""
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
