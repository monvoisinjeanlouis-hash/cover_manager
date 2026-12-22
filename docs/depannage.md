# Dépannage

Commencez toujours par la page **Gestion des volets** : l'en-tête de chaque groupe donne la règle et sa raison, les trois tuiles expliquent la décision, et l'étiquette de chaque volet indique pourquoi il est, ou n'est pas, à la cible. Voir [Panneau de gestion](panneau.md).

## Problèmes fréquents

**Les volets ne bougent pas après un redémarrage.**
Avec un capteur de luminosité, aucun ordre n'est envoyé avant confirmation du jour ou de la nuit : le capteur **Règle active** indique `waiting`. Vérifiez que le capteur est disponible, puis attendez le délai de confirmation avec une luminosité au-dessus du seuil d'ouverture ou sous le seuil de fermeture. Entre les seuils, les volets gardent leur position. Voir [Au démarrage](horaires-jour-nuit.md#au-démarrage-de-home-assistant).

**Un volet ne revient pas à la cible.**
Son étiquette l'explique : **Déplacé à la main** (utilisez **Réappliquer**), **Fermeture bloquée** (une porte ou fenêtre est ouverte), **Position non gérée** (le volet ne gère pas les positions intermédiaires), **Indisponible**. Vérifiez aussi que l'entité `cover` prend en charge l'ouverture / fermeture ou la position.

**Une fermeture est bloquée sans raison apparente.**
Contrôlez les entités choisies dans **Sécurité > Capteurs d'ouverture** : l'attribut `fermeture_bloquee_par` du capteur **Règle active** liste celles qui sont ouvertes.

**La journée chaude ne s'active pas.**
Vérifiez que l'interrupteur **Journée chaude** est activé et qu'une entité météo est choisie, et que l'attribut `temperature_max_prevue` atteint le seuil. Si la tuile **Chaleur / froid** indique **Prévision du jour indisponible**, elle en donne la cause : l'entité météo doit fournir des prévisions **quotidiennes** avec une entrée datée d'aujourd'hui. La protection ne s'applique que de jour et quand le soleil est sur la façade : vérifiez l'**orientation de la façade**.

**Le mode froid ne s'active pas.**
Vérifiez que l'interrupteur **Journée froide** est activé, qu'une **entité météo** est choisie (obligatoire, même avec une sonde) et que l'attribut `temperature_actuelle` est inférieur ou égal au seuil **depuis 30 minutes**. La tuile **Chaleur / froid** indique la température lue et sa source, et l'heure du changement en attente.

**Le mode froid ne s'arrête pas.**
Il ne prend fin qu'au-dessus du seuil plus `2 °C`, maintenu 30 minutes (valeurs par défaut, réglables dans les [réglages avancés](options.md#réglages-avancés)). Après la fermeture du soir (coucher du soleil, ou nuit tombée avec un capteur de luminosité), il est conservé jusqu'au lendemain. Voir [Journées froides](froid.md#quand-le-mode-froid-sactive-t-il-).

**En mode froid, les volets restent fermés malgré le soleil.**
Le ciel doit être dégagé selon l'entité météo (`sunny` ou `partlycloudy`), le soleil dans la plage d'azimut de la façade et à au moins `5°` d'élévation, le tout pendant 15 minutes (valeurs par défaut, réglables dans les [réglages avancés](options.md#réglages-avancés)). La tuile **Chaleur / froid** détaille chacune de ces conditions.

**L'ancienne version du panneau reste affichée.**
Rechargez la page du navigateur après une mise à jour de l'intégration.

## Journaux

Les journaux `info` indiquent les changements de règle, les ordres envoyés aux volets et l'activation ou la pause de l'automatisme. Les avertissements signalent les capteurs configurés inutilisables, les prévisions indisponibles et les positions non prises en charge. Un ordre envoyé ne garantit pas que le volet a terminé son déplacement.

Activez le niveau `debug` pour voir chaque évaluation, les mesures, les ordres ignorés et les fermetures bloquées :

```yaml
logger:
  default: info
  logs:
    custom_components.cover_manager: debug
```

## Compatibilité

L'intégration n'utilise que des services et entités standards de Home Assistant :

- `sun.sun` pour la position du soleil (journées chaudes et froides) ;
- une entité `weather` avec prévisions quotidiennes (`weather.get_forecasts`) pour le maximum prévu, son état (`sunny`, `partlycloudy`…) pour le ciel, et son attribut `temperature` pour la température actuelle ;
- la latitude et la longitude de Home Assistant pour le lever et le coucher du soleil.
