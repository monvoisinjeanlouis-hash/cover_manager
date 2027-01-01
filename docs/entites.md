# Entités créées

Pour chaque groupe, Simple Cover Manager crée un appareil portant le nom du groupe, avec quatre entités :

| Entité | Rôle |
| --- | --- |
| Interrupteur **Automatisme actif** | Met le groupe en pause (`off`) ou le réactive (`on`). En pause, aucun ordre n'est envoyé. |
| Interrupteur **Journée chaude** | Active ou désactive la [protection chaleur](chaleur.md) du groupe. |
| Interrupteur **Journée froide** | Active ou désactive le mode journée froide (bêta) du groupe. |
| Capteur **Règle active** | Règle appliquée, position cible et raison de la décision. |

Les interrupteurs **Journée chaude** et **Journée froide** modifient directement l'option correspondante du groupe : ils restent synchronisés avec les bascules du panneau et du formulaire d'options, et conservent leur état après un redémarrage. Les changer recharge le groupe, comme un enregistrement depuis le panneau. Cette activation est toujours propre au groupe, même quand il hérite de la section **Météo et soleil** de la [configuration commune](panneau.md#configuration-commune).

## Capteur « Règle active »

Son état est la règle active : `paused`, `waiting`, `night`, `day`, `heat`, `cold`, `cold_sun` ou `cold_open` (voir [Algorithme de décision](algorithme.md#les-règles)).

| Attribut | Description |
| --- | --- |
| `position_cible` | Position demandée, de `0` à `100`, ou `null` en pause ou en attente au démarrage. |
| `raison` | Explication lisible de la décision, par exemple `froid (3 °C), soleil sur la façade : apports solaires`. |
| `fermeture_bloquee_par` | Capteurs d'ouverture actuellement ouverts, susceptibles de bloquer une fermeture. |
| `temperature_max_prevue` | Température maximale prévue aujourd'hui, ou `null` sans entité météo ou sans prévision. |
| `temperature_actuelle` | Température actuelle lue par le mode froid (sonde extérieure, sinon entité météo), ou `null` s'il est désactivé ou sans mesure. |
| `regle_depuis` | Date et heure du dernier changement de règle ou de cible. |
| `details` | Facteurs de la décision, vide en pause (voir ci-dessous). |
| `prochains_changements` | Prochains mouvements possibles depuis l'état actuel, dans l'ordre : l'ouverture si les volets sont fermés pour la nuit, sinon la fermeture du soir et le mouvement dû au soleil ou au mode froid, chacun avec `type` (`ouverture` ou `fermeture`), `heure`, `cible`, `soleil` (heure ajustée au lever ou au coucher) et `selon_luminosite` (la luminosité décide) et `statut` : `horaire` (fixée par la plage), `confirme` (seuil franchi, délai en cours), `estime` (d'après les jours précédents), `calcule` (d'après la course du soleil), `retard` (estimation dépassée sans que le seuil soit franchi : `heure` n'est alors qu'une borne, et `inhabituel` indique si toute la fourchette est dépassée) ou `borne` (aucune estimation possible). Une estimation donne aussi `jours_observes` (`0` : d'après le lever ou le coucher du soleil), `au_plus_tot` et `au_plus_tard`. En journée chaude ou froide, `motif` précise la cause : `chaleur`, `fin_chaleur`, `soleil_froid`, `fin_soleil`, `plage_garantie` ou `fin_plage_garantie` ; `sauf_soleil` et `si_froid` signalent une condition ; vide en pause et en attente de confirmation au démarrage. |
| `journal` | Derniers événements du groupe, du plus récent au plus ancien (40 au plus), chacun avec `heure` et `type` : `ouverture` ou `fermeture` (ordre envoyé, avec `regle`, `cible`, `raison`, `volets` et `renvoi`), `manuel` (`volets`, `position`, `cible`), `bloque` (`volets`, `ouvertures`), `pause` ou `reprise`. |
| `volets` | Pour chaque volet : `entity_id`, `position`, dernière cible mémorisée (`cible_memorisee`) et `statut` : `a_la_cible`, `ordre_envoye`, `en_mouvement`, `deplace_manuellement`, `fermeture_bloquee`, `indisponible`, `sans_ordre`, `position_non_geree`, `non_verifiable` ou `en_attente`. |

Les attributs `regle_depuis`, `details`, `volets`, `prochains_changements` et `journal` servent au diagnostic en direct et ne sont pas enregistrés dans l'historique.

### Contenu de `details`

| Clé | Contenu |
| --- | --- |
| `plage_horaire` | `ouverture`, `fermeture`, `week_end`, `dans_la_plage`, `ouverture_soleil`, `fermeture_soleil`, `fermeture_froid`. |
| `jour` | État jour (`true`), nuit (`false`) ou indéterminé (`null`). |
| `luminosite` | `capteur`, `valeur`, `seuil_ouverture`, `seuil_fermeture`, `delai` ; `null` sans capteur. |
| `confirmation` | Passage jour / nuit en cours : `vers`, `depuis`, `echeance`. |
| `chaleur` | `active`, `max_prevu`, `seuil`, `journee_chaude`, `evaluee` ; de jour, si la journée est chaude, position du soleil (`azimut`, `elevation`, `azimut_min`, `azimut_max`, `elevation_min`) et `facade_ensoleillee`. |
| `prevision` | `entite`, `max_prevu` et `probleme` (cause d'une prévision indisponible). |
| `froid` | `active`, `journee_froide`, `temperature`, `source` (`sonde` ou `meteo`), `sonde`, `seuil`, `seuil_sortie`, `changement_temperature` (fin de confirmation en cours), `maintien_soir` ; en mode froid de jour, aussi `meteo`, `ciel_degage`, position du soleil, `soleil_mesure`, `facade_ensoleillee`, `plage_ouverte`, `dans_plage_ouverte` et `changement_prevu` (changement d'ensoleillement en cours). |
| `prochains` | Identique à `prochains_changements`. |
| `frise` | Périodes du jour : `soleil` (soleil sur la façade, liste de `[début, fin]`) et `garantie` (plage d'ouverture garantie en mode froid, ou `null`). |

## Exemples d'automatisation

Être prévenu quand une fenêtre bloque la fermeture du soir :

```yaml
triggers:
  - trigger: template
    value_template: >
      {{ state_attr('sensor.sejour_regle_active', 'fermeture_bloquee_par') | length > 0
         and is_state('sensor.sejour_regle_active', 'night') }}
actions:
  - action: notify.notify
    data:
      message: "Volets du séjour : fermeture bloquée par une fenêtre ouverte."
```

Mettre l'automatisme en pause pendant une fête :

```yaml
actions:
  - action: switch.turn_off
    target:
      entity_id: switch.sejour_automatisme_actif
```
