# Notifications

Simple Cover Manager peut vous prévenir quand une situation demande votre attention, sur Telegram ou sur un téléphone. Les mouvements ordinaires ne notifient pas : ils figurent dans le [journal](panneau.md#journal).

## Activer les notifications

Dans le panneau, onglet **Configuration commune**, section **Notifications** :

1. Ajoutez un ou plusieurs **destinataires** (entités `notify` de Home Assistant). Sans destinataire, rien n'est envoyé.
2. Cliquez sur **Envoyer un message d'essai**.
3. Choisissez les alertes et leur délai, puis enregistrez.

![Section Notifications](screenshots/section-notifications.png)

Ces réglages sont communs à tous les groupes. Pour ne pas être prévenu d'une pièce en particulier, désactivez **Prévenir pour ce groupe** dans la section **Alertes du groupe** :

![Alertes du groupe](screenshots/section-alertes.png)

## Les alertes

| Alerte | Déclenchement | Fin |
| --- | --- | --- |
| **Fermeture bloquée** | Une porte ou une fenêtre ouverte empêche au moins un volet de descendre depuis `15 min`, quelle que soit la règle : nuit, chaleur ou froid. | Les volets sont descendus, ou la fermeture n'est plus nécessaire. |
| **Volet indisponible** | Un volet est absent ou indisponible depuis `30 min`, de jour comme de nuit. | Le volet répond à nouveau. |
| **Journées chaudes et froides** | Un groupe entre en journée chaude ou froide, ou en sort. | — |

Un groupe en pause n'est pas surveillé. Si une fenêtre ouverte bloque déjà une fermeture en journée, la tombée de la nuit donne un nouveau message après le même délai.

### Journées chaudes et froides

- **Chaleur** : elle n'est jugée que de jour. Plusieurs journées chaudes de suite donnent une annonce au début et une à la fin.
- **Froid** : il dépend de la température actuelle. Il peut donc commencer et finir le même jour. Un changement survenu hors de la plage horaire est annoncé à l'heure d'ouverture.
- Désactiver un mode avec son interrupteur n'est pas annoncé, pas plus que l'état constaté à la toute première évaluation.

## Un seul message par situation

- Une alerte donne un seul message, sans rappel tant qu'elle dure, même après un redémarrage.
- Les groupes touchés en même temps partagent le même message. L'envoi a lieu une minute après le déclenchement, pour les réunir.
- **Telegram** : le message est modifié quand la situation évolue, puis marqué ✅ quand elle est réglée.
- **Autres destinataires** (téléphones…) : l'alerte est envoyée, sans mise à jour ensuite.
- Un envoi qui échoue est retenté chaque minute, cinq essais au total. La cause figure dans les journaux.
