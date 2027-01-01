"""Journal des mouvements de chaque groupe, conservé d'un redémarrage à l'autre.

Purement informatif : aucune décision n'en dépend.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DATA_JOURNAL, DOMAIN

MAX_ENTRIES = 40  # Par groupe : environ une semaine de mouvements.
SAVE_DELAY = 10  # secondes ; regroupe les écritures rapprochées.

# Types d'événements, en plus de "ouverture" et "fermeture" (ordres envoyés).
OPENING = "ouverture"
CLOSING = "fermeture"
MANUAL = "manuel"
BLOCKED = "bloque"
PAUSED = "pause"
RESUMED = "reprise"


class Journal:
    """Derniers événements par groupe, du plus récent au plus ancien."""

    def __init__(self, store: Store, entries: dict[str, list[dict]]) -> None:
        self._store = store
        self._entries = entries

    def get(self, entry_id: str) -> list[dict]:
        """Copie : le coordinateur compare ses données d'une évaluation à l'autre."""
        return list(self._entries.get(entry_id, ()))

    @callback
    def add(self, entry_id: str, event: dict) -> None:
        self._entries[entry_id] = [event, *self.get(entry_id)][:MAX_ENTRIES]
        self._save()

    @callback
    def remove(self, entry_id: str) -> None:
        """Oublie un groupe supprimé."""
        if self._entries.pop(entry_id, None) is not None:
            self._save()

    def _save(self) -> None:
        self._store.async_delay_save(lambda: dict(self._entries), SAVE_DELAY)


async def async_setup_journal(hass: HomeAssistant) -> None:
    """Charge le journal enregistré ; appelé une seule fois."""
    store: Store = Store(hass, 1, f"{DOMAIN}.journal")
    hass.data[DATA_JOURNAL] = Journal(store, await store.async_load() or {})
