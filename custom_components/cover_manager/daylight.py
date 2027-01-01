"""Estimation des passages jour / nuit d'un capteur de luminosité.

Un seuil de luminosité est franchi chaque jour à peu près à la même hauteur du
soleil, propre au capteur et à son exposition. On relit l'historique du capteur
pour relever ces hauteurs, matin et soir, puis on convertit leur médiane en
heure pour le jour voulu : l'estimation suit ainsi les saisons.

Purement informatif : aucune décision d'ouverture ou de fermeture n'en dépend.
"""
from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import isfinite
from statistics import median

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DATA_DAYLIGHT, DOMAIN

_LOGGER = logging.getLogger(__name__)

MORNING = "matin"
EVENING = "soir"
SAMPLE_DAYS = 14  # Jours retenus : assez pour lisser la météo, assez peu pour s'adapter.
MIN_SAMPLES = 3  # En dessous, on se rabat sur le lever et le coucher du soleil.
REFRESH = timedelta(hours=3)  # Intervalle entre deux lectures de l'historique.
ROUNDING = 5  # minutes ; une estimation à la minute près serait trompeuse.


@dataclass(frozen=True)
class LightKey:
    """Ce qui détermine les passages : les groupes identiques partagent l'apprentissage."""

    sensor: str
    lux_open: float
    lux_close: float
    delay: float

    def __str__(self) -> str:
        return f"{self.sensor}|{self.lux_open:g}|{self.lux_close:g}|{self.delay:g}"


@dataclass(frozen=True)
class Estimate:
    """Heure probable d'un passage et fourchette observée (None si approximative)."""

    when: datetime
    early: datetime | None
    late: datetime | None
    days: int  # Nombre de jours observés ; 0 : d'après le lever ou le coucher du soleil.


def get_observer(hass: HomeAssistant):
    from astral import Observer

    return Observer(hass.config.latitude, hass.config.longitude, hass.config.elevation)


def _solar_noon(observer, day: date) -> datetime:
    from astral.sun import noon

    return noon(observer, day, tzinfo=dt_util.get_default_time_zone())


def _elevation(observer, when: datetime) -> float:
    from astral.sun import elevation

    return elevation(observer, when)


def time_of_elevation(observer, day: date, target: float, kind: str) -> datetime | None:
    """Heure à laquelle le soleil atteint `target` degrés, ou None s'il ne l'atteint pas."""
    noon = _solar_noon(observer, day)
    night = noon + timedelta(hours=-12 if kind == MORNING else 12)
    if not _elevation(observer, night) < target < _elevation(observer, noon):
        return None
    low, high = night, noon
    while abs(high - low) > timedelta(seconds=20):
        middle = low + (high - low) / 2
        if _elevation(observer, middle) < target:
            low = middle
        else:
            high = middle
    return dt_util.as_local(low)


def facade_intervals(
    observer, day: date, azimuth_min: float, azimuth_max: float, min_elevation: float
) -> list[tuple[datetime, datetime]]:
    """Périodes du jour où le soleil éclaire une façade (mêmes critères que le moteur)."""
    from astral.sun import azimuth

    def lit(when: datetime) -> bool:
        az = azimuth(observer, when)
        facing = (
            azimuth_min <= az <= azimuth_max
            if azimuth_min <= azimuth_max
            else az >= azimuth_min or az <= azimuth_max
        )
        return facing and _elevation(observer, when) >= min_elevation

    zone = dt_util.get_default_time_zone()
    # Parcours en UTC : les journées de changement d'heure n'ont pas 24 heures.
    when = dt_util.as_utc(datetime.combine(day, time.min, tzinfo=zone))
    end = dt_util.as_utc(datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone))
    result: list[tuple[datetime, datetime]] = []
    state = lit(when)
    start = when if state else None
    while when < end:
        following = min(when + timedelta(minutes=5), end)
        if lit(following) != state:
            low, high = when, following
            while high - low > timedelta(seconds=10):
                middle = low + (high - low) / 2
                if lit(middle) == state:
                    low = middle
                else:
                    high = middle
            if state:
                result.append((dt_util.as_local(start), dt_util.as_local(high)))
            else:
                start = high
            state = not state
        when = following
    if state:
        result.append((dt_util.as_local(start), dt_util.as_local(end)))
    return result


