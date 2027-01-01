# Horaires et jour / nuit

Deux réglages décident si les volets peuvent être ouverts : la **plage horaire**, qui fixe des bornes, et la **méthode jour / nuit**, qui décide du moment exact à l'intérieur de ces bornes.

## Plage horaire

Les volets ne peuvent être ouverts qu'entre l'**heure d'ouverture** et l'**heure de fermeture**. En dehors, ils sont toujours fermés (règle **Nuit**, cible `0 %`), quelle que soit la luminosité ou la météo.

- Le samedi et le dimanche, les horaires du **week-end** remplacent individuellement les horaires de la semaine lorsqu'ils sont renseignés.
- L'heure d'ouverture est incluse dans la plage, l'heure de fermeture en est exclue.
- La plage doit commencer et finir le même jour.
- Sans capteur de luminosité, une [journée froide](froid.md) avance la fermeture au coucher du soleil. Avec un capteur, la luminosité reste prioritaire.

## Choisir une méthode jour / nuit

Une seule méthode s'applique ; dans le panneau, choisissez-la dans la section **Jour et nuit** : seuls ses réglages sont affichés.

![Choix de la méthode jour / nuit](screenshots/section-jour-nuit.png)

| Méthode | Ouverture | Fermeture | Quand la choisir |
| --- | --- | --- | --- |
| **Horaires seuls** | Heure d'ouverture | Heure de fermeture | Rythme fixe, sans capteur. |
| **Lever et coucher du soleil** | Lever du soleil (± décalage), pas avant l'heure d'ouverture | Coucher du soleil (± décalage), pas après l'heure de fermeture | Pas de capteur de luminosité, mais suivre les saisons. |
| **Capteur de luminosité** | Luminosité au-dessus du seuil d'ouverture pendant le délai | Luminosité sous le seuil de fermeture pendant le délai | Réagir à la lumière réelle : matin sombre, orage, soir couvert. |

## Lever et coucher du soleil

Les heures sont calculées chaque jour d'après la position de votre domicile configurée dans Home Assistant.

- Les volets s'ouvrent au **lever du soleil + décalage** et se ferment au **coucher du soleil + décalage**. Un décalage négatif avance l'action : `-30` au coucher ferme 30 minutes avant le coucher du soleil.
- La plage horaire reste une borne : l'heure effective est la plus tardive des deux pour l'ouverture, la plus précoce des deux pour la fermeture. Pour suivre uniquement le soleil, réglez une plage large, par exemple `00:00` – `23:59`.
- La raison du capteur **Règle active** indique la plage effective, par exemple `hors plage horaire (08:12–17:05, lever du soleil, coucher du soleil)`.
- Un décalage qui ferait sortir l'heure de la journée est ramené à minuit. Les jours sans lever ou sans coucher du soleil (régions polaires), seule la plage horaire s'applique.
- Si un capteur de luminosité est configuré, il est prioritaire et cette option est ignorée.

## Capteur de luminosité

Le passage au jour ou à la nuit n'a lieu qu'après **confirmation** : la luminosité doit rester au-delà du seuil pendant tout le **délai de confirmation** (10 minutes par défaut). Un nuage ou un phare de voiture ne fait pas bouger les volets.

![Passage au jour en cours de confirmation](screenshots/jour-nuit-confirmation.png)

- **Seuils stricts** : à égalité avec un seuil, la transition ne se déclenche pas. Entre les deux seuils (par défaut `200` et `500 lx`), l'état ne change pas.
- **Avant l'heure d'ouverture** : les volets restent fermés, mais la confirmation est suivie. Si la luminosité dépasse le seuil d'ouverture pendant tout le délai avant l'heure d'ouverture, les volets s'ouvrent **dès le début de la plage**. Si la lumière arrive moins d'un délai avant, l'ouverture a lieu à la fin du délai.
- **Capteur indisponible** (absent, inconnu, valeur non numérique ou non finie) : l'état jour / nuit déjà établi est conservé dans la plage horaire et les délais en cours sont annulés.

### Heures estimées

La lumière décide, mais le panneau et la carte annoncent une heure probable pour la prochaine ouverture ou fermeture. Un même seuil est franchi chaque jour à peu près à la même **hauteur du soleil**, propre à votre capteur et à son exposition : l'intégration relève cette hauteur dans l'historique des 14 derniers jours et la convertit en heure, ce qui suit les saisons.

