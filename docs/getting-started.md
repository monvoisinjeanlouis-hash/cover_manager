# Bien démarrer

Ce guide vous mène de l'installation à un premier groupe de volets piloté automatiquement, en une quinzaine de minutes.

**Avant de commencer**, il vous faut :

- Home Assistant avec des entités `cover` (vos volets) ;
- la position de votre domicile renseignée dans **Paramètres > Système > Général** (calcul du soleil) ;
- facultatif mais recommandé : une entité `weather` avec des prévisions quotidiennes (journées chaudes et froides), un capteur de luminosité extérieure, des capteurs d'ouverture sur les portes-fenêtres.

## 1. Installer l'intégration

### Via HACS (recommandé)

[![Ouvrir votre instance Home Assistant et afficher ce dépôt dans HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=monvoisinjeanlouis-hash&repository=cover_manager&category=integration)

1. Cliquez sur le bouton ci-dessus, ou ajoutez `https://github.com/monvoisinjeanlouis-hash/cover_manager` comme dépôt personnalisé dans HACS, catégorie **Intégration**.
2. Cliquez sur **Télécharger**, puis redémarrez Home Assistant.

### Installation manuelle

1. Téléchargez la dernière version depuis les [tags du dépôt](https://github.com/monvoisinjeanlouis-hash/cover_manager/tags).
2. Copiez `custom_components/cover_manager` dans le dossier `custom_components` de votre configuration Home Assistant.
3. Redémarrez Home Assistant.

> **Migration depuis l'ancien domaine `volets_manager` :** Home Assistant identifie une intégration par son domaine. Supprimez l'ancienne intégration dans **Paramètres > Appareils et services**, retirez le dossier `custom_components/volets_manager`, installez la nouvelle version, puis ajoutez **Simple Cover Manager**. Les options devront être configurées à nouveau.

## 2. Créer un premier groupe

Un **groupe** rassemble des volets qui se comportent de la même façon : en général, ceux d'une même façade.

[![Ouvrir votre instance Home Assistant et commencer la configuration de Simple Cover Manager.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cover_manager)

1. Cliquez sur le bouton ci-dessus, ou allez dans **Paramètres > Appareils et services > Ajouter une intégration** et cherchez **Simple Cover Manager**.
2. Donnez un nom au groupe, par exemple `Séjour (sud)`, et choisissez ses volets.

La page **Gestion des volets** apparaît alors dans le menu latéral (entrée **Volets**). Les groupes suivants se créent plus simplement depuis cette page, avec l'onglet **Nouveau groupe** :

![Création d'un groupe depuis le panneau](screenshots/nouveau-groupe.png)

> **Astuce :** un groupe par façade. Les volets d'une même façade reçoivent le soleil en même temps ; c'est ce qui permet aux règles chaleur et froid de bien fonctionner.

## 3. Régler les horaires et la méthode jour / nuit

Ouvrez l'onglet **Configuration commune** : ces réglages seront partagés par tous les groupes (voir [Configuration commune](panneau.md#configuration-commune)).

1. **Horaires** : la plage pendant laquelle les volets peuvent être ouverts, par exemple `07:30` – `21:30`. Hors de cette plage, ils sont toujours fermés.
2. **Jour et nuit** : choisissez **une** méthode.
   - **Horaires seuls** : ouverture et fermeture aux heures de la plage.
   - **Lever et coucher du soleil** : sans capteur ; ouverture au lever, fermeture au coucher, dans la plage horaire.
   - **Capteur de luminosité** : la plus précise ; un matin sombre retarde l'ouverture, un soir couvert avance la fermeture.

![Choix de la méthode jour / nuit](screenshots/section-jour-nuit.png)

Détails : [Horaires et jour / nuit](horaires-jour-nuit.md).

## 4. Activer la météo

Toujours dans la **Configuration commune**, section **Météo et soleil** :

1. Choisissez l'entité **Prévisions météo**. Elle est **obligatoire** pour les journées chaudes et froides.
2. **Journée chaude** (activée par défaut) : les volets se ferment partiellement quand le soleil tape sur la façade un jour où le maximum prévu atteint le seuil.
3. **Journée froide (bêta)** (désactivée par défaut) : par temps froid, les volets profitent du soleil et restent fermés le reste du temps. Une sonde de température extérieure est facultative.

![Section Météo et soleil](screenshots/section-meteo.png)

Détails : [Journées chaudes](chaleur.md) et [Journées froides](froid.md).

## 5. Indiquer l'orientation de chaque façade

Dans chaque groupe, section **Orientation de la façade**, indiquez la plage d'azimut du soleil pendant laquelle il éclaire la façade. Repères : `90°` est, `180°` sud, `270°` ouest.

![Orientation de la façade](screenshots/section-orientation.png)

| Façade | Plage conseillée |
| --- | --- |
| Est | `10` – `170°` |
| Sud | `100` – `260°` |
| Ouest | `190` – `350°` |
| Nord | `280` – `80°` |

## 6. Protéger les portes-fenêtres

Section **Sécurité** du groupe : ajoutez les capteurs d'ouverture des portes et fenêtres. Tant que l'un d'eux est ouvert, **aucune fermeture** n'est envoyée aux volets du groupe : vous ne resterez pas enfermé dehors.

![Capteurs d'ouverture](screenshots/section-securite.png)

Détails : [Capteurs d'ouverture](ouvertures.md).

## 7. Vérifier que tout fonctionne

Ouvrez l'onglet du groupe. L'en-tête indique la règle appliquée et sa raison, et trois tuiles expliquent la décision : plage horaire, jour / nuit, chaleur / froid. Chaque volet affiche sa situation par rapport à la cible.

![État d'un groupe](screenshots/statut-chaleur.png)

Si quelque chose ne se passe pas comme prévu, consultez [Dépannage](depannage.md).

## 8. Ajouter la carte au tableau de bord

En mode édition d'un tableau de bord, **Ajouter une carte**, cherchez **Simple Cover Manager**, ou en YAML :

```yaml
type: custom:cover-manager-card
```

<img src="screenshots/carte.png" alt="Carte de tableau de bord" width="420">

Détails : [Carte de tableau de bord](carte.md).

## Et ensuite ?

- Comprendre précisément les décisions : [Algorithme de décision](algorithme.md).
- Toutes les options et leurs valeurs par défaut : [Options](options.md).
- Utiliser le capteur **Règle active** dans vos automatisations : [Entités](entites.md).
