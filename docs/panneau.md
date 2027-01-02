# Panneau de gestion

Simple Cover Manager ajoute une page **Gestion des volets** (`/cover-manager`), réservée aux administrateurs. On y suit l'état de chaque groupe et on y modifie tous les réglages, sans passer par le formulaire natif de Home Assistant.

![Panneau de gestion](screenshots/panneau-chaleur.png)

L'en-tête résume le nombre de groupes et de volets, et indique si tous les automatismes sont actifs. Les onglets donnent accès à la **Configuration commune**, à chaque groupe et à la création d'un **Nouveau groupe**. Le panneau s'ouvre sur la **Configuration commune**.

### Badges de l'en-tête

À droite de l'en-tête, des badges donnent la situation en un coup d'œil. Survolez-les pour le détail ; un clic sur un badge de la première ligne ouvre la fiche de l'entité.

| Badge | Ce qu'il indique |
| --- | --- |
| **Azimut** | Direction du soleil ; orange si au moins une façade est dans l'axe du soleil, celui-ci étant assez haut. |
| **Élévation** | Hauteur du soleil, et s'il monte ou descend. |
| **Lever du soleil** | La nuit, heure du prochain lever, à la place de l'azimut et de l'élévation. |
| **Température** | Température extérieure (sonde, sinon météo) et état du ciel ; bleu en journée froide. |
| **Maximum prévu** | Maximum du jour ; rouge en journée chaude. |
| **Luminosité** | Mesure du capteur, s'il y en a un. |
| **Volets à surveiller** | Nombre de volets à la fermeture bloquée, indisponibles ou déplacés à la main, seulement s'il y en a. |

Un badge rouge affichant « — » signale une mesure indisponible. Si les groupes utilisent des entités différentes, l'en-tête montre celle du premier groupe qui en a une.

## État d'un groupe

L'onglet d'un groupe commence par son état en direct :

