"""Intégration Simple Cover Manager."""
from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import CoverManagerConfigEntry, CoverManagerCoordinator
from .panel import async_ensure_panel, async_setup_panel, async_unregister_panel

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.SENSOR]
_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    # Fichiers statiques et API WebSocket du panneau : une seule fois par démarrage.
    await async_setup_panel(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: CoverManagerConfigEntry
) -> bool:
    # Le coordinateur centralise l'évaluation des règles et les appels aux volets.
    coordinator = CoverManagerCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.async_start_listeners()
    entry.async_on_unload(coordinator.async_stop_listeners)

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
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
    remaining = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id
    ]
    if not remaining:
        async_unregister_panel(hass)
