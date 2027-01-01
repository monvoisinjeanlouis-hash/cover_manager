# Options

Toutes les options se règlent depuis le [panneau de gestion](panneau.md), ou depuis **Paramètres > Appareils et services > Simple Cover Manager > Configurer**. La colonne **Commune** indique les options qui peuvent être héritées de la [configuration commune](panneau.md#configuration-commune).

## Général

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Nom du groupe | — | non | Nom de l'appareil et préfixe de ses entités. |
| Volets à piloter | — | non | Entités `cover` du groupe (au moins une). |

## Orientation de la façade

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Azimut solaire min / max de la façade | `90°` – `270°` | non | Plage d'azimut du soleil dans laquelle il éclaire la façade. Une plage qui traverse le nord (`280` – `80°`) est acceptée. |

## Horaires

Voir [Horaires et jour / nuit](horaires-jour-nuit.md).

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Heure d'ouverture | `08:00` | oui | Début de la plage où les volets peuvent être ouverts. |
| Heure de fermeture | `20:00` | oui | Fin de cette plage. |
| Ouverture / fermeture le week-end | aucune | oui | Horaires facultatifs pour samedi et dimanche. |

## Jour et nuit

Une seule méthode s'applique : horaires seuls, lever et coucher du soleil, ou capteur de luminosité.

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Suivre le lever et le coucher du soleil | désactivé | oui | Sans capteur de luminosité, ouvre au lever et ferme au coucher du soleil. |
| Décalage après le lever / le coucher | `0 min` | oui | De `-240` à `240` minutes ; une valeur négative avance l'action. |
| Capteur de luminosité extérieure | aucun | oui | Capteur `sensor` de classe `illuminance`. Prioritaire sur le suivi du soleil. |
| Seuil d'ouverture | `500 lx` | oui | Luminosité à dépasser pour passer au jour. |
| Seuil de fermeture | `200 lx` | oui | Luminosité sous laquelle passer à la nuit. |
| Délai de confirmation | `10 min` | oui | Durée pendant laquelle le seuil doit être franchi. |

## Météo et soleil

Voir [Journées chaudes](chaleur.md) et [Journées froides](froid.md).

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Prévisions météo | aucune | oui | Entité `weather` avec prévisions quotidiennes. **Obligatoire** pour les journées chaudes et froides, même avec une sonde extérieure. |
| Journée chaude : activer | activé | non | Interrupteur du bloc **Journée chaude**, et entité du même nom. Propre à chaque groupe, même quand la section est héritée. |
| Seuil de journée chaude | `28 °C` | oui | Maximum prévu à partir duquel la journée est chaude. |
| Position en cas de chaleur | `30 %` | oui | Ouverture demandée quand le soleil est sur la façade. |
| Élévation solaire minimale | `15°` | oui | Hauteur minimale du soleil pour la protection chaleur. |
| Journée froide : activer | désactivé | non | Interrupteur du bloc **Journée froide (bêta)**, et entité du même nom. Propre à chaque groupe, même quand la section est héritée. |
| Seuil de froid | `6 °C` | oui | Température actuelle à partir de laquelle (et en dessous) le mode froid s'active ; il prend fin `2 °C` au-dessus par défaut ([hystérésis](#réglages-avancés)). |
| Sonde de température extérieure | aucune | oui | Capteur `sensor` de classe `temperature`. Prioritaire sur la température de l'entité météo, qui prend le relais si la sonde est indisponible. |
| Capteur de soleil | aucun | oui | Mode froid, facultatif : capteur `sensor` de classe `illuminance` comparé au seuil de soleil. Sans lui, le capteur de luminosité du jour et nuit sert. |
| Seuil de soleil | aucun | oui | Mode froid, facultatif : luminosité à partir de laquelle le ciel est jugé ensoleillé, à la place de la météo (nécessite le capteur de soleil ou celui du jour et nuit ; soleil perdu sous 70 % du seuil par défaut). |
| Ouverture garantie | activée | oui | Plage d'ouverture en mode froid, même sans soleil. Désactivée, seul le soleil sur la façade ouvre les volets. |
| Ouverture garantie : début / fin | `11:00` – `15:00` | oui | Horaires de cette plage. |

## Sécurité

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Capteurs d'ouverture | aucun | non | Portes et fenêtres (`binary_sensor`) qui bloquent toute fermeture tant qu'elles sont ouvertes. Voir [Capteurs d'ouverture](ouvertures.md). |

## Notifications

Voir [Notifications](notifications.md). Sauf la première, ces options sont **globales** : elles se règlent dans la **Configuration commune** du panneau, et les modifier ne recharge aucun groupe.

| Option | Par défaut | Portée | Description |
| --- | --- | --- | --- |
| Prévenir pour ce groupe | activée | groupe | Coupe toutes les alertes du groupe. |
| Destinataires | aucun | globale | Entités `notify` ; sans elles, rien n'est envoyé. |
| Fermeture bloquée | activée, `15 min` | globale | Délai de `0` à `240 min`. |
| Volet indisponible | activée, `30 min` | globale | Délai de `1` à `1440 min`. |
| Journées chaudes et froides | activée | globale | Entrée et sortie de chaque mode. |

## Réglages avancés

Réglages **globaux** : ils se règlent uniquement dans l'onglet **Configuration commune** du [panneau](panneau.md#réglages-avancés) (section repliée en bas de page) et s'appliquent à tous les groupes, sans surcharge possible par groupe. Ils n'apparaissent pas dans le formulaire natif. Ces réglages affinent la réactivité des journées chaudes et froides ; les valeurs par défaut évitent les allers-retours des volets et conviennent à la plupart des installations. Dans le panneau, la section indique combien de valeurs s'écartent des valeurs par défaut, et le bouton **Rétablir les valeurs par défaut** les rétablit. Une modification recharge tous les groupes.

| Option | Par défaut | Portée | Description |
| --- | --- | --- | --- |
| Journée chaude : hystérésis de sortie | `2 °C` | globale | La journée reste chaude tant que le maximum prévu ne descend pas sous le seuil moins cette valeur. De `0` à `10 °C`. |
| Journée froide : hystérésis de sortie | `2 °C` | globale | Le mode froid prend fin au-dessus du seuil plus cette valeur. De `0` à `10 °C`. |
| Journée froide : confirmation d'un changement de température | `30 min` | globale | Durée pendant laquelle la température doit rester de l'autre côté de la limite pour entrer dans le mode froid ou en sortir. De `0` à `240 min`. |
| Journée froide : élévation solaire minimale | `5°` | globale | Hauteur minimale du soleil pour profiter de ses apports. Plus basse que celle de la chaleur : le soleil d'hiver est bas. De `0` à `45°`. |
| Journée froide : confirmation d'un changement d'ensoleillement | `15 min` | globale | Durée pendant laquelle le soleil doit rester gagné ou perdu avant d'ouvrir ou de fermer. De `0` à `120 min`. |
| Journée froide : soleil perdu sous | `70 %` | globale | Avec un seuil de soleil, pourcentage du seuil sous lequel le soleil est perdu, une fois les volets ouverts. De `10` à `100 %` (`100 %` : pas d'hystérésis). |
| Journée froide : états météo ensoleillés | `sunny`, `partlycloudy` | globale | États de l'entité météo considérés comme ciel dégagé, sans seuil de soleil. Aucun état coché : seul un seuil de soleil peut ouvrir les volets pour le soleil. |
| Prévisions météo : intervalle de lecture | `30 min` | globale | Intervalle entre deux lectures des prévisions. De `5` à `240 min`. |

## Valeurs fixes

| Valeur | Rôle |
| --- | --- |
| `1 min` | Nouvel essai de lecture des prévisions après un échec. |
| `1 min` | Intervalle d'évaluation des règles, en plus de chaque changement d'un capteur de luminosité (jour et nuit ou soleil) ou d'ouverture. |
