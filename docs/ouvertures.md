# Capteurs d'ouverture et volets déplacés à la main

## Ne jamais fermer sur une porte ouverte

Dans la section **Sécurité** de chaque groupe, ajoutez les capteurs d'ouverture (`binary_sensor`) des portes et fenêtres concernées.

![Capteurs d'ouverture](screenshots/section-securite.png)

Tant que l'un d'eux est ouvert (`on`), **aucune fermeture** n'est envoyée aux volets du groupe, quelle que soit la règle : nuit, chaleur ou froid. Les ouvertures, elles, restent autorisées.

![Fermeture bloquée par une porte-fenêtre ouverte](screenshots/fermeture-bloquee.png)

- Le blocage s'applique à **tous les volets du groupe**. Pour ne bloquer qu'un volet, placez-le dans un groupe à part.
- Une baisse partielle compte comme une fermeture : passer de `100 %` à `30 %` (chaleur) est aussi bloqué.
- La cible n'est pas mémorisée : dès que la porte se ferme, une nouvelle évaluation envoie l'ordre.
- Sans position connue, un volet `closed` est estimé à `0 %` et tout autre état à `100 %` pour savoir si l'ordre est une fermeture.
- Les capteurs d'ouverture sont propres à chaque groupe : ils ne sont jamais hérités de la configuration commune.

## Respect des déplacements manuels

Une cible n'est envoyée à un volet **que lorsqu'elle change**. Si vous ouvrez un volet à la main alors que la règle demande `0 %`, il reste ouvert jusqu'au prochain changement de règle ou de cible. L'étiquette **Déplacé à la main** le signale dans le panneau.

Pour renvoyer immédiatement la cible courante à tous les volets du groupe, y compris ceux déplacés à la main, utilisez le bouton **Réappliquer** du [panneau](panneau.md).

## Exemples

| Situation | Décision |
| --- | --- |
| Cible `0 %`, volet à `100 %`, porte-fenêtre ouverte | Fermeture **bloquée**. À la fermeture de la porte, l'ordre est envoyé. |
| Cible `100 %`, porte-fenêtre ouverte | Ouverture envoyée normalement. |
| Cible `100 %` déjà envoyée, puis volet fermé à la main | Aucun nouvel ordre tant que la cible reste `100 %`. |
| Cible `100 %` pas encore mémorisée, volet immobile déjà à `100 %` | Aucun ordre ; la cible est mémorisée. |
