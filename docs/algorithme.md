# Algorithme de décision

Cette page décrit précisément comment Simple Cover Manager choisit la position des volets. Pour une présentation de chaque fonctionnalité, voir les guides [Horaires et jour / nuit](horaires-jour-nuit.md), [Journées chaudes](chaleur.md), [Journées froides](froid.md) et [Capteurs d'ouverture](ouvertures.md).

## Cycle d'évaluation

Chaque groupe est évalué **toutes les minutes**, et immédiatement à chaque changement de ses capteurs de luminosité (jour et nuit, soleil) ou de ses capteurs d'ouverture. Une évaluation se déroule en deux étapes :

1. **Calcul de la cible du groupe** : une règle et une position, de `0` à `100 %`, communes à tous les volets du groupe.
2. **Application à chaque volet** : envoi de l'ordre, sauf si le volet y est déjà, a déjà reçu cette cible, ou si une fermeture est bloquée.

## Les règles

| Règle | État du capteur | Cible | Quand |
| --- | --- | --- | --- |
| Pause | `paused` | aucune | L'interrupteur **Automatisme actif** est désactivé. |
| En attente | `waiting` | aucune | Au démarrage, avec un capteur de luminosité, tant que le jour ou la nuit n'est pas confirmé. |
| Nuit | `night` | `0 %` | Hors de la plage horaire, ou nuit confirmée. |
| Chaleur | `heat` | position de chaleur | Journée chaude prévue et soleil sur la façade. |
| Froid ensoleillé | `cold_sun` | `100 %` | Mode froid, soleil sur la façade par ciel dégagé. |
| Froid, plage ouverte | `cold_open` | `100 %` | Mode froid, dans la plage d'ouverture garantie. |
| Froid, fermé | `cold` | `0 %` | Mode froid, le reste de la journée. |
| Jour | `day` | `100 %` | Dans la plage horaire, de jour, sans règle thermique. |

**Ordre de priorité** : pause, puis plage horaire et nuit, puis journée chaude, puis mode froid, puis jour. La journée chaude l'emporte toujours sur le mode froid, même si les seuils se chevauchent. Une seule exception à la nuit : en mode froid, la plage d'ouverture garantie l'emporte sur une nuit lumineuse (temps très sombre), mais jamais sur la plage horaire.

Les capteurs d'ouverture ne changent pas la cible : ils bloquent son application lorsqu'elle ferme un volet.

## 1. Calcul de la cible du groupe

```mermaid
flowchart TD
    A{"Automatisme actif ?"} -- Non --> P["Pause : aucune cible, aucun ordre"]
    A -- Oui --> F0["Mise à jour du mode froid<br>(température actuelle, hystérésis, 30 min)"]
    F0 --> B{"Dans la plage horaire ?<br>(resserrée au lever/coucher du soleil si l'option est active sans capteur ;<br>fermeture au coucher du soleil en mode froid sans capteur)"}
    B -- Non --> N["Nuit : cible 0 %"]
    B -- Oui --> C{"État jour / nuit ?"}
    C -- "Non initialisé" --> S{"Capteur de luminosité configuré ?"}
    S -- Non --> H
    S -- Oui --> T{"Mesure utilisable et seuil confirmé pendant le délai ?"}
    T -- Non --> W["En attente : aucune cible, aucun ordre"]
    T -- "Seuil d'ouverture dépassé" --> H
    T -- "Sous le seuil de fermeture" --> G
    C -- Nuit --> D{"Capteur de luminosité configuré ?"}
    D -- Non --> H{"Journée chaude activée et prévue,<br>et sun.sun présent ?"}
    D -- Oui --> V{"Mesure lumineuse utilisable ?"}
    V -- Non --> G
    V -- Oui --> E{"Luminosité > seuil d'ouverture pendant le délai ?"}
    E -- Non --> G
    E -- Oui --> H
    C -- Jour --> F{"Luminosité < seuil de fermeture pendant le délai ?"}
    F -- Oui --> G
    F -- Non --> H
    G{"Mode froid et dans la<br>plage d'ouverture garantie ?"} -- Non --> N
    G -- Oui --> H
    H -- Oui --> I{"Soleil sur la façade ?"}
    I -- Oui --> K["Chaleur : position configurée"]
    I -- Non --> R
    H -- Non --> R{"Mode froid actif ?"}
    R -- Non --> J["Jour : cible 100 %"]
    R -- Oui --> X["Règle froid<br>(schéma ci-dessous)"]
```

### Plage horaire du jour

1. Heures d'ouverture et de fermeture, remplacées le week-end par les horaires du week-end s'ils sont renseignés.
2. Avec le suivi du soleil (sans capteur de luminosité) : ouverture au plus tard du lever décalé et de l'heure d'ouverture, fermeture au plus tôt du coucher décalé et de l'heure de fermeture.
3. En mode froid, sans capteur de luminosité : fermeture avancée au coucher du soleil (décalé si le suivi du soleil est actif). Avec un capteur, la luminosité reste prioritaire et ferme à la nuit tombée.

L'heure d'ouverture est incluse, l'heure de fermeture exclue.

### Jour / nuit

- **Sans capteur** : le jour commence dès l'entrée dans la plage horaire.
- **Avec capteur** : un passage au jour (luminosité > seuil d'ouverture) ou à la nuit (luminosité < seuil de fermeture) doit durer tout le délai de confirmation. Les seuils sont stricts.
- Hors plage horaire, l'état est forcé à la nuit, mais la confirmation du jour continue d'être suivie : une lumière déjà établie ouvre dès le début de la plage.
- Mesure inutilisable : l'état établi est conservé et les confirmations en cours sont annulées. Au démarrage, aucun ordre tant que rien n'est confirmé.

### Journée chaude

Active quand le maximum prévu aujourd'hui atteint le seuil ; elle le reste jusqu'à ce que la prévision descende sous le seuil moins `2 °C`. Le soleil est sur la façade quand son azimut est dans la plage de la façade et son élévation au moins égale à l'élévation minimale.

### Mode froid

Évalué à chaque cycle, avant la plage horaire qu'il peut raccourcir :

```mermaid
flowchart TD
    A{"Interrupteur Journée froide<br>et entité météo ?"} -- Non --> OFF["Pas de mode froid"]
    A -- Oui --> T{"Température lue ?<br>(sonde, sinon météo)"}
    T -- Non --> KEEP["État conservé"]
    T -- Oui --> L{"Limite : seuil si pas en mode froid,<br>seuil + 2 °C si en mode froid"}
    L --> W{"Température ≤ limite ?<br>(= mode froid souhaité)"}
    W --> FIRST{"Première évaluation ?"}
    FIRST -- Oui --> ADOPT["Adopté immédiatement"]
    FIRST -- Non --> SAME{"Identique à l'état actuel ?"}
    SAME -- Oui --> KEEP2["État conservé, délai annulé"]
    SAME -- Non --> EVE{"Sortie demandée après la fermeture<br>au coucher du soleil ?"}
    EVE -- Oui --> HOLD["Maintenu jusqu'au lendemain"]
    EVE -- Non --> SUS{"Changement maintenu 30 min ?"}
    SUS -- Non --> WAIT["Changement en attente"]
    SUS -- Oui --> SWITCH["Changement appliqué"]
```

En mode froid, la cible est choisie ainsi :

```mermaid
flowchart TD
    A{"Soleil sur la façade et ciel dégagé ?<br>(élévation ≥ 5°, météo sunny ou partlycloudy<br>ou luminosité ≥ seuil de soleil,<br>changement confirmé pendant 15 min)"} -- Oui --> S["Froid ensoleillé (cold_sun) : 100 %"]
    A -- Non --> B{"Dans la plage d'ouverture garantie ?"}
    B -- Oui --> O["Froid, plage ouverte (cold_open) : 100 %"]
    B -- Non --> C["Froid, fermé (cold) : 0 %"]
```

## 2. Application de la cible à chaque volet

```mermaid
flowchart TD
    A{"Cible déjà mémorisée pour ce volet ?"} -- Oui --> B["Aucun ordre : déplacement manuel respecté"]
    A -- Non --> C{"Volet absent, inconnu ou indisponible ?"}
    C -- Oui --> D["Aucun ordre : nouvel essai à la prochaine évaluation"]
    C -- Non --> E{"Volet immobile déjà à la cible ?"}
    E -- Oui --> F["Aucun ordre : cible mémorisée"]
    E -- Non --> G{"Ouverture détectée et cible inférieure à la position actuelle ?"}
    G -- Oui --> H["Fermeture bloquée : nouvel essai à la prochaine évaluation"]
    G -- Non --> I{"Position réglable ?"}
    I -- Oui --> J["Envoyer la position et mémoriser la cible"]
    I -- Non --> K{"Cible à 0 % ou 100 % ?"}
    K -- Oui --> L["Envoyer fermer ou ouvrir et mémoriser la cible"]
    K -- Non --> M["Avertissement : aucun ordre, cible mémorisée"]
```

- Sans position connue, un volet `open` est considéré à `100 %` et un volet `closed` à `0 %`. Une position partielle ne peut pas être vérifiée.
- La cible calculée peut différer de la position réelle : fermeture bloquée, volet déplacé à la main, ou volet sans positions intermédiaires.
- **Réappliquer** oublie les cibles mémorisées : la cible courante est renvoyée à tous les volets.

## Anti-rebond : récapitulatif

Les valeurs indiquées dans cette page sont celles par défaut ; celles marquées réglables se modifient dans les [réglages avancés](options.md#réglages-avancés) de la configuration commune, pour tous les groupes.

| Mécanisme | Valeur | Évite |
| --- | --- | --- |
| Délai de confirmation lumineuse | `10 min` (réglable) | Un nuage ou un phare qui ferait basculer jour / nuit. |
| Écart entre seuils de luminosité | `200` / `500 lx` (réglables) | Les allers-retours autour d'un seuil unique. |
| Hystérésis journée chaude | `2 °C` (réglable) | Une révision de prévision qui rouvrirait les volets. |
| Hystérésis mode froid | `2 °C` (réglable) | Les allers-retours quand la température oscille autour du seuil. |
| Confirmation du mode froid | `30 min` (réglable) | Une variation passagère de température. |
| Maintien du mode froid le soir | jusqu'au lendemain | Une réouverture après la fermeture du soir (coucher du soleil, ou nuit tombée avec un capteur). |
| Confirmation de l'ensoleillement | `15 min` (réglable) | Un nuage passager en mode froid. |
| Cible mémorisée par volet | — | Renvoyer un ordre identique, et écraser un déplacement manuel. |