def crossings(
    rows: Iterable[tuple[datetime, float | None]], key: LightKey, end: datetime
) -> list[tuple[datetime, str]]:
    """Rejoue l'historique avec les seuils et le délai du moteur.

    `rows` : mesures triées, None quand le capteur est inutilisable. Retourne
    les passages confirmés (heure, MORNING pour le jour ou EVENING pour la nuit).
    La plage horaire est ignorée : c'est la lumière seule qui est observée.
    """
    rows = list(rows)
    delay = timedelta(minutes=key.delay)
    result: list[tuple[datetime, str]] = []
    bright: bool | None = None
    since: datetime | None = None
    for index, (start, value) in enumerate(rows):
        if value is None:
            since = None
            continue
        if bright is None:
            # État initial : on ne sait pas quand il a commencé, aucun passage relevé.
            bright = value > key.lux_open
        if not (value < key.lux_close if bright else value > key.lux_open):
            since = None
            continue
        since = since or start
        until = rows[index + 1][0] if index + 1 < len(rows) else end
        if (confirmed := max(since + delay, start)) <= until:
            result.append((confirmed, EVENING if bright else MORNING))
            bright = not bright
            since = None
    return result


def daily_elevations(
    observer, events: list[tuple[datetime, str]], today: date
) -> dict[str, dict[str, float]]:
    """Hauteur du soleil au premier passage du matin et au dernier passage du soir.

    Un orage de l'après-midi est donc ignoré si le jour revient ensuite. Le soir
    d'aujourd'hui n'est pas retenu : il n'est peut-être pas encore définitif.
    """
    found: dict[str, dict[str, float]] = {MORNING: {}, EVENING: {}}
    for when, kind in events:
        day = dt_util.as_local(when).date()
        before_noon = when < _solar_noon(observer, day)
        if before_noon != (kind == MORNING) or (kind == EVENING and day >= today):
            continue
        if kind == MORNING and day.isoformat() in found[kind]:
            continue
        found[kind][day.isoformat()] = round(_elevation(observer, when), 2)
    return found


