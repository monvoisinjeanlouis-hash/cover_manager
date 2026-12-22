# Journées froides (bêta)

Par temps froid, l'essentiel de la chaleur se perd **la nuit** à travers les vitrages, alors que le soleil apporte de la chaleur gratuite le jour. Le mode froid ferme donc les volets dès le coucher du soleil (ou à la nuit tombée avec un capteur de luminosité), les ouvre en grand quand le soleil est sur la façade, et peut garantir une plage d'ouverture pour ne pas rester dans le noir.

![Mode froid : soleil sur la façade](screenshots/statut-froid-soleil.png)

## Réglages

Section **Météo et soleil**, bloc **Journée froide (bêta)** (désactivé par défaut) :

| Réglage | Par défaut | Rôle |
| --- | --- | --- |
| Prévisions météo | — | Entité `weather`. **Obligatoire**, même avec une sonde : elle donne l'état du ciel et la température de secours. |
| Seuil de froid | `6 °C` | Température **actuelle** à partir de laquelle (et en dessous) le mode froid s'active. |
| Sonde de température extérieure | aucune | Capteur `sensor` de classe `temperature`, facultatif. Prioritaire sur la température de l'entité météo. |
| Capteur de soleil | aucun | Capteur `sensor` de classe `illuminance`, facultatif. Mesure le soleil pour le seuil de soleil à la place du [capteur de luminosité](horaires-jour-nuit.md) du jour et nuit. |
| Seuil de soleil | aucun | Facultatif, nécessite le capteur de soleil ou, à défaut, le [capteur de luminosité](horaires-jour-nuit.md) du jour et nuit. Luminosité (en lux) à partir de laquelle le ciel est jugé ensoleillé, à la place de l'état de l'entité météo. |
| Ouverture garantie | activée | Plage pendant laquelle les volets restent ouverts, même sans soleil. |
| Ouverture garantie : début / fin | `11:00` – `15:00` | Horaires de cette plage. |

![Section Météo et soleil](screenshots/section-meteo.png)

## Quand le mode froid s'active-t-il ?

Le mode froid suit la **température extérieure actuelle**, réévaluée tout au long de la journée : une matinée glaciale suivie d'un après-midi doux repasse en fonctionnement normal, et un refroidissement en fin de journée active le mode froid.

- **Source de la température** : la sonde extérieure si elle est choisie, plus précise et plus souvent mise à jour que le fournisseur météo. Si elle est absente, indisponible ou non numérique, la température actuelle de l'entité météo (attribut `temperature`) prend le relais. Le panneau indique la source utilisée.
- **Le maximum prévu n'intervient pas** : il ne sert qu'aux [journées chaudes](chaleur.md).

Pour ne pas ouvrir et fermer les volets à chaque variation de température :

