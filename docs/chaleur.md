# Journées chaudes

Attendre que la température extérieure mesurée atteigne un seuil revient souvent à fermer trop tard : le soleil a déjà chauffé la pièce toute la matinée. Simple Cover Manager se fonde donc sur la **température maximale prévue aujourd'hui** : un jour annoncé chaud, les volets se ferment partiellement **dès que le soleil atteint la façade**, même s'il fait encore frais dehors.

![Journée chaude : soleil sur la façade](screenshots/statut-chaleur.png)

## Réglages

Section **Météo et soleil**, bloc **Journée chaude** (activé par défaut) :

| Réglage | Par défaut | Rôle |
| --- | --- | --- |
| Prévisions météo | — | Entité `weather` fournissant des prévisions quotidiennes. **Obligatoire.** |
| Seuil de journée chaude | `28 °C` | Maximum prévu à partir duquel la journée est chaude. |
| Position en cas de chaleur | `30 %` | Ouverture demandée quand le soleil est sur la façade. |
| Élévation solaire minimale | `15°` | Hauteur minimale du soleil pour qu'il chauffe la façade. |

L'**orientation de la façade** (azimut min et max) se règle dans chaque groupe : voir [Bien démarrer](getting-started.md#5-indiquer-lorientation-de-chaque-façade).

![Section Météo et soleil](screenshots/section-meteo.png)

## Fonctionnement

La règle **Chaleur** (`heat`) s'applique, de jour seulement, quand :

1. l'interrupteur **Journée chaude** est activé et une entité météo est choisie ;
2. le maximum prévu aujourd'hui atteint le seuil ;
3. le soleil est **sur la façade** : son azimut est dans la plage de la façade et son élévation atteint le minimum.

La cible devient alors la position de chaleur. Quand le soleil quitte la façade, les volets reviennent à `100 %`.

- **Hystérésis** : une journée reste chaude jusqu'à ce que la prévision descende sous le seuil moins `2 °C` (réglable, voir [Réglages avancés](options.md#réglages-avancés)). Une légère révision à la baisse ne rouvre pas les volets.
- **Lecture des prévisions** : au plus toutes les 30 minutes (réglable, voir [Réglages avancés](options.md#réglages-avancés)) (service `weather.get_forecasts`, prévisions quotidiennes). En cas d'échec, la dernière valeur du jour est conservée et la lecture est retentée chaque minute : après un redémarrage, la prévision est disponible dès que l'entité météo est chargée.
- Seule l'entrée de prévision **datée d'aujourd'hui** est utilisée ; celle de la veille n'est jamais réutilisée. Si le fournisseur n'en propose pas, la règle ne s'applique pas et un avertissement est journalisé.
- **Priorité** : la journée chaude passe avant la [journée froide](froid.md), même si les deux seuils se chevauchent. Les [capteurs d'ouverture](ouvertures.md) bloquent toujours les fermetures.

## Exemples

Réglages : seuil `28 °C`, position `30 %`.

| Situation | Décision |
| --- | --- |
| 10:00, il fait 20 °C, la météo prévoit 32 °C, le soleil arrive sur la façade | **Chaleur**, cible `30 %`, sans attendre que la température monte. |
| Même journée, le soleil quitte la façade | **Jour**, cible `100 %`. |
| La météo prévoit 25 °C | `100 %` toute la journée, même au soleil. |
| La prévision passe de 29 °C à 27 °C dans la journée | La chaleur reste active ; elle se désactive sous 26 °C. |
| Interrupteur **Journée chaude** désactivé ou pas d'entité météo | Fonctionnement normal. |

> **Mise à jour depuis une version utilisant un capteur de température :** le seuil de journée chaude porte désormais sur la température **maximale prévue**, et non plus sur la température mesurée. Sélectionnez une entité **Prévisions météo** et vérifiez le seuil.
