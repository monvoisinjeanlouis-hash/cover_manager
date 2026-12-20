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
- Blocage de toute fermeture tant qu'une porte ou une fenêtre configurée est ouverte.
- Interrupteur pour mettre temporairement l'automatisme en pause.
- Capteur indiquant la règle active, la position cible et la raison de la décision.
- Panneau de gestion dans l'interface, avec un raccourci facultatif dans le menu latéral.
- Carte de tableau de bord illustrée : règle active, position, plage horaire du jour et prochains changements de chaque groupe.
- Configuration commune : horaires, méthode jour/nuit et protection chaleur réglés une fois, puis hérités ou personnalisés section par section dans chaque groupe.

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
- comprendre la décision grâce à trois indicateurs : la **plage horaire du jour** (heures effectives, ajustées au lever et au coucher du soleil le cas échéant), l'état **jour / nuit** (luminosité mesurée comparée aux seuils et changement en cours de confirmation, avec son heure prévue) et la **protection chaleur** (maximum prévu comparé au seuil, position du soleil par rapport à la façade) ;
- voir pour chaque volet sa position et sa situation par rapport à la cible : à la cible, ordre envoyé, en mouvement, déplacé à la main, fermeture bloquée, indisponible, position non gérée… Survolez l'étiquette pour une explication ;
- mettre l'automatisme en pause ou le réactiver ;
- **Réappliquer** : oublier les cibles mémorisées et renvoyer la cible courante, y compris aux volets déplacés à la main ;
- modifier toutes les options d'un groupe, et son nom, sans passer par le formulaire natif ;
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
- un passage jour/nuit en cours de confirmation, une journée chaude prévue et les ouvertures qui bloquent une fermeture ;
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

### Journées froides (bêta)

Activez l'interrupteur du bloc **Journée froide** (section **Météo et soleil**, entité météo requise) et réglez le **seuil de journée froide** (6 °C par défaut). Quand la température maximale prévue aujourd'hui est sous ce seuil (hystérésis de 2 °C) :

