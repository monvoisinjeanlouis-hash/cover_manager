"""Intégration Simple Cover Manager."""
from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_COLD_ENABLED,
    CONF_HEAT_ENABLED,
    CONF_INHERIT_HEAT,
    DATA_CENTRAL,
    DATA_JOURNAL,
    DATA_NOTIFIER,
    DEFAULTS,
    DOMAIN,
)
from .coordinator import CoverManagerConfigEntry, CoverManagerCoordinator
from .daylight import async_setup_daylight
from .journal import async_setup_journal
from .notifier import async_setup_notifier
from .panel import async_ensure_panel, async_setup_panel, async_unregister_panel

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.SENSOR]
_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # Fichiers statiques et API WebSocket du panneau : une seule fois par démarrage.
    await async_setup_panel(hass)
    await async_setup_daylight(hass)
    await async_setup_journal(hass)
    await async_setup_notifier(hass)
    return True


async def async_migrate_entry(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> bool:
    """Met à jour les options d'un groupe enregistré par une version antérieure."""
    if entry.version > 1:
        return False  # Enregistré par une version plus récente.
    if entry.minor_version < 2:
        # L'activation des journées chaude et froide n'est plus héritée : un
        # groupe qui héritait de la section garde la valeur commune qu'il appliquait.
        options = dict(entry.options)
        if {**entry.data, **options}.get(CONF_INHERIT_HEAT):
            central = hass.data.get(DATA_CENTRAL) or {}
            for key in (CONF_HEAT_ENABLED, CONF_COLD_ENABLED):
                options[key] = central.get(key, DEFAULTS[key])
        hass.config_entries.async_update_entry(entry, options=options, minor_version=2)
        _LOGGER.info("%s : options migrées en version 1.2", entry.title)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> bool:
    # Le coordinateur centralise l'évaluation des règles et les appels aux volets.
    coordinator = CoverManagerCoordinator(hass, entry)
    entry.runtime_data = coordinator
    # Les interrupteurs d'abord : ils restaurent l'état de pause. La première
    # évaluation enverrait sinon des ordres aux volets d'un groupe en pause.
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SWITCH])
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        # Home Assistant réessaiera : les interrupteurs ne doivent pas être déjà chargés.
        await hass.config_entries.async_unload_platforms(entry, [Platform.SWITCH])
        raise
    coordinator.async_start_listeners()
    entry.async_on_unload(coordinator.async_stop_listeners)

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
    await async_ensure_panel(hass)
    _LOGGER.info("%s : intégration démarrée", entry.title)
    return True


async def _async_reload(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> None:
    _LOGGER.info("%s : rechargement après modification des options", entry.title)
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> bool:
    # Le panneau reste en place pendant un rechargement : il n'est retiré
    # qu'à la suppression du dernier groupe (async_remove_entry).
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        _LOGGER.info("%s : intégration arrêtée", entry.title)
    return unloaded


async def async_remove_entry(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> None:
    if (journal := hass.data.get(DATA_JOURNAL)) is not None:
        journal.remove(entry.entry_id)
    if (notifier := hass.data.get(DATA_NOTIFIER)) is not None:
        notifier.remove(entry.entry_id)
    remaining = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ]
    if not remaining:
        async_unregister_panel(hass)
