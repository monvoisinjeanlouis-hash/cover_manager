# Simple Cover Manager

Simple Cover Manager est une intégration personnalisée [Home Assistant](https://www.home-assistant.io/) qui pilote automatiquement plusieurs volets selon les horaires, la luminosité extérieure, les prévisions météo et l'orientation solaire.

## Fonctionnalités

- Sélection de plusieurs entités `cover` dans une seule configuration.
- Horaires d'ouverture et de fermeture différents en semaine et le week-end.
- Passage automatique en mode jour ou nuit selon la luminosité extérieure.
- Sans capteur de luminosité : ouverture au lever et fermeture au coucher du soleil, avec un décalage réglable en minutes.
- Délai configurable pour éviter les changements dus à une variation lumineuse passagère.
- Fermeture partielle anticipée les jours chauds : la température maximale prévue par une entité `weather` déclenche la protection dès l'arrivée du soleil sur la façade, sans attendre que la chaleur s'installe.
- Hystérésis sur la prévision pour éviter les allers-retours quand elle est révisée autour du seuil.
- **Bêta** — gestion des journées froides : fermeture au coucher du soleil, ouverture en grand quand le soleil est sur la façade, plage d'ouverture garantie (désactivable) pour ne pas rester dans le noir, volets fermés le reste du temps.
- Interrupteur d'activation pour la gestion des journées chaudes et pour celle des journées froides.
- Blocage de toute fermeture tant qu'une porte ou une fenêtre configurée est ouverte.
- Interrupteur pour mettre temporairement l'automatisme en pause.
- Capteur indiquant la règle active, la position cible et la raison de la décision.
- Panneau de gestion dans l'interface, avec un raccourci facultatif dans le menu latéral.
- Carte de tableau de bord illustrée : règle active, position, plage horaire du jour et prochains changements de chaque groupe.
- Configuration commune : horaires, méthode jour/nuit, météo et soleil réglés une fois, puis hérités ou personnalisés section par section dans chaque groupe.

## Installation

### Via HACS (recommandé)

[![Ouvrir votre instance Home Assistant et afficher ce dépôt dans HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=monvoisinjeanlouis-hash&repository=cover_manager&category=integration)

[![Ouvrir votre instance Home Assistant et commencer la configuration de Simple Cover Manager.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cover_manager)

1. Cliquez sur le premier bouton ci-dessus, ou ajoutez `https://github.com/monvoisinjeanlouis-hash/cover_manager` comme dépôt personnalisé dans HACS, catégorie **Intégration**.
2. Cliquez sur **Télécharger**, puis redémarrez Home Assistant.
3. Cliquez sur le second bouton ci-dessus, ou suivez les étapes de la section [Configuration](#configuration).

### Installation manuelle

1. Téléchargez la dernière version depuis les [tags du dépôt](https://github.com/monvoisinjeanlouis-hash/cover_manager/tags).
2. Copiez `custom_components/cover_manager` dans le dossier `custom_components` de votre configuration Home Assistant.
3. Redémarrez Home Assistant, puis cliquez sur le second bouton ci-dessus pour ajouter l'intégration.

> **Migration depuis l'ancien domaine `volets_manager` :** Home Assistant identifie une intégration par son domaine. Après ce renommage, supprimez l'ancienne intégration dans **Paramètres > Appareils et services**, retirez l'ancien dossier `custom_components/volets_manager`, installez la nouvelle version, puis ajoutez **Simple Cover Manager**. Les options de l'ancienne entrée devront être configurées à nouveau.

## Configuration

1. Dans **Paramètres > Appareils et services**, cliquez sur **Ajouter une intégration**.
2. Recherchez **Simple Cover Manager**.
3. Saisissez un nom pour le groupe et sélectionnez les volets à piloter.
4. Ouvrez ensuite **Configurer** pour ajuster les options.

### Panneau de gestion

Simple Cover Manager ajoute une page **Gestion des volets** (`/cover-manager`), réservée aux administrateurs. Elle permet de :

- voir pour chaque groupe la règle active, la position cible, la raison de la décision et depuis quand elle s'applique, ainsi que les ouvertures qui bloquent une fermeture ;
- comprendre la décision grâce à trois indicateurs : la **plage horaire du jour** (heures effectives, ajustées au lever et au coucher du soleil le cas échéant), l'état **jour / nuit** (luminosité mesurée comparée aux seuils et changement en cours de confirmation, avec son heure prévue) et **chaleur / froid**, qui indique si la journée est chaude, froide ou normale et pourquoi : maximum prévu comparé aux deux seuils, mode désactivé, ou prévision indisponible avec sa cause. Une journée chaude détaille la position du soleil par rapport à la façade ; une journée froide, le ciel dégagé ou non, le soleil sur la façade, la plage d'ouverture garantie et le changement d'ensoleillement en cours de confirmation ;
- voir pour chaque volet sa position et sa situation par rapport à la cible : à la cible, ordre envoyé, en mouvement, déplacé à la main, fermeture bloquée, indisponible, position non gérée… Survolez l'étiquette pour une explication ;
- mettre l'automatisme en pause ou le réactiver ;
- **Réappliquer** : oublier les cibles mémorisées et renvoyer la cible courante, y compris aux volets déplacés à la main ;
- modifier toutes les options d'un groupe, et son nom, sans passer par le formulaire natif. La section **Météo et soleil** regroupe l'entité météo, puis deux blocs **Journée chaude** et **Journée froide (bêta)**, chacun avec son interrupteur d'activation dans son en-tête ; un bloc désactivé garde ses réglages, grisés ;
- ajouter ou retirer des volets d'un groupe : la section **Volets du groupe** liste les volets pilotés, avec un bouton pour retirer chacun et un sélecteur pour en ajouter. Un volet déjà piloté par un autre groupe est signalé ;
- créer un groupe avec **Nouveau groupe** : nom, volets et options dans un seul formulaire, pré-rempli avec les valeurs par défaut ;
- supprimer un groupe avec **Supprimer le groupe**, après confirmation. Son interrupteur et son capteur sont supprimés avec lui. Supprimer le dernier groupe retire aussi cette page ;
- corriger ou supprimer un groupe qui n'a pas pu se charger : il est rechargé à l'enregistrement.

### Carte de tableau de bord

Simple Cover Manager fournit une carte pour vos tableaux de bord, chargée automatiquement : aucune ressource à déclarer. Dans le mode édition d'un tableau de bord, cliquez sur **Ajouter une carte** et cherchez **Simple Cover Manager**, ou ajoutez-la en YAML :

```yaml
type: custom:cover-manager-card
```

Pour chaque groupe, la carte affiche :

- la règle active et la position cible, avec la raison de la décision ;
- l'ouverture moyenne réelle des volets, et un repère pour la cible lorsqu'elle diffère ;
- la plage d'ouverture du jour sur 24 heures, avec l'heure actuelle ; une icône signale une heure ajustée au lever ou au coucher du soleil ;
- les **prochains changements** : prochaine ouverture et prochaine fermeture, aujourd'hui ou demain (horaires du week-end compris). Avec un capteur de luminosité, ces heures sont des bornes (*au plus tôt*, *au plus tard*) : un matin sombre retarde l'ouverture, un soir couvert avance la fermeture. Le jour même, l'ouverture annoncée tient compte de la confirmation lumineuse (déjà acquise, en cours ou à commencer) ;
- un passage jour/nuit en cours de confirmation, une journée chaude ou froide prévue et les ouvertures qui bloquent une fermeture ;
- un bouton pour mettre l'automatisme en pause ou le réactiver. Cliquer sur un groupe ouvre le détail du capteur **Règle active**.

Le bandeau résume l'état des groupes et le prochain changement, tous groupes confondus. Son illustration suit le soleil (jour ou nuit) et le thème clair ou sombre ; le volet dessiné descend selon l'ouverture moyenne demandée.

Contrairement au panneau de gestion, la carte est utilisable par tous les utilisateurs : elle ne lit que les entités du capteur et de l'interrupteur.

| Option | Description | Par défaut |
| --- | --- | --- |
| `title` | Titre du bandeau ; vide pour le masquer | `Volets` |
| `entities` | Capteurs **Règle active** des groupes à afficher, dans cet ordre | tous les groupes, par ordre alphabétique |
| `illustration` | Bandeau illustré | `true` |
| `show_timeline` | Plage horaire du jour | `true` |
| `show_next` | Prochains changements | `true` |
| `show_covers` | Position et situation de chaque volet | `false` |

```yaml
type: custom:cover-manager-card
title: Rez-de-chaussée
entities:
  - sensor.salon_regle_active
  - sensor.cuisine_regle_active
show_covers: true
```

### Journées chaudes et froides

La section **Météo et soleil** contient l'entité **Prévisions météo**, commune aux deux modes, puis deux blocs, chacun avec un interrupteur d'activation dans son en-tête :

| Bloc | Par défaut | Réglages |
| --- | --- | --- |
| **Journée chaude** | Activé | Seuil (`28 °C` max prévu), position en cas de chaleur (`30 %`), élévation solaire minimale (`15°`) |
| **Journée froide (bêta)** | Désactivé | Seuil (`6 °C` max prévu), plage d'ouverture garantie activée, de `11:00` à `15:00` |

Les deux modes ont besoin d'une entité météo et utilisent l'**orientation de la façade** du groupe. Leur fonctionnement est détaillé dans [Règle chaleur et prévisions météo](#règle-chaleur-et-prévisions-météo) et [Règle journée froide (bêta)](#règle-journée-froide-bêta).

### Configuration commune

Lorsque plusieurs groupes partagent les mêmes réglages, l'onglet **Configuration commune** du panneau permet de les définir une seule fois. Trois sections sont concernées :

| Section | Réglages hérités |
| --- | --- |
| Horaires | Heures d'ouverture et de fermeture, horaires du week-end |
| Jour et nuit | Méthode (horaires seuls, soleil ou capteur) et tous ses réglages |
| Météo et soleil | Prévisions météo, activation et seuil de journée chaude, position en cas de chaleur, élévation solaire minimale, activation et seuil de journée froide, activation et horaires de la plage d'ouverture garantie |

Dans chaque groupe, ces sections portent un sélecteur **Commune / Propre au groupe** :

- **Commune** : le groupe applique les valeurs de la configuration commune, affichées en lecture seule. Une modification de la configuration commune recharge automatiquement tous les groupes qui en héritent.
- **Propre au groupe** : le groupe garde ses propres valeurs. En passant de **Commune** à **Propre au groupe**, le formulaire est pré-rempli avec les valeurs communes, qu'il suffit d'ajuster.

L'héritage porte sur la section entière : une option facultative absente de la configuration commune (horaires du week-end, capteur de luminosité, entité météo) ne s'applique pas non plus au groupe qui en hérite. Les réglages propres au groupe sont conservés pendant l'héritage et réapparaissent si la section redevient personnalisée.

Le nom du groupe, ses volets, l'**orientation de la façade** (azimut min et max) et les capteurs d'ouverture ne sont jamais hérités.

Un nouveau groupe créé depuis le panneau hérite par défaut des trois sections. Les groupes existants gardent leurs propres réglages jusqu'à ce que vous choisissiez **Commune**. La configuration commune est conservée après un redémarrage ; tant qu'elle n'a pas été modifiée, elle contient les valeurs par défaut.

La case **Raccourci dans le menu**, en haut de la page, ajoute ou retire l'entrée **Volets** du menu latéral de Home Assistant. Ce réglage est commun à tous les groupes et conservé après un redémarrage ; le raccourci est affiché par défaut. Sans raccourci, la page reste accessible depuis la fiche de l'appareil (bouton **Visiter**) ou à l'adresse `/cover-manager`.

Après une mise à jour de l'intégration, rechargez la page du navigateur si l'ancienne version du panneau reste affichée.

### Options disponibles

Le passage du jour à la nuit se fait selon **une seule** des trois méthodes suivantes ; dans le panneau, il suffit de choisir la méthode dans la section **Jour et nuit**, et seuls ses réglages sont affichés :

- **Horaires seuls** : ouverture et fermeture aux heures configurées ;
- **Lever et coucher du soleil** : option *Suivre le lever et le coucher du soleil*, avec ses décalages ;
- **Capteur de luminosité** : capteur, seuils et délai de confirmation. Si un capteur est choisi, le suivi du soleil est ignoré.

Quelle que soit la méthode, les volets restent fermés en dehors de la plage horaire.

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
| Suivre le lever et le coucher du soleil | Sans capteur de luminosité, ouvre au lever et ferme au coucher du soleil (désactivé par défaut) |
| Décalage après le lever / le coucher | Minutes ajoutées à l'heure du lever ou du coucher, de `-240` à `240` ; une valeur négative avance l'action (`0` par défaut) |
| Prévisions météo | Entité `weather` fournissant des prévisions quotidiennes ; sans elle, les règles chaleur et froid sont désactivées |
| Activer la gestion des journées chaudes | Interrupteur du bloc **Journée chaude** (activé par défaut) |
| Seuil de journée chaude | Température maximale prévue à partir de laquelle la journée est considérée chaude (`28 °C` par défaut) |
| Position en cas de chaleur | Pourcentage d'ouverture demandé, par exemple `30 %` |
| Azimut solaire min / max | Plage d'azimut correspondant à la façade |
| Élévation solaire minimale | Hauteur minimale du soleil pour prendre en compte la chaleur |
| Activer la gestion des journées froides | Interrupteur du bloc **Journée froide** (bêta, désactivé par défaut) |
| Seuil de journée froide | Température maximale prévue sous laquelle la journée est considérée froide (`6 °C` par défaut) |
| Ouverture garantie | Active la plage d'ouverture garantie (activée par défaut). Désactivée, seul le soleil sur la façade ouvre les volets une journée froide |
| Ouverture garantie : début / fin | Plage pendant laquelle les volets restent ouverts une journée froide, même par temps sombre (`11:00` à `15:00` par défaut) |
| Capteurs d'ouverture | Fenêtres ou portes qui bloquent toute fermeture |

## Règles de fonctionnement

L'intégration évalue les règles toutes les minutes et lors de tout changement des capteurs configurés.

- **Attente au démarrage** (`waiting`) : dans la plage horaire, avec un capteur de luminosité configuré, aucun ordre avant confirmation du jour ou de la nuit.
- **Nuit** : hors de la plage horaire ou après confirmation de la nuit, la cible est `0 %` jusqu'à confirmation du jour.
- **Jour** : dans la plage horaire et lorsque les conditions lumineuses sont remplies, la cible est `100 %`.
- **Chaleur** (`heat`) : si la température maximale prévue aujourd'hui atteint le seuil et que le soleil éclaire suffisamment la façade, la cible est la position de chaleur configurée.
- **Journée froide** (bêta), si la température maximale prévue est sous le seuil froid :
  - **Froid ensoleillé** (`cold_sun`) : soleil sur la façade par ciel dégagé, cible `100 %` ;
  - **Froid, plage ouverte** (`cold_open`) : dans la plage d'ouverture garantie, cible `100 %` ;
  - **Froid, fermé** (`cold`) : le reste de la journée, cible `0 %`.
- **Pause** : aucun ordre n'est envoyé tant que l'interrupteur est désactivé.

Ordre de priorité : pause, puis plage horaire et nuit, puis **journée chaude**, puis **journée froide**, puis jour normal. La journée chaude l'emporte toujours sur la journée froide, même si les deux seuils se chevauchent. Les capteurs d'ouverture bloquent toute fermeture, quelle que soit la règle.

La position cible n'est envoyée que lorsqu'elle change par rapport à la dernière cible enregistrée pour chaque volet et que le volet n'est pas déjà à cette position. Cela évite de rouvrir systématiquement un volet déplacé manuellement tant qu'une nouvelle règle ne doit pas être appliquée. Si le volet ne fournit pas sa position, son état `open` est considéré comme ouvert à 100 % et son état `closed` comme fermé à 0 % ; une position partielle ne peut pas être vérifiée.

### Schémas de décision

#### 1. Calcul de la cible du groupe

```mermaid
flowchart TD
    A{"Automatisme actif ?"} -- Non --> P["Pause : aucune cible, aucun ordre"]
    A -- Oui --> B{"Dans la plage horaire ?<br>(resserrée au lever/coucher du soleil si l'option est active sans capteur ;<br>fermeture au coucher du soleil une journée froide)"}
    B -- Non --> N["Nuit : cible 0 %"]
    B -- Oui --> C{"État actuel ?"}
    C -- "Non initialisé" --> S{"Capteur de luminosité configuré ?"}
    S -- Non --> H
    S -- Oui --> T{"Mesure utilisable et seuil confirmé pendant le délai ?"}
    T -- Non --> W["Attente : aucune cible, aucun ordre"]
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
    G{"Journée froide et dans la<br>plage d'ouverture garantie ?"} -- Non --> N
    G -- Oui --> H
    H -- Oui --> I{"Soleil sur la façade ?"}
    I -- Oui --> K["Chaleur : cible configurée"]
    I -- Non --> R
    H -- Non --> R{"Journée froide activée et prévue ?"}
    R -- Non --> J["Jour : cible 100 %"]
    R -- Oui --> X["Règle journée froide<br>(schéma ci-dessous)"]
```

Le samedi et le dimanche, les horaires de week-end remplacent individuellement les horaires habituels lorsqu'ils sont renseignés. L'heure d'ouverture est incluse dans la plage, l'heure de fermeture en est exclue. La plage doit commencer et finir le même jour.

Les seuils de luminosité sont stricts : à égalité, la transition correspondante ne se déclenche pas. Sans capteur de luminosité configuré, le passage de nuit à jour est immédiat dans la plage horaire.

#### Lever et coucher du soleil (sans capteur de luminosité)

Si vous n'avez pas de capteur de luminosité extérieure, activez **Suivre le lever et le coucher du soleil**. Les heures sont calculées chaque jour à partir de la position de votre domicile configurée dans Home Assistant.

- Les volets s'ouvrent au **lever du soleil + décalage** et se ferment au **coucher du soleil + décalage**. Un décalage positif retarde l'action, un décalage négatif l'avance : par exemple `-30` au coucher ferme les volets 30 minutes avant le coucher du soleil.
- La plage horaire reste une borne : les volets ne s'ouvrent jamais avant l'**heure d'ouverture** et se ferment au plus tard à l'**heure de fermeture**. Pour suivre uniquement le soleil, réglez une plage large, par exemple `00:00` à `23:59`.
- L'heure effective est donc la plus tardive des deux pour l'ouverture et la plus précoce des deux pour la fermeture. La raison du capteur **Règle active** indique la plage effective, par exemple `hors plage horaire (08:12–17:05, lever du soleil, coucher du soleil)`.
- Un décalage qui ferait sortir l'heure de la journée est ramené à minuit. Les jours sans lever ou sans coucher du soleil (régions polaires), seule la plage horaire s'applique.
- Lorsqu'un capteur de luminosité est configuré, il reste prioritaire et cette option est ignorée.

Hors de la plage horaire, les volets restent fermés, mais la confirmation du jour continue d'être suivie : si la luminosité dépasse le seuil d'ouverture pendant tout le délai avant l'heure d'ouverture, les volets s'ouvrent **dès le début de la plage**. Si la lumière arrive moins d'un délai avant l'heure d'ouverture, l'ouverture a lieu à la fin du délai. Une baisse sous le seuil d'ouverture, même brève, fait recommencer le délai.

Si un capteur est configuré mais absent, indisponible, inconnu ou fournit une valeur non numérique ou non finie, l'état jour/nuit déjà établi est conservé dans la plage horaire et les délais de confirmation sont remis à zéro.

Au démarrage ou au rechargement de l'intégration, le jour et la nuit ne sont pas encore déterminés. Dans la plage horaire, **aucun ordre d'ouverture ou de fermeture n'est envoyé** avant confirmation lumineuse : les volets conservent leur position actuelle, notamment pendant le démarrage de Zigbee2MQTT. Une luminosité supérieure au seuil d'ouverture pendant tout le délai confirme le jour ; une luminosité inférieure au seuil de fermeture pendant tout le délai confirme la nuit. Entre les seuils ou à égalité, l'attente continue sans limite de temps. Toute mesure inutilisable interrompt la confirmation, qui doit recommencer intégralement au retour du capteur. La fermeture hors plage horaire reste prioritaire, même sans mesure lumineuse ou pendant cette attente.

#### Règle chaleur et prévisions météo

Attendre que la température extérieure mesurée atteigne un seuil revient souvent à fermer trop tard : le soleil a déjà chauffé la pièce pendant toute la matinée. Simple Cover Manager se fonde donc sur la **température maximale prévue aujourd'hui**, lue sur l'entité **Prévisions météo** (service `weather.get_forecasts`, prévisions quotidiennes). Lorsqu'elle atteint le **seuil de journée chaude**, la position de chaleur est appliquée **dès que le soleil atteint la façade**, même s'il fait encore frais dehors.

- Le soleil est considéré sur la façade lorsque son azimut est dans la plage configurée et que son élévation atteint le minimum. Lorsqu'il quitte la façade, les volets reviennent à `100 %`.
- Une journée reste considérée chaude jusqu'à ce que la prévision descende sous le seuil moins `2 °C` : une légère révision à la baisse ne rouvre pas les volets.
- Les prévisions sont relues au plus toutes les 30 minutes ; en cas d'échec, la dernière valeur du jour est conservée et la lecture est retentée chaque minute. Après un redémarrage, la prévision est donc disponible dès que l'entité météo est chargée. La prévision de la veille n'est jamais réutilisée.
- Seule l'entrée de prévision datée d'aujourd'hui est utilisée. Si le fournisseur n'en propose pas, la règle chaleur ne s'applique pas et un avertissement est journalisé.
- Sans entité météo configurée, ou si l'interrupteur **Journée chaude** est désactivé, la règle chaleur ne s'applique pas.

> **Mise à jour depuis une version utilisant un capteur de température :** le capteur de température extérieure n'est plus utilisé. Sélectionnez une entité **Prévisions météo** et vérifiez le **seuil de journée chaude**, qui porte désormais sur la température maximale prévue et non plus sur la température mesurée.

#### Règle journée froide (bêta)

Par temps froid, l'essentiel de la chaleur se perd **la nuit** à travers les vitrages, alors que le soleil apporte de la chaleur gratuite le jour. La règle journée froide ferme donc les volets dès le coucher du soleil, les ouvre en grand quand le soleil est sur la façade, et garantit une plage d'ouverture pour ne pas rester dans le noir.

Elle s'active quand l'interrupteur **Journée froide** est activé et que la **température maximale prévue aujourd'hui** (la même prévision que la règle chaleur) est inférieure ou égale au **seuil de journée froide**.

```mermaid
flowchart TD
    A{"Soleil sur la façade et ciel dégagé ?<br>(azimut dans la plage de la façade, élévation ≥ 5°,<br>météo sunny ou partlycloudy, confirmé pendant 15 min)"} -- Oui --> S["Froid ensoleillé (cold_sun) : cible 100 %"]
    A -- Non --> B{"Dans la plage d'ouverture garantie ?<br>(11:00–15:00 par défaut)"}
    B -- Oui --> O["Froid, plage ouverte (cold_open) : cible 100 %"]
    B -- Non --> C["Froid, fermé (cold) : cible 0 %"]
```

- **Soir** : la fermeture est avancée au **coucher du soleil** si l'heure de fermeture prévue est plus tardive, quelle que soit la méthode jour/nuit. Avec le suivi du soleil, le décalage au coucher s'applique. Un capteur de luminosité peut toujours fermer plus tôt un soir sombre. L'heure d'ouverture du matin n'est jamais retardée.
- **Soleil sur la façade** : l'azimut du soleil est dans la plage de la façade et son élévation atteint `5°`. Ce minimum est volontairement plus bas que l'élévation minimale de la protection chaleur : le soleil d'hiver est bas, et il entre loin dans les pièces. Le ciel est jugé dégagé quand l'entité météo est à l'état `sunny` ou `partlycloudy`.
- **Changement d'ensoleillement** : un passage du soleil à l'ombre, ou l'inverse, doit se maintenir **15 minutes** pour être appliqué. Un nuage passager ne fait pas bouger les volets. Le premier passage de la journée s'applique immédiatement.
- **Plage d'ouverture garantie** : les volets restent ouverts même si le capteur de luminosité indique la nuit (orage, ciel très sombre), tant que l'on est dans la plage horaire. Hors journée froide, elle n'a aucun effet. Elle se désactive par l'interrupteur **Ouverture garantie** : les volets restent alors fermés tant que le soleil n'est pas sur la façade.
- **Sinon** : les volets sont fermés, y compris le matin entre l'heure d'ouverture et le début de la plage garantie si le soleil n'est pas sur la façade.
- **Hystérésis** : une journée reste froide jusqu'à ce que la prévision dépasse le seuil plus `2 °C`.
- **Priorité** : la journée chaude passe avant la journée froide. Les capteurs d'ouverture bloquent toujours les fermetures.

> **Orientation de la façade :** la plage d'azimut sert aux deux modes. Pour bien capter le soleil d'hiver, une plage d'environ ±80° autour de la direction de la façade convient : est `10`–`170°`, sud `100`–`260°`, ouest `190`–`350°`, nord `280`–`80°`. En été, la protection chaleur se déclenchera alors aussi quand le soleil arrive de biais.

**Exemple : 21 décembre, grand soleil, maximum prévu 2 °C**, vers 48° de latitude nord (lever 08:54, coucher 17:12). Ouverture à 08:30, plage garantie 11:00–15:00, plages d'azimut ci-dessus. Le soleil, bas sur l'horizon, passe du sud-est (135° à 09:30) au sud-ouest (223° à 16:00).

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

Après 17:12, coucher du soleil, tous les volets sont fermés. Par **temps gris toute la journée**, les quatre façades sont fermées le matin, ouvertes de 11:00 à 15:00, puis fermées jusqu'au lendemain.

| Situation (journée froide, seuil 6 °C) | Décision |
| --- | --- |
| Maximum prévu 3 °C, ciel couvert, 09:30 | **Froid, fermé**, cible `0 %`. |
| Même journée à 11:00 | **Froid, plage ouverte**, cible `100 %`. |
| Ciel dégagé, soleil à 12° au-dessus de l'horizon dans l'axe de la façade, 10:00 | **Froid ensoleillé**, cible `100 %` : 12° suffit, même sous l'élévation minimale de la chaleur. |
| Le ciel se couvre à 15:30 pendant 10 minutes, puis se dégage | Aucun changement : il faut 15 minutes. |
| Orage à 12:00, la luminosité passe sous le seuil de fermeture | Les volets restent **ouverts** : plage d'ouverture garantie. |
| Heure de fermeture 22:00, capteur de luminosité à 40 lx à 17:00, coucher du soleil à 17:12 | Fermeture à **17:12**, sans attendre que la luminosité passe sous le seuil de fermeture. |
| La prévision passe de 5 °C à 7 °C dans la journée | La journée reste froide ; elle cesse de l'être au-dessus de 8 °C. |
| Maximum prévu 10 °C | Pas de journée froide : fonctionnement normal. |
| Interrupteur **Journée froide** désactivé | Fonctionnement normal, quelle que soit la prévision. |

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
| Seuil de journée chaude | 28 °C (max prévu) |
| Position de chaleur | 30 % |

| Situation | Décision |
| --- | --- |
| À 07:30, hors plage horaire | **Nuit**, cible `0 %`, quelle que soit la luminosité. |
| En état nuit, 600 lx sont observés pendant 10 minutes à partir de 08:00 | Passage en **jour** à 08:10, cible `100 %`. Avant confirmation, la cible reste `0 %`. |
| Il fait 600 lx depuis 07:00 | Passage en **jour** dès 08:00 : le délai a été confirmé avant la plage horaire. |
| La luminosité dépasse 500 lx à 07:55 | Passage en **jour** à 08:05, à la fin du délai. |
| En état jour, 150 lx sont observés pendant 10 minutes | Passage en **nuit**, cible `0 %`. Une baisse plus courte ne suffit pas. |
| À 10:00, il fait encore 20 °C, la météo prévoit 32 °C et le soleil arrive sur la façade | **Chaleur**, cible `30 %`, sans attendre que la température monte. |
| La météo prévoit 25 °C | Les volets restent à `100 %` toute la journée, même au soleil. |
| La prévision passe de 29 °C à 27 °C dans la journée | La chaleur reste active ; elle se désactive sous 26 °C. |
| La cible est `0 %`, le volet est à `100 %` et une fenêtre configurée est ouverte | La fermeture est **bloquée**. Quand la fenêtre se ferme, une nouvelle évaluation peut envoyer l'ordre. |
| La cible `100 %` n'est pas encore mémorisée et le volet immobile indique déjà `100 %` | Aucun ordre d'ouverture n'est envoyé ; la cible est mémorisée. |
| La cible `100 %` est mémorisée, puis le volet est fermé manuellement | Aucun nouvel ordre tant que la cible reste `100 %`, même après une réévaluation. |
| Après redémarrage à 09:00, le capteur de luminosité configuré est indisponible | **Attente**, aucune cible ni aucun ordre : les volets ouverts, fermés ou partiellement ouverts gardent leur position. |
| Après redémarrage à 09:00, le capteur indique 600 lx | Aucun ordre pendant 10 minutes, puis passage en **jour** : un volet déjà ouvert ne se ferme pas entre-temps. |
| Après redémarrage à 18:00, le capteur indique 150 lx | Aucun ordre pendant 10 minutes, puis passage en **nuit**, cible `0 %`. |
| En état jour, le capteur de luminosité devient indisponible | Maintien en **jour** dans la plage horaire ; tout délai de confirmation de nuit en cours est annulé. |
| Aucun capteur de luminosité n'est configuré et il est 09:00 | Passage immédiat en **jour** selon les horaires, sauf si la règle chaleur s'applique. |
| Sans capteur, avec le suivi du soleil et un décalage de `-30` au coucher ; le soleil se couche à 17:10 | Passage en **nuit** à 16:40, cible `0 %`. |
| Sans capteur, avec le suivi du soleil ; en été, le soleil se lève à 06:00 | Ouverture à 08:00, l'heure d'ouverture configurée restant la borne. |

## Entités créées

Pour chaque configuration, Simple Cover Manager crée :

- un interrupteur nommé **Automatisme actif** ;
- un capteur nommé **Règle active**.

L'état du capteur est la règle active : `paused`, `waiting`, `night`, `day`, `heat`, `cold`, `cold_sun` ou `cold_open`.

Le capteur expose les attributs suivants :

- `position_cible` : position demandée, de `0` à `100`, ou `null` en pause ou en attente au démarrage ;
- `raison` : explication lisible de la règle courante ;
- `fermeture_bloquee_par` : liste des capteurs d'ouverture actuellement ouverts, susceptibles de bloquer une fermeture ;
- `temperature_max_prevue` : température maximale prévue aujourd'hui, ou `null` sans entité météo ou sans prévision disponible ;
- `regle_depuis` : date et heure du dernier changement de règle ou de cible ;
- `details` : facteurs de la décision (`plage_horaire`, `jour`, `luminosite`, `confirmation`, `chaleur`, `froid`, `prochains`), vide en pause. `froid` vaut `null` quand le mode froid est désactivé ;
- `prochains_changements` : prochaine ouverture et prochaine fermeture prévues par la plage horaire, chacune avec son `type` (`ouverture` ou `fermeture`), son `heure`, sa `cible`, `soleil` (heure ajustée au lever ou au coucher) et `selon_luminosite` (heure indicative, la luminosité décide) ; vide en pause ;
- `volets` : pour chaque volet, sa position, la dernière cible mémorisée (`cible_memorisee`) et son `statut` (`a_la_cible`, `ordre_envoye`, `en_mouvement`, `deplace_manuellement`, `fermeture_bloquee`, `indisponible`, `sans_ordre`, `position_non_geree`, `non_verifiable`, `en_attente`).

Les attributs `regle_depuis`, `details`, `volets` et `prochains_changements` servent au diagnostic en direct et ne sont pas enregistrés dans l'historique.

## Dépannage

- Ouvrez la page **Gestion des volets** : les indicateurs et l'étiquette de chaque volet expliquent la dernière décision.
- Vérifiez que le capteur de luminosité utilise des états numériques et que l'entité météo fournit des prévisions quotidiennes (attribut `temperature_max_prevue` du capteur **Règle active**).
- Si les volets ne bougent pas après un redémarrage, vérifiez que le capteur de luminosité configuré est disponible, puis attendez le délai de confirmation avec une luminosité supérieure au seuil d'ouverture ou inférieure au seuil de fermeture. Entre les seuils, ils conservent leur position. Le capteur **Règle active** indique `waiting` et la raison de l'attente.
- Si la journée froide ne s'active pas : vérifiez que l'interrupteur **Journée froide** est activé, qu'une entité météo est choisie et que `temperature_max_prevue` est inférieure ou égale au seuil. La tuile **Journée froide** du panneau indique la météo lue, la position du soleil et la plage garantie.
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

Cette intégration utilise uniquement les services et entités standards de Home Assistant. Les règles chaleur et froid nécessitent l'entité `sun.sun` pour le calcul de l'exposition solaire et une entité `weather` fournissant des prévisions quotidiennes ; la règle froid lit aussi l'état de cette entité (`sunny`, `partlycloudy`…) pour savoir si le ciel est dégagé. Le suivi du lever et du coucher du soleil utilise la latitude et la longitude configurées dans Home Assistant.