- la **règle active** et la **position cible**, avec la raison de la décision et depuis quand elle s'applique ;
- la **prochaine ouverture ou fermeture**, [estimée](horaires-jour-nuit.md#heures-estimées) d'après les jours précédents avec un capteur de luminosité ;
- l'interrupteur **Automatisme**, pour mettre le groupe en pause ou le réactiver ;
- le bouton **Réappliquer**, qui oublie les cibles mémorisées et renvoie la cible courante à tous les volets, y compris ceux déplacés à la main ;
- un bandeau rouge si une porte ou une fenêtre ouverte [bloque une fermeture](ouvertures.md).

### La frise de la journée

![Frise de la journée](screenshots/statut-froid-soleil.png)

De 0 h à 24 h, avec un trait à l'heure actuelle :

| Ligne | Ce qu'elle montre |
| --- | --- |
| **Plage horaire** | Heures effectives d'ouverture et de fermeture du jour. |
| **Soleil sur la façade** | Périodes où le soleil est dans l'axe de la façade et assez haut, d'après sa course et sans tenir compte des nuages. L'élévation minimale est celle des journées froides en mode froid, sinon celle des journées chaudes. |
| **Ouverture garantie** | Plage garantie du mode froid, seulement lorsqu'il est actif. |
| **Mouvements** | Pastille pleine : ordre envoyé aujourd'hui. Pastille en pointillés : mouvement prévu. Survolez-la pour l'heure et la raison. |

La frise n'est pas affichée en pause.

### Les trois tuiles de décision

| Tuile | Ce qu'elle indique |
| --- | --- |
| **Plage horaire aujourd'hui** | Heures effectives d'ouverture et de fermeture, et leur origine : heure configurée, lever ou coucher du soleil, fermeture avancée par le mode froid. |
| **Jour / nuit** | État retenu, luminosité mesurée comparée aux seuils, et changement en cours de confirmation avec son heure prévue. |
| **Chaleur / froid** | Journée chaude, froide ou normale, et pourquoi : maximum prévu et température actuelle comparés aux seuils, position du soleil par rapport à la façade, état du ciel, plage d'ouverture garantie, changement en attente. Elle signale aussi une entité météo manquante ou une prévision indisponible, avec sa cause. |

Une confirmation lumineuse en cours annonce le prochain passage jour / nuit :

![Passage au jour en cours de confirmation](screenshots/jour-nuit-confirmation.png)

En mode froid, la tuile détaille la température lue (et sa source : sonde ou météo), les seuils d'entrée et de sortie, et le changement en attente :

![Mode froid : fin annoncée](screenshots/statut-fin-froid.png)

### Situation de chaque volet

Chaque volet du groupe affiche sa position et sa situation par rapport à la cible. Survolez l'étiquette pour une explication.

| Étiquette | Signification |
| --- | --- |
| À la cible | Le volet est à la position demandée. |
| Ordre envoyé | La cible vient d'être envoyée ; le volet devrait se déplacer. |
| En mouvement | Le volet est en train de s'ouvrir ou de se fermer. |
| Déplacé à la main | La cible a été envoyée, puis le volet a été déplacé : la position manuelle est respectée jusqu'au prochain changement de règle. **Réappliquer** renvoie la cible. |
| Fermeture bloquée | Une porte ou une fenêtre configurée est ouverte. |
| Indisponible | Le volet est absent ou indisponible. |
| Aucun ordre | Automatisme en pause ou en attente. |
| Position non gérée | Le volet ne sait que s'ouvrir ou se fermer ; une position partielle ne peut pas lui être envoyée. |
| Non vérifiable | Le volet ne fournit pas sa position ; une position partielle ne peut pas être vérifiée. |
| En attente | La cible sera envoyée à la prochaine évaluation. |

Sous la liste, un sélecteur permet d'ajouter un volet au groupe ; la croix d'un volet le retire. Un volet déjà piloté par un autre groupe est signalé.

### Journal

Sous l'état du groupe, le journal répond à « pourquoi ce volet a-t-il bougé ? ».

![Journal du groupe](screenshots/journal.png)

| Événement | Quand il est inscrit |
| --- | --- |
| **Ouverture**, **Fermeture** | Un ordre est envoyé, avec la règle et sa raison. *Cible renvoyée* signale un ordre dû à un démarrage, un réglage modifié, une reprise ou **Réappliquer**. |
| **Déplacé à la main** | Un volet n'est plus à la position demandée. Un volet qui s'arrête à quelques pour cent de la cible, ou qui n'exécute pas l'ordre, est aussi signalé ainsi. |
| **Fermeture bloquée** | Une porte ou une fenêtre ouverte empêche la fermeture. |
| **Automatisme mis en pause**, **réactivé** | L'interrupteur du groupe a changé. |

Les 40 derniers événements de chaque groupe sont conservés, même après un redémarrage. En pause, les mouvements des volets ne sont pas suivis.

## Modifier un groupe

Sous l'état, le formulaire reprend toutes les options du groupe, par section : **Général** (nom), **Orientation de la façade**, **Horaires**, **Jour et nuit**, **Météo et soleil**, **Sécurité** et **Alertes du groupe**. La barre en bas de page enregistre ou annule les modifications.

Dans **Jour et nuit**, choisissez une méthode : seuls ses réglages sont affichés.

Dans **Météo et soleil**, les blocs **Journée chaude** et **Journée froide (bêta)** ont chacun un interrupteur dans leur en-tête. Leurs réglages sont présentés en étapes numérotées, chacune avec son explication : quand le mode s'active, quand le soleil compte, puis ce que font les volets. Un bloc désactivé se réduit à son en-tête ; ses réglages sont conservés et réapparaissent à la réactivation. Le **capteur de soleil** de la journée froide est facultatif : vide, le capteur de la méthode jour et nuit **Capteur de luminosité** sert. Sans l'un ni l'autre, le **seuil de soleil** est grisé : seul l'état du ciel de l'entité météo est alors utilisé.

### Sections repliables

Pour alléger la page, les sections **Orientation de la façade**, **Horaires**, **Jour et nuit**, **Météo et soleil**, **Sécurité** et **Alertes du groupe** se replient d'un clic sur leur titre. Repliée, une section affiche un résumé de ses réglages :

| Section | Résumé affiché |
| --- | --- |
| Orientation de la façade | Plage d'azimut éclairant la façade (« soleil entre 100° et 260° ») |
| Horaires | Heures d'ouverture et de fermeture, et celles du week-end si elles sont renseignées |
| Jour et nuit | Méthode choisie |
| Météo et soleil | Modes actifs et leurs seuils (« chaleur dès 28 °C · froid sous 6 °C »), ou l'absence d'entité météo |
| Sécurité | Nombre de capteurs d'ouverture |
| Alertes du groupe | Activées ou désactivées |

![Sections repliées](screenshots/sections-repliees.png)

Le sélecteur **Commune / Propre au groupe** reste accessible sur une section repliée ; le résumé montre alors les valeurs qui s'appliquent au groupe. Les sections sont dépliées par défaut ; leur état est mémorisé dans le navigateur, pour tous les groupes et la configuration commune. Si l'enregistrement échoue à cause d'un réglage d'une section repliée (capteur de luminosité manquant), la section se déplie.

Un rappel en bas du formulaire indique si les [réglages avancés](#réglages-avancés), communs à tous les groupes, s'écartent des valeurs par défaut, avec un lien vers la configuration commune.

Toutes les options sont décrites dans [Options](options.md).

## Créer et supprimer un groupe

- **Nouveau groupe** : nom, volets et options dans un seul formulaire, pré-rempli avec les valeurs par défaut. Un nouveau groupe hérite par défaut des trois sections de la configuration commune.
- **Supprimer le groupe**, en bas du formulaire, après confirmation. Son interrupteur et son capteur sont supprimés avec lui. Supprimer le dernier groupe retire aussi la page.
- Un groupe qui n'a pas pu se charger est signalé par une pastille rouge dans son onglet. Il peut être corrigé ou supprimé ; il est rechargé à l'enregistrement.

## Configuration commune

Lorsque plusieurs groupes partagent les mêmes réglages, l'onglet **Configuration commune** permet de les définir une seule fois. Il liste aussi les groupes qui héritent de chaque section.

![Configuration commune](screenshots/configuration-commune.png)

Trois sections peuvent être héritées :

| Section | Réglages hérités |
| --- | --- |
| Horaires | Heures d'ouverture et de fermeture, horaires du week-end |
| Jour et nuit | Méthode (horaires seuls, soleil ou capteur) et tous ses réglages |
| Météo et soleil | Entité météo, journée chaude (seuil, position, élévation minimale), journée froide (seuil, sonde extérieure, plage d'ouverture garantie) |

Dans chaque groupe, ces sections portent un sélecteur **Commune / Propre au groupe** :

![Section héritée de la configuration commune](screenshots/heritage-groupe.png)

- **Commune** : le groupe applique les valeurs communes, affichées en lecture seule. Modifier la configuration commune recharge automatiquement les groupes qui en héritent.
- **Propre au groupe** : le groupe garde ses propres valeurs. En passant de **Commune** à **Propre au groupe**, le formulaire est pré-rempli avec les valeurs communes.

L'héritage porte sur la section entière : une option facultative absente de la configuration commune (horaires du week-end, capteur de luminosité, entité météo, sonde extérieure) ne s'applique pas non plus au groupe qui en hérite. Les réglages propres au groupe sont conservés pendant l'héritage et réapparaissent si la section redevient personnalisée.

Le nom du groupe, ses volets, l'**orientation de la façade**, les **capteurs d'ouverture** et l'**activation des journées chaude et froide** ne sont jamais hérités. Dans une section **Météo et soleil** héritée, les interrupteurs **Journée chaude** et **Journée froide** restent donc modifiables ; la configuration commune ne les affiche pas.

![Section Météo et soleil héritée : activation propre au groupe](screenshots/heritage-meteo.png)

Les groupes créés avant la configuration commune gardent leurs propres réglages jusqu'à ce que vous choisissiez **Commune**. La configuration commune est conservée après un redémarrage ; tant qu'elle n'a pas été modifiée, elle contient les valeurs par défaut.

### Notifications

La section **Notifications** choisit les destinataires et les alertes, communs à tous les groupes. Voir [Notifications](notifications.md).

### Réglages avancés

En bas de la configuration commune, la section **Réglages avancés**, repliée par défaut, regroupe les hystérésis, délais de confirmation et autres réglages fins des journées chaudes et froides. Ces réglages sont **globaux** : ils s'appliquent à tous les groupes, qui ne peuvent pas les surcharger. Les enregistrer recharge tous les groupes.

![Réglages avancés repliés](screenshots/reglages-avances.png)

L'en-tête indique combien de valeurs s'écartent des valeurs par défaut. Une fois la section dépliée, chaque valeur modifiée rappelle sa valeur par défaut, et le bouton **Rétablir les valeurs par défaut** les remet toutes à zéro. Voir [Options](options.md#réglages-avancés).

![Réglages avancés dépliés](screenshots/reglages-avances-ouverts.png)

## Raccourci dans le menu

Le bouton rond en haut à droite de la page ajoute ou retire l'entrée **Volets** du menu latéral de Home Assistant. Ce réglage est commun à tous les groupes et conservé après un redémarrage ; le raccourci est affiché par défaut. Sans raccourci, la page reste accessible depuis la fiche de l'appareil (bouton **Visiter**) ou à l'adresse `/cover-manager`.

## Thème sombre

La page suit le thème de Home Assistant ; son illustration passe en mode nuit après le coucher du soleil.

![Thème sombre](screenshots/theme-sombre.png)

> Après une mise à jour de l'intégration, rechargez la page du navigateur si l'ancienne version du panneau reste affichée.