def round_time(when: datetime, direction: int = 0) -> datetime:
    """Arrondit à ROUNDING minutes : au plus proche, vers le bas (-1) ou le haut (1)."""
    step = ROUNDING * 60
    seconds = when.hour * 3600 + when.minute * 60 + when.second
    extra = {0: step // 2, -1: 0, 1: step - 1}[direction]
    return when.replace(microsecond=0) + timedelta(
        seconds=(seconds + extra) // step * step - seconds
    )


class DaylightModel:
    """Hauteurs du soleil apprises, conservées d'un redémarrage à l'autre."""

    def __init__(self, hass: HomeAssistant, store: Store, samples: dict) -> None:
        self._hass = hass
        self._store = store
        self._samples: dict[str, dict[str, dict[str, float]]] = samples
        self._fetched: dict[str, datetime] = {}
        self._pending: set[str] = set()

    def needs_refresh(self, key: LightKey, now: datetime) -> bool:
        name = str(key)
        fetched = self._fetched.get(name)
        return name not in self._pending and (fetched is None or now - fetched >= REFRESH)

    async def async_refresh(self, key: LightKey, now: datetime) -> bool:
        """Complète l'apprentissage depuis l'historique ; vrai si les données ont changé."""
        name = str(key)
        if not self.needs_refresh(key, now):
            return False
        self._pending.add(name)
        try:
            rows = await self._async_history(key.sensor, self._history_start(name, now), now)
            self._fetched[name] = now
        except Exception as err:  # noqa: BLE001 - l'estimation ne doit jamais gêner le pilotage
            self._fetched[name] = now
            _LOGGER.warning(
                "Historique de %s illisible, estimations non mises à jour : %s", key.sensor, err
            )
            return False
        finally:
            self._pending.discard(name)
        found = daily_elevations(get_observer(self._hass), crossings(rows, key, now), now.date())
        return await self._async_merge(name, found, now)

    def _history_start(self, name: str, now: datetime) -> datetime:
        """Minuit du dernier soir appris, sinon toute la période utile."""
        oldest = now.date() - timedelta(days=SAMPLE_DAYS)
        last = max(self._samples.get(name, {}).get(EVENING, {}), default=None)
        day = max(date.fromisoformat(last), oldest) if last else oldest
        return datetime.combine(day, time.min, tzinfo=now.tzinfo)

    async def _async_history(
        self, sensor: str, start: datetime, end: datetime
    ) -> list[tuple[datetime, float | None]]:
        if "recorder" not in self._hass.config.components:
            return []
        from homeassistant.components.recorder import get_instance, history

        def read() -> list[tuple[datetime, float | None]]:
            states = history.state_changes_during_period(
                self._hass, dt_util.as_utc(start), dt_util.as_utc(end), sensor, no_attributes=True
            ).get(sensor, [])
            return [(s.last_updated, _number(s.state)) for s in states]

        return await get_instance(self._hass).async_add_executor_job(read)

    async def _async_merge(self, name: str, found: dict, now: datetime) -> bool:
        before = self._samples.get(name, {})
        merged = {}
        for kind in (MORNING, EVENING):
            days = {**before.get(kind, {}), **found[kind]}
            merged[kind] = {day: days[day] for day in sorted(days)[-SAMPLE_DAYS:]}
        if merged == before or not any(merged.values()):
            return False
        self._samples[name] = merged
        # Anciens capteurs ou seuils : plus alimentés, ils finissent par être oubliés.
        limit = (now.date() - timedelta(days=60)).isoformat()
        self._samples = {
            key: kinds for key, kinds in self._samples.items()
            if max((d for days in kinds.values() for d in days), default="") >= limit
        }
        await self._store.async_save(self._samples)
        _LOGGER.debug("Passages jour / nuit appris pour %s : %s", name, merged)
        return True

    def estimate(self, key: LightKey, kind: str, day: date) -> Estimate | None:
        """Heure probable du passage ce jour-là, ou None s'il ne peut pas être estimé."""
        observer = get_observer(self._hass)
        values = sorted(self._samples.get(str(key), {}).get(kind, {}).values())
        if len(values) >= MIN_SAMPLES and (
            when := time_of_elevation(observer, day, median(values), kind)
        ):
            bounds = [time_of_elevation(observer, day, v, kind) for v in (values[0], values[-1])]
            # Une hauteur que le soleil n'atteint plus ce jour-là ne borne rien.
            known = [b for b in bounds if b] or [when]
            return Estimate(
                round_time(when), round_time(min(known), -1), round_time(max(known), 1), len(values)
            )
        from astral.sun import sunrise, sunset

        try:
            event = (sunrise if kind == MORNING else sunset)(observer, day)
        except ValueError:
            return None  # Nuit ou jour polaire.
        return Estimate(
            round_time(dt_util.as_local(event) + timedelta(minutes=key.delay)), None, None, 0
        )


def _number(state: str) -> float | None:
    try:
        value = float(state)
    except ValueError:
        return None
    return value if isfinite(value) else None


async def async_setup_daylight(hass: HomeAssistant) -> None:
    """Charge l'apprentissage enregistré ; appelé une seule fois."""
    store: Store = Store(hass, 1, f"{DOMAIN}.daylight")
    hass.data[DATA_DAYLIGHT] = DaylightModel(hass, store, await store.async_load() or {})