| Protection | Effet |
| --- | --- |
| **Hystérésis** | Le mode froid s'active au seuil ou en dessous, et ne prend fin qu'au-dessus du seuil plus `2 °C` (par exemple `6 °C` / `8 °C`) (réglable, voir [Réglages avancés](options.md#réglages-avancés)). |
| **Confirmation de 30 minutes** | L'entrée comme la sortie doivent se maintenir 30 minutes (réglable, voir [Réglages avancés](options.md#réglages-avancés)). Un retour passager de l'autre côté de la limite fait recommencer le délai. Au démarrage, la température actuelle est adoptée immédiatement. |
| **Maintien le soir** | Une fois les volets fermés pour le soir (coucher du soleil, ou nuit tombée avec un capteur de luminosité), le mode froid est conservé jusqu'au lendemain : un redoux du soir ne les rouvre pas. |
| **Mesure indisponible** | L'état déjà établi est conservé, sans confirmation en cours. |

Quand la température remonte, le panneau annonce l'heure de fin du mode froid si elle se maintient :

![Mode froid : fin annoncée](screenshots/statut-fin-froid.png)

## Que font les volets en mode froid ?

```mermaid
flowchart TD
    A{"Soleil sur la façade et ciel dégagé ?<br>(azimut dans la plage de la façade, élévation ≥ 5°,<br>météo sunny ou partlycloudy, ou luminosité ≥ seuil de soleil,<br>confirmé pendant 15 min)"} -- Oui --> S["Froid ensoleillé (cold_sun) : cible 100 %"]
    A -- Non --> B{"Dans la plage d'ouverture garantie ?<br>(11:00–15:00 par défaut, si activée)"}
    B -- Oui --> O["Froid, plage ouverte (cold_open) : cible 100 %"]
    B -- Non --> C["Froid, fermé (cold) : cible 0 %"]
```

![Mode froid : ciel couvert, volets fermés](screenshots/statut-froid-ferme.png)

- **Soir** : sans capteur de luminosité, la fermeture est avancée au **coucher du soleil** si l'heure de fermeture est plus tardive ; avec le suivi du soleil, le décalage au coucher s'applique. Avec un capteur de luminosité, celui-ci reste **prioritaire** : les volets se ferment à la nuit tombée (luminosité sous le seuil de fermeture pendant le délai de confirmation), au plus tard à l'heure de fermeture. L'ouverture du matin n'est jamais retardée.
- **Soleil sur la façade** : azimut dans la plage de la façade et élévation d'au moins `5°`. Ce minimum est plus bas que celui de la protection chaleur : le soleil d'hiver est bas et entre loin dans les pièces. Le ciel est jugé dégagé quand l'entité météo est à l'état `sunny` ou `partlycloudy`. Ce minimum et ces états sont réglables dans les [réglages avancés](options.md#réglages-avancés).
- **Seuil de soleil (facultatif)** : avec un capteur, ce seuil remplace l'état du ciel donné par l'entité météo, souvent trop général pour une maison donnée. Le ciel est jugé dégagé quand la luminosité atteint le seuil ; une fois les volets ouverts pour le soleil, il ne l'est plus que sous **70 % du seuil**, réglable (par exemple `20 000 lx` / `14 000 lx`), pour ne pas battre quand la mesure oscille. Le soleil doit toujours être sur la façade, et la confirmation de 15 minutes s'applique. Si le capteur est indisponible, l'entité météo prend le relais. Repère : un plein soleil d'hiver donne plusieurs dizaines de milliers de lux, un ciel couvert quelques milliers ; observez l'historique de votre capteur pour choisir.

- **Capteur de soleil (facultatif)** : par défaut, le seuil de soleil se compare au capteur de luminosité du jour et nuit. Ce capteur convient mal s'il est à l'ombre, orienté au nord, ou s'il sature à quelques milliers de lux : il ne verra jamais le plein soleil d'une façade sud. Choisissez alors un capteur de soleil dédié, exposé comme la façade. Il est propre à la section **Météo et soleil** : chaque groupe peut avoir le sien, et il fonctionne aussi sans capteur de luminosité pour le jour et nuit (horaires seuls ou lever et coucher du soleil, avec fermeture au coucher du soleil). S'il est indisponible, l'entité météo prend le relais, sans repli sur le capteur du jour et nuit.
- **Changement d'ensoleillement** : un passage du soleil à l'ombre, ou l'inverse, doit durer **15 minutes** (réglable, voir [Réglages avancés](options.md#réglages-avancés)). Un nuage passager ne fait pas bouger les volets. Le premier passage de la journée s'applique immédiatement.
- **Plage d'ouverture garantie** : les volets restent ouverts même si le capteur de luminosité indique la nuit (orage, ciel très sombre), tant que l'on est dans la plage horaire. Désactivée, seuls les rayons du soleil sur la façade ouvrent les volets.
- **Sinon** : les volets sont fermés, y compris le matin entre l'heure d'ouverture et le début de la plage garantie si le soleil n'est pas sur la façade.
- **Priorité** : la journée chaude passe avant le mode froid. Les [capteurs d'ouverture](ouvertures.md) bloquent toujours les fermetures.

> **Orientation de la façade :** pour bien capter le soleil d'hiver, une plage d'environ ±80° autour de la direction de la façade convient : est `10`–`170°`, sud `100`–`260°`, ouest `190`–`350°`, nord `280`–`80°`. En été, la protection chaleur se déclenche alors aussi quand le soleil arrive de biais.

## Une journée type

**21 décembre, grand soleil, 2 °C toute la journée**, vers 48° de latitude nord (lever 08:54, coucher 17:12). Ouverture à 08:30, plage garantie 11:00–15:00, plages d'azimut ci-dessus. Le soleil, bas sur l'horizon, passe du sud-est (135° à 09:30) au sud-ouest (223° à 16:00).

```mermaid
gantt
    title Journée froide ensoleillée : position des volets par façade
    dateFormat HH:mm
    axisFormat %H:%M
    section Nord
    Fermé            :done, 08:30, 11:00
    Ouvert (garantie):active, 11:00, 15:00
    Fermé            :done, 15:00, 17:12
    section Est
    Fermé            :done, 08:30, 09:40
    Ouvert (soleil)  :crit, 09:40, 11:00
    Ouvert (garantie):active, 11:00, 15:00
    Fermé            :done, 15:00, 17:12
    section Sud
    Fermé            :done, 08:30, 09:40
    Ouvert (soleil)  :crit, 09:40, 16:30
    Fermé            :done, 16:30, 17:12
    section Ouest
    Fermé            :done, 08:30, 11:00
    Ouvert (garantie):active, 11:00, 13:30
    Ouvert (soleil)  :crit, 13:30, 16:30
    Fermé            :done, 16:30, 17:12
```

Après 17:12, tous les volets sont fermés. Par **temps gris toute la journée**, les quatre façades sont fermées le matin, ouvertes de 11:00 à 15:00, puis fermées jusqu'au lendemain.

Sur la carte de tableau de bord, chaque groupe indique son état froid et la température :

<img src="screenshots/carte-froid.png" alt="Carte en mode froid" width="380">

## Exemples

Réglages : seuil `6 °C`, plage garantie `11:00` – `15:00`.

| Situation | Décision |
| --- | --- |
| 3 °C, ciel couvert, 09:30 | **Froid, fermé**, cible `0 %`. |
| Même journée à 11:00 | **Froid, plage ouverte**, cible `100 %`. |
| Ciel dégagé, soleil à 12° dans l'axe de la façade, 10:00 | **Froid ensoleillé**, cible `100 %` : 12° suffit, même sous l'élévation minimale de la chaleur. |
| Le ciel se couvre à 15:30 pendant 10 minutes, puis se dégage | Aucun changement : il faut 15 minutes. |
| Orage à 12:00, la luminosité passe sous le seuil de fermeture | Volets **ouverts** : plage d'ouverture garantie. |
| Sans capteur de luminosité, fermeture configurée à 22:00, coucher du soleil à 17:12 | Fermeture à **17:12**. |
| Avec capteur de luminosité, fermeture configurée à 22:00, coucher du soleil à 17:12, luminosité sous le seuil à 17:25 | Fermeture à **17:25** plus le délai de confirmation : la luminosité est prioritaire sur le coucher du soleil. |
| La température monte de 5 °C à 7 °C | Le mode froid continue ; il prend fin après 30 minutes au-dessus de 8 °C. |
| 3 °C le matin, 9 °C dès 13:00 | Mode froid le matin, fonctionnement normal à partir de 13:30. |
| 8 °C à 15:00, 5 °C à partir de 15:40 | Normal, puis mode froid à 16:10 : fermeture si le soleil n'est pas sur la façade. |
| La température oscille entre 5,5 °C et 6,5 °C toutes les 20 minutes | Aucun changement : chaque passage doit durer 30 minutes. |
| Mode froid au coucher du soleil (17:12), 9 °C à 19:00 | Les volets restent fermés jusqu'au lendemain. |
| Maximum prévu 2 °C, mais 10 °C maintenant | Pas de mode froid : seule la température actuelle compte. |
| Sonde indisponible | La température de l'entité météo prend le relais. |
| Sonde choisie, mais aucune entité météo | Pas de mode froid : l'entité météo est obligatoire. |
| Interrupteur **Journée froide** désactivé | Fonctionnement normal, quelle que soit la température. |