| Affichage | Signification |
| --- | --- |
| **vers 17:20**, entre 17:05 et 17:35 | Heure habituelle, et fourchette observée les jours précédents. |
| **vers 17:20**, approximatif | Moins de 3 jours observés : d'après le lever ou le coucher du soleil. |
| **17:20** | Heure sûre : le seuil est franchi et le délai court, ou la plage horaire décidera avant la lumière. |
| **dès 30 lx**, **sous 20 lx** | L'heure habituelle est dépassée : le passage aura lieu dès que le seuil sera franchi. |

- Ces heures sont **informatives** : elles ne changent aucune décision. Un ciel très couvert ou un orage décale l'heure réelle.
- L'apprentissage utilise l'historique de Home Assistant (intégration `recorder`), puis est conservé même si cet historique est purgé. Le capteur ne doit pas être exclu de l'historique.
- Changer de capteur, de seuil ou de délai relance l'apprentissage depuis l'historique disponible.

### Mouvements des journées chaudes et froides

En [journée chaude](chaleur.md) ou [froide](froid.md), le panneau et la carte annoncent aussi les mouvements dus au soleil. L'heure où il atteint et quitte la façade est calculée d'après l'orientation et l'élévation minimale.

| Situation | Annonce |
| --- | --- |
| Journée chaude, soleil pas encore sur la façade | **Fermeture à 30 %** à l'arrivée du soleil, puis la fermeture du soir. |
| Journée chaude, soleil sur la façade | **Réouverture** quand le soleil quitte la façade, puis la fermeture du soir. |
| Froid, volets fermés | **Ouverture** à l'arrivée du soleil ou au début de la plage garantie ; rien s'il n'y en a plus aujourd'hui. |
| Froid, ouverts par le soleil | **Fermeture** quand le soleil quitte la façade, ou à la fin de la plage garantie. |
| Froid, plage garantie | **Fermeture** à la fin de la plage, ou plus tard si le soleil prend le relais. |
| Nuit, en mode froid | **Ouverture** du lendemain, s'il fait encore froid. |

La course du soleil est connue, pas les nuages : en mode froid, ces heures supposent un ciel dégagé.

### Au démarrage de Home Assistant

Au démarrage ou au rechargement de l'intégration, le jour et la nuit ne sont pas encore connus. Dans la plage horaire, **aucun ordre n'est envoyé** avant confirmation lumineuse (règle **En attente**, `waiting`) : les volets gardent leur position, notamment pendant le démarrage de Zigbee2MQTT. Si le jour a déjà eu lieu, l'intégration s'en souvient : le soir, elle annonce toujours l'ouverture du lendemain.

- Une luminosité au-dessus du seuil d'ouverture pendant tout le délai confirme le jour ; sous le seuil de fermeture, la nuit.
- Entre les seuils, l'attente continue sans limite de temps.
- Une mesure inutilisable interrompt la confirmation, qui recommence entièrement au retour du capteur.
- La fermeture hors plage horaire reste prioritaire, même pendant cette attente.

## Exemples

Réglages : plage `08:00` – `20:00`, seuils `500` / `200 lx`, délai de `10 min`.

| Situation | Décision |
| --- | --- |
| 07:30, hors plage horaire | **Nuit**, cible `0 %`, quelle que soit la luminosité. |
| En état nuit, 600 lx observés pendant 10 minutes à partir de 08:00 | **Jour** à 08:10, cible `100 %`. |
| Il fait 600 lx depuis 07:00 | **Jour** dès 08:00 : le délai a été confirmé avant la plage. |
| La luminosité dépasse 500 lx à 07:55 | **Jour** à 08:05, à la fin du délai. |
| En état jour, 150 lx observés pendant 10 minutes | **Nuit**, cible `0 %`. Une baisse plus courte ne suffit pas. |
| En état jour, le capteur devient indisponible | Maintien en **jour** ; une confirmation de nuit en cours est annulée. |
| Redémarrage à 09:00, capteur indisponible | **En attente** : aucun ordre, les volets gardent leur position. |
| Redémarrage à 09:00, le capteur indique 600 lx | Aucun ordre pendant 10 minutes, puis **jour**. Un volet ouvert ne se ferme pas entre-temps. |
| Redémarrage à 18:00, le capteur indique 150 lx | Aucun ordre pendant 10 minutes, puis **nuit**. |
| Sans capteur, il est 09:00 | **Jour** immédiatement, sauf si une règle chaleur ou froid s'applique. |
| Suivi du soleil, décalage `-30` au coucher ; coucher à 17:10 | **Nuit** à 16:40. |
| Suivi du soleil ; en été, lever à 06:00 | Ouverture à 08:00 : l'heure d'ouverture reste la borne. |