- les volets se ferment **au coucher du soleil** si l'heure de fermeture prévue est plus tardive : la nuit, le vitrage ne fait que perdre de la chaleur. L'ouverture du matin n'est jamais retardée ;
- de jour, **soleil sur la façade et ciel dégagé** (`sunny` ou `partlycloudy`, soleil à plus de 5° au-dessus de l'horizon) : ouverture complète pour profiter des apports solaires (règle `cold_sun`) ;
- pendant la **plage d'ouverture garantie** (11h–15h par défaut) : ouverture complète, même par temps sombre, pour ne pas rester dans le noir (règle `cold_open`) ;
- sinon (façade à l'ombre, ciel couvert) : **volets fermés** (règle `cold`) ;
- un changement d'ensoleillement doit durer 15 minutes pour être pris en compte.

Priorités : pause, plage horaire et nuit, puis **journée chaude** (toujours prioritaire sur le mode froid), puis journée froide. Une fenêtre ouverte bloque toujours une fermeture. La protection chaleur a elle aussi son interrupteur, activé par défaut.

### Configuration commune

Lorsque plusieurs groupes partagent les mêmes réglages, l'onglet **Configuration commune** du panneau permet de les définir une seule fois. Trois sections sont concernées :

| Section | Réglages hérités |
| --- | --- |
| Horaires | Heures d'ouverture et de fermeture, horaires du week-end |
| Jour et nuit | Méthode (horaires seuls, soleil ou capteur) et tous ses réglages |
| Météo et soleil | Prévisions météo, activation et seuil de journée chaude, position en cas de chaleur, élévation solaire minimale, activation et seuil de journée froide, plage d'ouverture garantie |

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
| Prévisions météo | Entité `weather` fournissant des prévisions quotidiennes ; sans elle, la règle chaleur est désactivée |
| Seuil de journée chaude | Température maximale prévue à partir de laquelle la journée est considérée chaude (`28 °C` par défaut) |
| Position en cas de chaleur | Pourcentage d'ouverture demandé, par exemple `30 %` |
| Azimut solaire min / max | Plage d'azimut correspondant à la façade |
| Élévation solaire minimale | Hauteur minimale du soleil pour prendre en compte la chaleur |
| Capteurs d'ouverture | Fenêtres ou portes qui bloquent toute fermeture |

## Règles de fonctionnement

L'intégration évalue les règles toutes les minutes et lors de tout changement des capteurs configurés.

- **Attente au démarrage** (`waiting`) : dans la plage horaire, avec un capteur de luminosité configuré, aucun ordre avant confirmation du jour ou de la nuit.
- **Nuit** : hors de la plage horaire ou après confirmation de la nuit, la cible est `0 %` jusqu'à confirmation du jour.
- **Jour** : dans la plage horaire et lorsque les conditions lumineuses sont remplies, la cible est `100 %`.
- **Chaleur** : si la température maximale prévue aujourd'hui atteint le seuil et que le soleil éclaire suffisamment la façade, la cible est la position de chaleur configurée.
- **Pause** : aucun ordre n'est envoyé tant que l'interrupteur est désactivé.

La position cible n'est envoyée que lorsqu'elle change par rapport à la dernière cible enregistrée pour chaque volet et que le volet n'est pas déjà à cette position. Cela évite de rouvrir systématiquement un volet déplacé manuellement tant qu'une nouvelle règle ne doit pas être appliquée. Si le volet ne fournit pas sa position, son état `open` est considéré comme ouvert à 100 % et son état `closed` comme fermé à 0 % ; une position partielle ne peut pas être vérifiée.

### Schémas de décision

#### 1. Calcul de la cible du groupe

```mermaid
flowchart TD
    A{"Automatisme actif ?"} -- Non --> P["Pause : aucune cible, aucun ordre"]
    A -- Oui --> B{"Dans la plage horaire ?<br>(resserrée au lever/coucher du soleil si l'option est active sans capteur)"}
    B -- Non --> N["Nuit : cible 0 %"]
    B -- Oui --> C{"État actuel ?"}
    C -- "Non initialisé" --> S{"Capteur de luminosité configuré ?"}
    S -- Non --> H
    S -- Oui --> T{"Mesure utilisable et seuil confirmé pendant le délai ?"}
    T -- Non --> W["Attente : aucune cible, aucun ordre"]
    T -- "Seuil d'ouverture dépassé" --> H
    T -- "Sous le seuil de fermeture" --> N
    C -- Nuit --> D{"Capteur de luminosité configuré ?"}
    D -- Non --> H{"Journée chaude prévue et sun.sun présent ?"}
    D -- Oui --> V{"Mesure lumineuse utilisable ?"}
    V -- Non --> N
    V -- Oui --> E{"Luminosité > seuil d'ouverture pendant le délai ?"}
    E -- Non --> N
    E -- Oui --> H
    C -- Jour --> F{"Luminosité < seuil de fermeture pendant le délai ?"}
    F -- Oui --> N
    F -- Non --> H
    H -- Non --> J["Jour : cible 100 %"]
    H -- Oui --> I{"Soleil sur la façade ?"}
    I -- Oui --> K["Chaleur : cible configurée"]
    I -- Non --> J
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
- Les prévisions sont relues au plus toutes les 30 minutes ; en cas d'échec, la dernière valeur du jour est conservée. La prévision de la veille n'est jamais réutilisée.
- Seule l'entrée de prévision datée d'aujourd'hui est utilisée. Si le fournisseur n'en propose pas, la règle chaleur ne s'applique pas et un avertissement est journalisé.
- Sans entité météo configurée, la règle chaleur est désactivée.

> **Mise à jour depuis une version utilisant un capteur de température :** le capteur de température extérieure n'est plus utilisé. Sélectionnez une entité **Prévisions météo** et vérifiez le **seuil de journée chaude**, qui porte désormais sur la température maximale prévue et non plus sur la température mesurée.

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

Le capteur expose les attributs suivants :

- `position_cible` : position demandée, de `0` à `100`, ou `null` en pause ou en attente au démarrage ;
- `raison` : explication lisible de la règle courante ;
- `fermeture_bloquee_par` : liste des capteurs d'ouverture actuellement ouverts, susceptibles de bloquer une fermeture ;
- `temperature_max_prevue` : température maximale prévue aujourd'hui, ou `null` sans entité météo ou sans prévision disponible ;
- `regle_depuis` : date et heure du dernier changement de règle ou de cible ;
- `details` : facteurs de la décision (`plage_horaire`, `jour`, `luminosite`, `confirmation`, `chaleur`, `prochains`), vide en pause ;
- `prochains_changements` : prochaine ouverture et prochaine fermeture prévues par la plage horaire, chacune avec son `type` (`ouverture` ou `fermeture`), son `heure`, sa `cible`, `soleil` (heure ajustée au lever ou au coucher) et `selon_luminosite` (heure indicative, la luminosité décide) ; vide en pause ;
- `volets` : pour chaque volet, sa position, la dernière cible mémorisée (`cible_memorisee`) et son `statut` (`a_la_cible`, `ordre_envoye`, `en_mouvement`, `deplace_manuellement`, `fermeture_bloquee`, `indisponible`, `sans_ordre`, `position_non_geree`, `non_verifiable`, `en_attente`).

Les attributs `regle_depuis`, `details`, `volets` et `prochains_changements` servent au diagnostic en direct et ne sont pas enregistrés dans l'historique.

## Dépannage

- Ouvrez la page **Gestion des volets** : les indicateurs et l'étiquette de chaque volet expliquent la dernière décision.
- Vérifiez que le capteur de luminosité utilise des états numériques et que l'entité météo fournit des prévisions quotidiennes (attribut `temperature_max_prevue` du capteur **Règle active**).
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

Cette intégration utilise uniquement les services et entités standards de Home Assistant. La règle chaleur nécessite l'entité `sun.sun` pour le calcul de l'exposition solaire et une entité `weather` fournissant des prévisions quotidiennes. Le suivi du lever et du coucher du soleil utilise la latitude et la longitude configurées dans Home Assistant.
