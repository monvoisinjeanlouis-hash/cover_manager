"""Panneau de gestion dans l'interface Home Assistant et son API WebSocket."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from .config_flow import _central_schema, _options_schema
from .const import (
    ADVANCED_KEYS,
    CENTRAL_KEYS,
    CONF_COVERS,
    CARD_FILE,
    CONF_SHOW_IN_SIDEBAR,
    DATA_CENTRAL,
    DATA_NOTIFIER,
    DEFAULTS,
    DOMAIN,
    GLOBAL_KEYS,
    INHERITABLE_SECTIONS,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_STATIC_URL,
    PANEL_TITLE,
    PANEL_URL,
)
from .coordinator import resolve_options

_LOGGER = logging.getLogger(__name__)

DATA_PANEL = f"{DOMAIN}_panel"
STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.panel"
CONF_CENTRAL = "central"


@dataclass
class PanelState:
    """Préférences globales du panneau, partagées par tous les groupes."""

    store: Store
    show_in_sidebar: bool
    module_url: str
    registered: bool = False

    async def async_save(self, hass: HomeAssistant) -> None:
        await self.store.async_save(
            {
                CONF_SHOW_IN_SIDEBAR: self.show_in_sidebar,
                CONF_CENTRAL: hass.data[DATA_CENTRAL],
            }
        )


def _central_defaults() -> dict:
    """Valeurs par défaut de la configuration commune (héritables et avancées)."""
    return {k: v for k, v in DEFAULTS.items() if k in CENTRAL_KEYS}


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Prépare les fichiers du panneau et l'API ; appelé une seule fois."""
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                PANEL_STATIC_URL, str(Path(__file__).parent / "frontend"), False
            )
        ]
    )
    store: Store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
    stored = await store.async_load() or {}
    # Le numéro de version force le navigateur à recharger le script après une mise à jour.
    version = (await async_get_integration(hass, DOMAIN)).version
    hass.data[DATA_PANEL] = PanelState(
        store=store,
        show_in_sidebar=stored.get(CONF_SHOW_IN_SIDEBAR, True),
        module_url=f"{PANEL_STATIC_URL}/cover-manager-panel.js?v={version}",
    )
    # Carte de tableau de bord : chargée sur toutes les pages, sans ressource à déclarer.
    frontend.add_extra_js_url(hass, f"{PANEL_STATIC_URL}/{CARD_FILE}?v={version}")
    # Chargée avant les groupes : leurs coordinateurs la lisent dès le démarrage.
    hass.data[DATA_CENTRAL] = stored.get(CONF_CENTRAL) or _central_defaults()

    for command in (
        ws_get_settings,
        ws_set_settings,
        ws_update_central,
        ws_list_entries,
        ws_create_entry,
        ws_update_entry,
        ws_delete_entry,
        ws_reapply,
        ws_test_notification,
    ):
        websocket_api.async_register_command(hass, command)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Enregistre le panneau ; le raccourci du menu dépend des préférences.

    Sans titre, Home Assistant n'affiche pas le panneau dans le menu latéral,
    mais il reste accessible depuis la page de l'appareil (lien « Visiter »).
    """
    state: PanelState = hass.data[DATA_PANEL]
    if state.registered:
        frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title=PANEL_TITLE if state.show_in_sidebar else None,
        sidebar_icon=PANEL_ICON if state.show_in_sidebar else None,
        module_url=state.module_url,
        require_admin=True,
        config={"domain": DOMAIN},
    )
    state.registered = True


async def async_ensure_panel(hass: HomeAssistant) -> None:
    """Enregistre le panneau s'il ne l'est pas encore (premier groupe chargé)."""
    if not hass.data[DATA_PANEL].registered:
        await async_register_panel(hass)


@callback
def async_unregister_panel(hass: HomeAssistant) -> None:
    """Retire le panneau lorsque le dernier groupe est supprimé."""
    state: PanelState | None = hass.data.get(DATA_PANEL)
    if state and state.registered:
        frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
        state.registered = False


# ---------------------------------------------------------------- WebSocket
def _loaded_entry(hass: HomeAssistant, connection, msg) -> Any | None:
    """Retourne l'entrée demandée si elle appartient à l'intégration et est chargée."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "Groupe introuvable")
        return None
    if entry.state is not ConfigEntryState.LOADED:
        connection.send_error(msg["id"], "not_loaded", "Groupe non chargé")
        return None
    return entry


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/settings"})
@websocket_api.require_admin
@callback
def ws_get_settings(hass: HomeAssistant, connection, msg) -> None:
    state: PanelState = hass.data[DATA_PANEL]
    # Les valeurs par défaut pré-remplissent le formulaire de création.
    connection.send_result(
        msg["id"],
        {
            CONF_SHOW_IN_SIDEBAR: state.show_in_sidebar,
            "defaults": DEFAULTS,
            CONF_CENTRAL: hass.data[DATA_CENTRAL],
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/settings/update",
        vol.Required(CONF_SHOW_IN_SIDEBAR): bool,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_settings(hass: HomeAssistant, connection, msg) -> None:
    state: PanelState = hass.data[DATA_PANEL]
    state.show_in_sidebar = msg[CONF_SHOW_IN_SIDEBAR]
    await state.async_save(hass)
    await async_register_panel(hass)
    _LOGGER.info(
        "Raccourci du panneau %s du menu latéral",
        "ajouté au" if state.show_in_sidebar else "retiré",
    )
    connection.send_result(msg["id"], {CONF_SHOW_IN_SIDEBAR: state.show_in_sidebar})


def _inherits(entry) -> bool:
    """Vrai si le groupe hérite d'au moins une section de la configuration commune."""
    own = {**entry.data, **entry.options}
    return any(own.get(flag) for flag in INHERITABLE_SECTIONS)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/central/update",
        vol.Required("options"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_update_central(hass: HomeAssistant, connection, msg) -> None:
    """Enregistre la configuration commune et recharge les groupes concernés.

    Les groupes qui héritent d'une section sont rechargés ; tous le sont si un
    réglage avancé, global, a changé.
    """
    try:
        central = _central_schema(hass.data[DATA_CENTRAL])(msg["options"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    previous = hass.data[DATA_CENTRAL]
    advanced_changed = any(
        central.get(k, DEFAULTS[k]) != previous.get(k, DEFAULTS[k]) for k in ADVANCED_KEYS
    )
    hass.data[DATA_CENTRAL] = central
    await hass.data[DATA_PANEL].async_save(hass)
    reloaded = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if advanced_changed or _inherits(entry):
            hass.config_entries.async_schedule_reload(entry.entry_id)
            reloaded.append(entry.title)
    _LOGGER.info(
        "Configuration commune enregistrée ; groupes rechargés : %s",
        ", ".join(reloaded) or "aucun",
    )
    connection.send_result(msg["id"], {CONF_CENTRAL: central, "reloaded": reloaded})


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/entries"})
@websocket_api.require_admin
@callback
def ws_list_entries(hass: HomeAssistant, connection, msg) -> None:
    registry = er.async_get(hass)
    central = hass.data.get(DATA_CENTRAL) or {}
    result = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        own = {**entry.data, **entry.options}
        result.append(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "state": entry.state.value,
                # Réglages propres au groupe, conservés même pour une section héritée.
                # Sans les réglages globaux (configuration commune).
                "options": {
                    k: v for k, v in {**DEFAULTS, **own}.items() if k not in GLOBAL_KEYS
                },
                # Réglages réellement appliqués, après héritage.
                "effective": resolve_options(own, central),
                "switch_entity": registry.async_get_entity_id(
                    "switch", DOMAIN, f"{entry.entry_id}_enabled"
                ),
                "sensor_entity": registry.async_get_entity_id(
                    "sensor", DOMAIN, f"{entry.entry_id}_rule"
                ),
            }
        )
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/entries/update",
        vol.Required("entry_id"): str,
        vol.Optional("title"): vol.All(str, vol.Strip, vol.Length(min=1)),
        vol.Required("options"): dict,
    }
)
@websocket_api.require_admin
@callback
def ws_update_entry(hass: HomeAssistant, connection, msg) -> None:
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "Groupe introuvable")
        return
    current = {**entry.data, **entry.options}
    if (options := _validate_options(connection, msg, current)) is None:
        return
    # La mise à jour déclenche le rechargement de l'entrée (écouteur d'options).
    hass.config_entries.async_update_entry(
        entry, title=msg.get("title", entry.title), options=options
    )
    if entry.state is not ConfigEntryState.LOADED:
        # Un groupe en erreur n'a pas d'écouteur : on retente son chargement.
        hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"])


def _validate_options(connection, msg, current: dict) -> dict | None:
    """Applique la validation du formulaire natif ; un groupe doit garder un volet."""
    try:
        options = _options_schema(current)(msg["options"])
    except vol.Invalid as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return None
    if not options.get(CONF_COVERS):
        connection.send_error(msg["id"], "invalid_format", "Sélectionnez au moins un volet")
        return None
    return options


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/entries/create",
        vol.Required("title"): vol.All(str, vol.Strip, vol.Length(min=1)),
        vol.Required("options"): dict,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_create_entry(hass: HomeAssistant, connection, msg) -> None:
    """Crée un groupe avec toutes ses options, sans passer par le formulaire natif."""
    if (options := _validate_options(connection, msg, {})) is None:
        return
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "panel"},
        data={"title": msg["title"], "options": options},
    )
    if result["type"] is not FlowResultType.CREATE_ENTRY:
        connection.send_error(
            msg["id"], "creation_failed", result.get("reason", "Création refusée")
        )
        return
    entry = result["result"]
    _LOGGER.info("%s : groupe créé depuis le panneau", entry.title)
    connection.send_result(msg["id"], {"entry_id": entry.entry_id})


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/entries/delete", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_entry(hass: HomeAssistant, connection, msg) -> None:
    """Supprime un groupe ; ses entités sont retirées avec lui."""
    entry = hass.config_entries.async_get_entry(msg["entry_id"])
    if entry is None or entry.domain != DOMAIN:
        connection.send_error(msg["id"], "not_found", "Groupe introuvable")
        return
    title = entry.title
    await hass.config_entries.async_remove(entry.entry_id)
    _LOGGER.info("%s : groupe supprimé depuis le panneau", title)
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {vol.Required("type"): f"{DOMAIN}/reapply", vol.Required("entry_id"): str}
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_reapply(hass: HomeAssistant, connection, msg) -> None:
    """Oublie les cibles mémorisées et renvoie immédiatement la cible courante."""
    if (entry := _loaded_entry(hass, connection, msg)) is None:
        return
    coordinator = entry.runtime_data
    coordinator.reset_applied()
    await coordinator.async_refresh()
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/notify/test",
        vol.Required("targets"): vol.All([cv.entity_id], vol.Length(min=1)),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_test_notification(hass: HomeAssistant, connection, msg) -> None:
    """Envoie un message d'essai aux destinataires affichés dans le panneau."""
    errors = await hass.data[DATA_NOTIFIER].async_test(msg["targets"])
    connection.send_result(msg["id"], {"errors": errors})
