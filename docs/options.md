# Options

Toutes les options se règlent depuis le [panneau de gestion](panneau.md), ou depuis **Paramètres > Appareils et services > Simple Cover Manager > Configurer**. La colonne **Commune** indique les options qui peuvent être héritées de la [configuration commune](panneau.md#configuration-commune).

## Général

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Nom du groupe | — | non | Nom de l'appareil et préfixe de ses entités. |
| Volets à piloter | — | non | Entités `cover` du groupe (au moins une). |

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
| Journée chaude : activer | activé | oui | Interrupteur du bloc **Journée chaude**. |
| Seuil de journée chaude | `28 °C` | oui | Maximum prévu à partir duquel la journée est chaude. |
| Position en cas de chaleur | `30 %` | oui | Ouverture demandée quand le soleil est sur la façade. |
| Élévation solaire minimale | `15°` | oui | Hauteur minimale du soleil pour la protection chaleur. |
| Journée froide : activer | désactivé | oui | Interrupteur du bloc **Journée froide (bêta)**. |
| Seuil de froid | `6 °C` | oui | Température actuelle à partir de laquelle (et en dessous) le mode froid s'active ; il prend fin `2 °C` au-dessus. |
| Sonde de température extérieure | aucune | oui | Capteur `sensor` de classe `temperature`. Prioritaire sur la température de l'entité météo, qui prend le relais si la sonde est indisponible. |
| Seuil de soleil | aucun | oui | Mode froid, facultatif : luminosité à partir de laquelle le ciel est jugé ensoleillé, à la place de la météo (nécessite un capteur de luminosité ; soleil perdu sous 70 % du seuil). |
| Ouverture garantie | activée | oui | Plage d'ouverture en mode froid, même sans soleil. Désactivée, seul le soleil sur la façade ouvre les volets. |
| Ouverture garantie : début / fin | `11:00` – `15:00` | oui | Horaires de cette plage. |

## Orientation de la façade

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Azimut solaire min / max de la façade | `90°` – `270°` | non | Plage d'azimut du soleil dans laquelle il éclaire la façade. Une plage qui traverse le nord (`280` – `80°`) est acceptée. |

## Sécurité

| Option | Par défaut | Commune | Description |
| --- | --- | --- | --- |
| Capteurs d'ouverture | aucun | non | Portes et fenêtres (`binary_sensor`) qui bloquent toute fermeture tant qu'elles sont ouvertes. Voir [Capteurs d'ouverture](ouvertures.md). |

## Valeurs fixes

Ces valeurs ne sont pas réglables ; elles évitent les allers-retours des volets.

| Valeur | Rôle |
| --- | --- |
| `2 °C` | Hystérésis des journées chaudes (sous le seuil) et du mode froid (au-dessus du seuil). |
| `30 min` | Confirmation d'un changement de mode froid. |
| `15 min` | Confirmation d'un changement d'ensoleillement en mode froid. |
| `5°` | Élévation minimale du soleil en mode froid. |
| `sunny`, `partlycloudy` | États météo considérés comme ciel dégagé. |
| `30 min` | Intervalle de lecture des prévisions (`1 min` après un échec). |
| `1 min` | Intervalle d'évaluation des règles, en plus de chaque changement d'un capteur de luminosité ou d'ouverture. |
