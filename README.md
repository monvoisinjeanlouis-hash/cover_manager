# Cover_Manager

Cover_Manager est une intégration personnalisée [Home Assistant](https://www.home-assistant.io/) qui pilote automatiquement plusieurs volets selon les horaires, la luminosité extérieure, la température et l'orientation solaire.

## Fonctionnalités

- Sélection de plusieurs entités `cover` dans une seule configuration.
- Horaires d'ouverture et de fermeture différents en semaine et le week-end.
- Passage automatique en mode jour ou nuit selon la luminosité extérieure.
- Délai configurable pour éviter les changements dus à une variation lumineuse passagère.
- Fermeture partielle lorsqu'il fait chaud et que le soleil atteint la façade.
- Hystérésis de température pour limiter les allers-retours autour du seuil de chaleur.
- Blocage de toute fermeture tant qu'une porte ou une fenêtre configurée est ouverte.
- Interrupteur pour mettre temporairement l'automatisme en pause.
- Capteur indiquant la règle active, la position cible et la raison de la décision.
- Panneau de gestion dans l'interface, avec un raccourci facultatif dans le menu latéral.

## Installation

### Via HACS

1. Ajoutez ce dépôt comme intégration personnalisée dans HACS.
2. Installez **Cover_Manager**.
3. Redémarrez Home Assistant.

### Installation manuelle

1. Copiez `custom_components/cover_manager` dans le dossier `custom_components` de votre configuration Home Assistant.
2. Redémarrez Home Assistant.

> **Migration depuis l'ancien domaine `volets_manager` :** Home Assistant identifie une intégration par son domaine. Après ce renommage, supprimez l'ancienne intégration dans **Paramètres > Appareils et services**, retirez l'ancien dossier `custom_components/volets_manager`, installez la nouvelle version, puis ajoutez **Cover_Manager**. Les options de l'ancienne entrée devront être configurées à nouveau.

## Configuration

1. Dans **Paramètres > Appareils et services**, cliquez sur **Ajouter une intégration**.
2. Recherchez **Cover_Manager**.
3. Saisissez un nom pour le groupe et sélectionnez les volets à piloter.
4. Ouvrez ensuite **Configurer** pour ajuster les options.

### Panneau de gestion

Cover_Manager ajoute une page **Gestion des volets** (`/cover-manager`), réservée aux administrateurs. Elle permet de :

- voir pour chaque groupe la règle active, la position cible, la raison de la décision, les ouvertures qui bloquent une fermeture et la position de chaque volet ;
- mettre l'automatisme en pause ou le réactiver ;
- **Réappliquer** : oublier les cibles mémorisées et renvoyer la cible courante, y compris aux volets déplacés à la main ;
- modifier toutes les options d'un groupe, et son nom, sans passer par le formulaire natif ;
- ajouter un nouveau groupe.

La case **Raccourci dans le menu**, en haut de la page, ajoute ou retire l'entrée **Volets** du menu latéral de Home Assistant. Ce réglage est commun à tous les groupes et conservé après un redémarrage ; le raccourci est affiché par défaut. Sans raccourci, la page reste accessible depuis la fiche de l'appareil (bouton **Visiter**) ou à l'adresse `/cover-manager`.

Après une mise à jour de l'intégration, rechargez la page du navigateur si l'ancienne version du panneau reste affichée.

### Options disponibles

| Option | Description |
| --- | --- |
| Volets à piloter | Entités `cover` contrôlées par l'intégration |
| Heure d'ouverture | Début de la plage de jour en semaine |
| Heure de fermeture | Fin de la plage de jour en semaine |
| Ouverture / fermeture (week-end) | Horaires facultatifs différents pour samedi et dimanche |
| Capteur de luminosité extérieure | Mesure utilisée pour détecter le jour et la nuit |
| Seuil d'ouverture | Luminosité minimale pour passer en mode jour |
| Seuil de fermeture | Luminosité sous laquelle passer en mode nuit |
| Délai de confirmation | Durée pendant laquelle la condition doit rester vraie |
| Capteur de température extérieure | Mesure utilisée pour activer le mode chaleur |
| Seuil de chaleur | Température d'entrée dans le mode chaleur |
| Position en cas de chaleur | Pourcentage d'ouverture demandé, par exemple `30 %` |
| Azimut solaire min / max | Plage d'azimut correspondant à la façade |
| Élévation solaire minimale | Hauteur minimale du soleil pour prendre en compte la chaleur |
| Capteurs d'ouverture | Fenêtres ou portes qui bloquent toute fermeture |

## Règles de fonctionnement

L'intégration évalue les règles toutes les minutes et lors de tout changement des capteurs configurés.

- **Attente au démarrage** (`waiting`) : dans la plage horaire, avec un capteur de luminosité configuré, aucun ordre avant confirmation du jour ou de la nuit.
- **Nuit** : hors de la plage horaire ou après confirmation de la nuit, la cible est `0 %` jusqu'à confirmation du jour.
- **Jour** : dans la plage horaire et lorsque les conditions lumineuses sont remplies, la cible est `100 %`.
- **Chaleur** : si la température atteint le seuil et que le soleil éclaire suffisamment la façade, la cible est la position de chaleur configurée.
- **Pause** : aucun ordre n'est envoyé tant que l'interrupteur est désactivé.

La position cible n'est envoyée que lorsqu'elle change par rapport à la dernière cible enregistrée pour chaque volet et que le volet n'est pas déjà à cette position. Cela évite de rouvrir systématiquement un volet déplacé manuellement tant qu'une nouvelle règle ne doit pas être appliquée. Si le volet ne fournit pas sa position, son état `open` est considéré comme ouvert à 100 % et son état `closed` comme fermé à 0 % ; une position partielle ne peut pas être vérifiée.

### Schémas de décision

#### 1. Calcul de la cible du groupe

```mermaid
flowchart TD
    A{"Automatisme actif ?"} -- Non --> P["Pause : aucune cible, aucun ordre"]
    A -- Oui --> B{"Dans la plage horaire ?"}
    B -- Non --> N["Nuit : cible 0 %"]
    B -- Oui --> C{"État actuel ?"}
    C -- "Non initialisé" --> S{"Capteur de luminosité configuré ?"}
    S -- Non --> H
    S -- Oui --> T{"Mesure utilisable et seuil confirmé pendant le délai ?"}
    T -- Non --> W["Attente : aucune cible, aucun ordre"]
    T -- "Seuil d'ouverture dépassé" --> H
    T -- "Sous le seuil de fermeture" --> N
    C -- Nuit --> D{"Capteur de luminosité configuré ?"}
    D -- Non --> H{"Température utilisable et sun.sun présent ?"}
    D -- Oui --> V{"Mesure lumineuse utilisable ?"}
    V -- Non --> N
    V -- Oui --> E{"Luminosité > seuil d'ouverture pendant le délai ?"}
    E -- Non --> N
    E -- Oui --> H
    C -- Jour --> F{"Luminosité < seuil de fermeture pendant le délai ?"}
    F -- Oui --> N
    F -- Non --> H
    H -- Non --> J["Jour : cible 100 %"]
    H -- Oui --> I{"Chaleur active et soleil sur la façade ?"}
    I -- Oui --> K["Chaleur : cible configurée"]
    I -- Non --> J
```

Le samedi et le dimanche, les horaires de week-end remplacent individuellement les horaires habituels lorsqu'ils sont renseignés. L'heure d'ouverture est incluse dans la plage, l'heure de fermeture en est exclue. La plage doit commencer et finir le même jour.

Les seuils de luminosité sont stricts : à égalité, la transition correspondante ne se déclenche pas. Sans capteur de luminosité configuré, le passage de nuit à jour est immédiat dans la plage horaire.

Si un capteur est configuré mais absent, indisponible, inconnu ou fournit une valeur non numérique ou non finie, l'état jour/nuit déjà établi est conservé dans la plage horaire et les délais de confirmation sont remis à zéro.

Au démarrage ou au rechargement de l'intégration, le jour et la nuit ne sont pas encore déterminés. Dans la plage horaire, **aucun ordre d'ouverture ou de fermeture n'est envoyé** avant confirmation lumineuse : les volets conservent leur position actuelle, notamment pendant le démarrage de Zigbee2MQTT. Une luminosité supérieure au seuil d'ouverture pendant tout le délai confirme le jour ; une luminosité inférieure au seuil de fermeture pendant tout le délai confirme la nuit. Entre les seuils ou à égalité, l'attente continue sans limite de temps. Toute mesure inutilisable interrompt la confirmation, qui doit recommencer intégralement au retour du capteur. La fermeture hors plage horaire reste prioritaire, même sans mesure lumineuse ou pendant cette attente.

L'état de chaleur s'active à partir du seuil de température et reste actif jusqu'à ce que la température descende en dessous du seuil moins `2 °C`. Le soleil est considéré sur la façade lorsque son azimut est dans la plage configurée et que son élévation atteint le minimum.

#### 2. Application de la cible à chaque volet

```mermaid
flowchart TD
    A{"Cible déjà mémorisée pour ce volet ?"} -- Oui --> B["Aucun ordre : déplacement manuel respecté"]
    A -- Non --> C{"Volet absent, inconnu ou indisponible ?"}
    C -- Oui --> D["Aucun ordre : réessayer à une prochaine évaluation"]
    C -- Non --> E{"Volet immobile déjà à la cible ?"}
    E -- Oui --> F["Aucun ordre : mémoriser la cible"]
    E -- Non --> G{"Ouverture détectée et cible inférieure à la position actuelle ?"}
    G -- Oui --> H["Fermeture bloquée : réessayer à une prochaine évaluation"]
    G -- Non --> I{"Position réglable ?"}
    I -- Oui --> J["Envoyer la position et mémoriser la cible"]
    I -- Non --> K{"Cible à 0 % ou 100 % ?"}
    K -- Oui --> L["Envoyer fermer ou ouvrir et mémoriser la cible"]
    K -- Non --> M["Avertissement : aucun ordre, cible mémorisée"]
```

Les capteurs d'ouverture s'appliquent à tous les volets du groupe et bloquent les fermetures, pas les ouvertures. Sans position connue, l'intégration estime la position à `0 %` pour un volet `closed`, et à `100 %` dans les autres cas pour décider si l'ordre constitue une fermeture. La cible calculée peut donc différer de la position réelle, notamment si une fermeture est bloquée ou si le volet ne gère pas les positions intermédiaires.

### Exemples concrets

Pour ces exemples, supposons que l'automatisme est actif et que les réglages sont :

| Réglage | Valeur |
| --- | --- |
| Plage horaire | 08:00 à 20:00 |
| Seuils de luminosité | Ouverture : 500 lx ; fermeture : 200 lx |
| Délai de confirmation | 10 minutes |
| Seuil de chaleur | 26 °C |
| Position de chaleur | 30 % |

| Situation | Décision |
| --- | --- |
| À 07:30, hors plage horaire | **Nuit**, cible `0 %`, quelle que soit la luminosité. |
| En état nuit, 600 lx sont observés pendant 10 minutes à partir de 08:00 | Passage en **jour**, cible `100 %`. Avant confirmation, la cible reste `0 %`. |
| En état jour, 150 lx sont observés pendant 10 minutes | Passage en **nuit**, cible `0 %`. Une baisse plus courte ne suffit pas. |
| En état jour, il fait 26 °C et le soleil éclaire la façade | **Chaleur**, cible `30 %`. Avec le soleil toujours sur la façade, la chaleur reste active à 25 °C ; elle se désactive en dessous de 24 °C. |
| La cible est `0 %`, le volet est à `100 %` et une fenêtre configurée est ouverte | La fermeture est **bloquée**. Quand la fenêtre se ferme, une nouvelle évaluation peut envoyer l'ordre. |
| La cible `100 %` n'est pas encore mémorisée et le volet immobile indique déjà `100 %` | Aucun ordre d'ouverture n'est envoyé ; la cible est mémorisée. |
| La cible `100 %` est mémorisée, puis le volet est fermé manuellement | Aucun nouvel ordre tant que la cible reste `100 %`, même après une réévaluation. |
| Après redémarrage à 09:00, le capteur de luminosité configuré est indisponible | **Attente**, aucune cible ni aucun ordre : les volets ouverts, fermés ou partiellement ouverts gardent leur position. |
| Après redémarrage à 09:00, le capteur indique 600 lx | Aucun ordre pendant 10 minutes, puis passage en **jour** : un volet déjà ouvert ne se ferme pas entre-temps. |
| Après redémarrage à 18:00, le capteur indique 150 lx | Aucun ordre pendant 10 minutes, puis passage en **nuit**, cible `0 %`. |
| En état jour, le capteur de luminosité devient indisponible | Maintien en **jour** dans la plage horaire ; tout délai de confirmation de nuit en cours est annulé. |
| Aucun capteur de luminosité n'est configuré et il est 09:00 | Passage immédiat en **jour** selon les horaires, sauf si la règle chaleur s'applique. |

## Entités créées

Pour chaque configuration, Cover_Manager crée :

- un interrupteur nommé **Automatisme actif** ;
- un capteur nommé **Règle active**.

Le capteur expose les attributs suivants :

- `position_cible` : position demandée, de `0` à `100`, ou `null` en pause ou en attente au démarrage ;
- `raison` : explication lisible de la règle courante ;
- `fermeture_bloquee_par` : liste des capteurs d'ouverture actuellement ouverts, susceptibles de bloquer une fermeture.

## Dépannage

- Vérifiez que les entités de capteur utilisent des états numériques.
- Si les volets ne bougent pas après un redémarrage, vérifiez que le capteur de luminosité configuré est disponible, puis attendez le délai de confirmation avec une luminosité supérieure au seuil d'ouverture ou inférieure au seuil de fermeture. Entre les seuils, ils conservent leur position. Le capteur **Règle active** indique `waiting` et la raison de l'attente.
- Vérifiez que les entités `cover` prennent en charge l'ouverture/fermeture ou la position.
- Si une fermeture est bloquée, contrôlez les entités sélectionnées dans **Capteurs d'ouverture**.
- Les journaux `info` indiquent les changements de règle, les demandes envoyées aux volets et l'activation ou la pause de l'automatisme. Les avertissements signalent notamment les capteurs configurés inutilisables et les positions non prises en charge. Une demande enregistrée ne garantit pas que le volet a terminé son déplacement.
- Activez le niveau `debug` pour voir chaque évaluation, les mesures, les ordres ignorés et les fermetures bloquées :

```yaml
logger:
  default: info
  logs:
    custom_components.cover_manager: debug
```

## Compatibilité

Cette intégration utilise uniquement les services et entités standards de Home Assistant. Elle dépend optionnellement de l'entité `sun.sun` pour le calcul de l'exposition solaire.
