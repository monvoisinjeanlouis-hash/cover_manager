"""Interrupteurs d'un groupe : automatisme, journée chaude et journée froide."""
from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData, RestoreEntity

from .const import CONF_COLD_ENABLED, CONF_HEAT_ENABLED, DEFAULTS, DOMAIN, PANEL_URL
from .coordinator import CoverManagerConfigEntry, CoverManagerCoordinator
from .journal import PAUSED, RESUMED

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CoverManagerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities([
        CoverManagerSwitch(coordinator, entry),
        CoverManagerOptionSwitch(
            coordinator, entry, CONF_HEAT_ENABLED, "Journée chaude", "mdi:thermometer-high",
        ),
        CoverManagerOptionSwitch(
            coordinator, entry, CONF_COLD_ENABLED, "Journée froide", "mdi:snowflake",
        ),
    ])


def _device_info(entry: CoverManagerConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)}, name=entry.title,
        manufacturer="Simple Cover Manager",
        configuration_url=f"homeassistant://{PANEL_URL}",
    )


class CoverManagerSwitch(RestoreEntity, SwitchEntity):
    _attr_has_entity_name = True
    _attr_name = "Automatisme actif"
    _attr_icon = "mdi:window-shutter-auto"

    def __init__(
        self, coordinator: CoverManagerCoordinator, entry: CoverManagerConfigEntry
    ) -> None:
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_enabled"
        self._attr_device_info = _device_info(entry)

    @property
    def is_on(self) -> bool:
        return self._coordinator.enabled

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        # Enregistré par Home Assistant avec l'état de l'interrupteur.
        return RestoredExtraData(self._coordinator.memory)

    async def async_added_to_hass(self) -> None:
        # Sans demander d'évaluation : la première a lieu juste après (async_setup_entry).
        if (extra := await self.async_get_last_extra_data()) is not None:
            self._coordinator.restore_memory(extra.as_dict())
        if (last := await self.async_get_last_state()) is not None:
            self._coordinator.enabled = last.state != "off"
            _LOGGER.info(
                "%s : état de l'automatisme restauré : %s",
                self._coordinator.entry.title,
                "actif" if self._coordinator.enabled else "en pause",
            )

    async def _set(self, value: bool) -> None:
        # Réinitialiser les cibles permet de reprendre immédiatement après une pause.
        if self._coordinator.enabled != value:
            _LOGGER.info(
                "%s : automatisme %s", self._coordinator.entry.title,
                "activé" if value else "mis en pause",
            )
            self._coordinator.log_event(RESUMED if value else PAUSED)
        self._coordinator.enabled = value
        self._coordinator.reset_applied()  # resynchronise à la réactivation
        self.async_write_ha_state()
        await self._coordinator.async_request_refresh()

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)


class CoverManagerOptionSwitch(SwitchEntity):
    """Active ou désactive un mode du groupe en modifiant son option.

    Ce réglage est toujours propre au groupe, même quand il hérite de la
    section chaleur/froid : l'interrupteur, le panneau et le formulaire
    d'options affichent la même valeur, conservée au redémarrage. La
    modification recharge le groupe, comme depuis le panneau.
    """

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CoverManagerCoordinator,
        entry: CoverManagerConfigEntry,
        key: str,
        name: str,
        icon: str,
    ) -> None:
        self._coordinator = coordinator
        self._entry = entry
        self._key = key
        self._attr_name = name
        self._attr_icon = icon
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = _device_info(entry)

    @property
    def is_on(self) -> bool:
        return bool(self._coordinator.opts.get(self._key, DEFAULTS[self._key]))

    async def _set(self, value: bool) -> None:
        if self.is_on == value:
            return
        _LOGGER.info(
            "%s : %s %s", self._entry.title, self._attr_name.lower(),
            "activée" if value else "désactivée",
        )
        # Le groupe est rechargé par l'écouteur d'options.
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, self._key: value}
        )

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)
