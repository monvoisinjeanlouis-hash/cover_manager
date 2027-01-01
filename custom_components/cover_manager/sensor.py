"""Capteur indiquant la règle active et la raison."""
from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN, PANEL_URL, RULE_COLD, RULE_COLD_OPEN, RULE_COLD_SUN, RULE_DAY, RULE_HEAT,
    RULE_NIGHT, RULE_PAUSED, RULE_WAITING,
)
from .coordinator import CoverManagerConfigEntry, CoverManagerCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CoverManagerConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([RuleSensor(entry.runtime_data, entry)])


class RuleSensor(CoordinatorEntity[CoverManagerCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Règle active"
    _attr_icon = "mdi:format-list-checks"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        RULE_PAUSED, RULE_WAITING, RULE_NIGHT, RULE_DAY, RULE_HEAT, RULE_COLD, RULE_COLD_SUN,
        RULE_COLD_OPEN,
    ]
    # Détails de diagnostic : utiles en direct, inutiles dans l'historique.
    _unrecorded_attributes = frozenset(
        {"regle_depuis", "details", "volets", "prochains_changements", "journal"}
    )

    def __init__(
        self, coordinator: CoverManagerCoordinator, entry: CoverManagerConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_rule"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title,
            manufacturer="Simple Cover Manager",
            configuration_url=f"homeassistant://{PANEL_URL}",
        )

    @property
    def native_value(self) -> str | None:
        return (self.coordinator.data or {}).get("rule")

    @property
    def extra_state_attributes(self):
        # Attributs pratiques pour les automatisations, tableaux de bord et diagnostics.
        d = self.coordinator.data or {}
        return {
            "position_cible": d.get("target"),
            "raison": d.get("reason"),
            "fermeture_bloquee_par": d.get("blocked_by"),
            "temperature_max_prevue": d.get("forecast_max"),
            # Température actuelle lue par le mode froid (null s'il est désactivé).
            "temperature_actuelle": ((d.get("details") or {}).get("froid") or {}).get("temperature"),
            "regle_depuis": d.get("since"),
            "details": d.get("details") or {},
            "volets": d.get("covers") or [],
            "prochains_changements": (d.get("details") or {}).get("prochains") or [],
            # Derniers mouvements, du plus récent au plus ancien.
            "journal": d.get("journal") or [],
        }
