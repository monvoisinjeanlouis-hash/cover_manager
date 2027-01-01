# Simple Cover Manager

Simple Cover Manager est une intégration personnalisée [Home Assistant](https://www.home-assistant.io/) qui pilote automatiquement vos volets roulants selon les horaires, la lumière, la météo et la course du soleil sur chaque façade.

![Panneau de gestion](docs/screenshots/panneau-chaleur.png)

## Ce qu'elle fait

- **Ouvre le jour, ferme la nuit**, dans une plage horaire (différente le week-end si besoin), selon les horaires seuls, le lever et le coucher du soleil, ou un capteur de luminosité avec délai de confirmation.
- **Protège de la chaleur** : un jour annoncé chaud, les volets se ferment partiellement dès que le soleil atteint la façade, avant que la pièce ne chauffe.
- **Garde la chaleur l'hiver** (bêta) : quand il fait froid dehors, les volets s'ouvrent en grand au soleil, restent fermés le reste du temps et se ferment dès le coucher du soleil (ou à la nuit tombée avec un capteur de luminosité). Une plage d'ouverture garantie évite de rester dans le noir.
- **Ne ferme jamais sur une porte ouverte** : une porte-fenêtre ouverte bloque toute fermeture.
- **Respecte vos gestes** : un volet déplacé à la main garde sa position jusqu'au prochain changement de règle.
- **Évite les allers-retours** : hystérésis et délais de confirmation sur la lumière, la température et l'ensoleillement.
- **Explique chaque décision** : un panneau de gestion dédié, une carte de tableau de bord et un capteur **Règle active** donnent la règle appliquée et sa raison.
- **Prévient quand il le faut** : fermeture bloquée, volet indisponible, début et fin des journées chaudes ou froides, sur Telegram ou un téléphone.
- **Se configure une fois pour toute la maison** : une configuration commune, héritée ou personnalisée section par section dans chaque groupe.

<p>
  <img src="docs/screenshots/carte.png" alt="Carte de tableau de bord en journée chaude" width="380">
  <img src="docs/screenshots/carte-froid.png" alt="Carte de tableau de bord en journée froide" width="380">
</p>

## Démarrage rapide

[![Ouvrir votre instance Home Assistant et afficher ce dépôt dans HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=monvoisinjeanlouis-hash&repository=cover_manager&category=integration)

1. Installez l'intégration avec HACS, puis redémarrez Home Assistant.
2. Ajoutez **Simple Cover Manager** et créez un groupe par façade.
3. Ouvrez la page **Volets** du menu latéral pour régler les horaires, la méthode jour / nuit et la météo.

Le guide complet, pas à pas et illustré : **[Bien démarrer](docs/getting-started.md)**.

## Documentation

| Page | Contenu |
| --- | --- |
| [Bien démarrer](docs/getting-started.md) | Installation et premier groupe, étape par étape. |
| [Panneau de gestion](docs/panneau.md) | Suivre l'état des groupes, modifier les réglages, configuration commune. |
| [Carte de tableau de bord](docs/carte.md) | Ajouter et configurer la carte. |
| [Horaires et jour / nuit](docs/horaires-jour-nuit.md) | Plage horaire, lever et coucher du soleil, capteur de luminosité. |
| [Journées chaudes](docs/chaleur.md) | Protection contre la chaleur d'après les prévisions. |
| [Journées froides (bêta)](docs/froid.md) | Apports solaires et isolation d'après la température actuelle. |
| [Capteurs d'ouverture](docs/ouvertures.md) | Blocage des fermetures, volets déplacés à la main. |
| [Notifications](docs/notifications.md) | Être prévenu sur Telegram ou un téléphone. |
| [Options](docs/options.md) | Toutes les options et leurs valeurs par défaut. |
| [Algorithme de décision](docs/algorithme.md) | Priorités, schémas de décision, mécanismes anti-rebond. |
| [Entités](docs/entites.md) | Interrupteurs, capteur **Règle active** et ses attributs. |
| [Dépannage](docs/depannage.md) | Problèmes fréquents, journaux, compatibilité. |

## Compatibilité

L'intégration n'utilise que des services et entités standards de Home Assistant : `cover`, `sun.sun`, `weather` (prévisions quotidiennes) et, au choix, des capteurs de luminosité, de température et d'ouverture.

Les captures d'écran de la documentation sont générées à partir du vrai panneau et de la vraie carte : voir [tools/screenshots](tools/screenshots/run.py).
