# Carte de tableau de bord

Simple Cover Manager fournit une carte pour vos tableaux de bord. Elle est chargée automatiquement : aucune ressource à déclarer.

Contrairement au [panneau de gestion](panneau.md), la carte est utilisable par **tous les utilisateurs** : elle ne lit que les capteurs **Règle active** et les interrupteurs **Automatisme actif**.

<p>
  <img src="screenshots/carte.png" alt="Carte en journée chaude, avec le détail des volets" width="380">
  <img src="screenshots/carte-froid.png" alt="Carte en journée froide" width="380">
</p>

## Ajouter la carte

En mode édition d'un tableau de bord, cliquez sur **Ajouter une carte** et cherchez **Simple Cover Manager**, ou ajoutez-la en YAML :

```yaml
type: custom:cover-manager-card
```

## Formats

L'option **Format** (`layout`) adapte la carte à la place disponible.

| Format | `layout` | Contenu |
| --- | --- | --- |
| **Complet** | `full` | Bandeau illustré, frise de la journée et détails de chaque groupe (par défaut). |
| **Compact** | `compact` | Une ligne par groupe : règle, ouverture moyenne réelle, prochain changement et bouton pause. |
| **Tuile** | `tile` | Un seul groupe, à la taille des tuiles de Home Assistant. |

**Compact**, et le même dans une colonne étroite :

<p>
  <img src="screenshots/carte-compacte.png" alt="Format compact" width="380">
  <img src="screenshots/carte-compacte-etroite.png" alt="Format compact dans une colonne étroite, avec une fermeture bloquée et un groupe en pause" width="240">
</p>

```yaml
type: custom:cover-manager-card
layout: compact
title: Volets
```

**Tuile** : ajoutez une carte par groupe. Sans `entities`, elle montre le premier groupe par ordre alphabétique.

<img src="screenshots/carte-tuile.png" alt="Trois tuiles : chaleur, fermeture bloquée et pause" width="400">

```yaml
type: custom:cover-manager-card
layout: tile
entities:
  - sensor.salon_regle_active
```

Dans ces deux formats, une fermeture bloquée par une porte ou une fenêtre ouverte est signalée en rouge.

## Ce qu'elle affiche en format complet

**Le bandeau** résume l'état des groupes (par exemple `3 groupes · 1 chaleur`) et le prochain changement, tous groupes confondus. Son illustration suit le soleil et le thème clair ou sombre ; le volet dessiné descend selon l'ouverture moyenne demandée.

**Pour chaque groupe :**

- la règle active et la position cible, avec la raison de la décision ;
- l'ouverture moyenne réelle des volets, avec un repère pour la cible lorsqu'elle diffère ;
- la frise du jour sur 24 heures : plage d'ouverture, heure actuelle, soleil sur la façade et plage d'ouverture garantie en mode froid ; un point plein marque un ordre envoyé, un point creux un mouvement prévu. Une icône signale une heure ajustée au lever ou au coucher du soleil ;
- le **prochain changement** possible depuis l'état actuel : la prochaine ouverture si les volets sont fermés pour la nuit, la prochaine fermeture sinon, aujourd'hui ou demain (horaires du week-end compris). Une nuit tombée en soirée annonce l'ouverture du lendemain. Avec un capteur de luminosité, l'heure est [estimée d'après les jours précédents](horaires-jour-nuit.md#heures-estimées) (*vers 17:20*) ; survolez-la pour la fourchette ;
- un passage jour / nuit en cours de confirmation, une journée chaude ou le mode froid (avec la température actuelle), et les ouvertures qui bloquent une fermeture ;
- un bouton pour mettre l'automatisme en pause ou le réactiver.

Cliquer sur un groupe ouvre le détail de son capteur **Règle active**.

<img src="screenshots/carte-sombre.png" alt="Carte la nuit, thème sombre" width="380">

## Options

| Option | Description | Par défaut |
| --- | --- | --- |
| `layout` | Format : `full`, `compact` ou `tile` | `full` |
| `title` | Titre du bandeau ; vide pour le masquer. En compact, aucun titre par défaut ; en tuile, remplace le nom du groupe | `Volets` |
| `entities` | Capteurs **Règle active** des groupes à afficher, dans cet ordre | tous les groupes, par ordre alphabétique |
| `illustration` | Bandeau illustré (format complet) | `true` |
| `show_timeline` | Frise de la journée (format complet) | `true` |
| `show_next` | Prochain changement | `true` |
| `show_covers` | Position et situation de chaque volet (format complet) | `false` |

Exemple : une carte pour le rez-de-chaussée, avec le détail des volets.

```yaml
type: custom:cover-manager-card
title: Rez-de-chaussée
entities:
  - sensor.salon_regle_active
  - sensor.cuisine_regle_active
show_covers: true
```
