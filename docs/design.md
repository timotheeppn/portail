# Design du Portail — mémoire

Refonte du 22 décembre 2026, faite avec le skill `site-agreable` et dans l'esprit de Jarvis : mat, éditorial, un seul accent, aucune lueur. Le but est d'ouvrir un site ou une fiche en un geste, sur le PC, l'iPad et l'iPhone.

## Thèmes (style.css §2, app.js §7)

Les quatre choix sont dans le menu du bouton rond, en haut à droite. Le choix est gardé dans le navigateur (`hub-theme`) et appliqué avant l'affichage par le petit script de `index.html`. Les anciennes valeurs `light` et `dark` deviennent `lavande` et `ambre`.

| Choix | Fond | Accent | Remarque |
|---|---|---|---|
| Automatique | comme l'appareil | — | Lavande le jour, Ambre la nuit |
| Lavande | `#F7F7F9`, cartes blanches | `#4F5BC4` | thème clair de Jarvis |
| Ambre | `#0E0E10`, cartes `#151518` | `#D4A373` | thème sombre de Jarvis ; pastille des logos `#ECECEF`, pour lire les logos sombres |
| Rose (**thème de base**) | dégradé rose, pêche et lilas, fixe | `#B8245F` (framboise) | comme les fonds d'écran d'origine d'Apple ; surfaces blanches à 62 %, flou léger de 14 px |

Contrastes mesurés (WCAG AA ≥ 4,5:1) :

| Thème | Texte doux sur la surface | Texte sur l'accent | Accent sur le fond |
|---|---|---|---|
| Lavande | 7,2:1 | 5,8:1 | 5,4:1 |
| Ambre | 5,4:1 | 8,1:1 | — |
| Rose | 7,4:1 (6,6:1 sur le fond le plus clair) | 6,1:1 | — |

## Règles

- **Polices** : Geist pour le texte, Geist Mono pour les codes d'UE. Elles sont auto-hébergées dans `hub/fonts/` (licence OFL), sans appel réseau.
- **Sites** : une grille d'icônes comme un écran d'accueil.
  - Le logo fait 56 px sur une pastille, le nom est dessous (2 lignes au plus).
  - La description n'est plus affichée. Elle reste lue par les lecteurs d'écran, trouvée par la recherche et visible au survol.
  - Un site sans adresse est estompé.
- **Fiches de révision** : des cartes en ligne, parce que les titres sont longs. Le code de l'UE est dans la pastille, le résumé dessous.
- **Rangement (cartes)** :
  - chaque section est une carte, avec son titre, un filet et ses icônes ;
  - les cartes s'alignent en rangées, et celles d'une même rangée ont la même hauteur (grille CSS, `minmax(380px, 1fr)`) ;
  - une section de plus de 8 sites (classe `large`) prend deux cartes de large dès 900 px ;
  - `grid-auto-flow: dense` bouche les trous avec les petites sections ;
  - dans Révision, l'ordre est gardé (pas de `dense`) : Reprendre, puis le semestre et ses UE. Les fiches sont en lignes dans la carte de leur UE.
- **Espace** :
  - la page prend toute la largeur, jusqu'à 1760 px ;
  - pas de date ni d'heure, pour garder l'espace aux sites ;
  - une seule ligne en haut : onglets, recherche, thème, crayon ;
  - sur téléphone, les cartes ont des marges plus serrées et les noms sont en 12 px, coupés aux syllabes (`hyphens: auto`).
- **Titres de section** : en gras, en casse normale, avec un filet dessous et un point de couleur. Les petits labels en MAJUSCULES ont été retirés.
- **Survol** : seulement à la souris (`hover: hover`). Plus de carte qui se soulève.
- **Mouvement** : seul le changement d'onglet est animé (0,22 s, le nouvel onglet arrive de son côté). Tout s'arrête avec « moins d'animations ».

## Changer d'onglet d'un geste (app.js §11)

Le doigt vers la gauche ouvre Révision (l'onglet de droite), le doigt vers la droite revient à Sites. C'est le sens des pages d'un iPhone. Pour ne pas se battre avec le navigateur :

- le geste est réservé au doigt : à la souris et au pavé tactile, le glissé horizontal sert déjà à « page précédente » ;
- il est ignoré s'il part à moins de 28 px d'un bord, pour laisser le geste « retour » de Safari et de l'iPad ;
- il faut au moins 70 px, 1,8 fois plus à l'horizontale qu'à la verticale, en moins de 0,7 s ;
- il ne joue ni dans une fiche ouverte, ni dans une fenêtre, ni dans le menu des thèmes, ni dans un champ ;
- `touch-action: pan-y pinch-zoom` : le navigateur garde le défilement vertical et le zoom ;
- `overscroll-behavior-x: none` empêche Chrome sur Android de lancer son propre retour arrière.

**Au pavé tactile du PC** (glissé à deux doigts), même sens : deux doigts vers la gauche ouvrent Révision, vers la droite reviennent à Sites. Le navigateur utilise ce geste pour « page précédente / suivante ». Sur le Hub, on le garde donc pour nous (`preventDefault` sur `wheel`, en `passive: false`) :

- seulement si le glissé est nettement horizontal (1,5 fois plus que vertical) : le défilement vertical reste normal ;
- il faut cumuler 120 px, puis une pause de 0,9 s absorbe l'élan du pavé tactile (comme dans Jarvis) : un geste fait une seule bascule ;
- rien dans une fiche ouverte ni une fenêtre, et Ctrl + molette (le zoom) est ignoré ;
- sans fiche de révision (pas d'onglet), le geste reste au navigateur.

## Refusé, et pourquoi

- **Des labels en MAJUSCULES au-dessus des sections** : ça fait « généré ».
- **Une animation d'apparition sur chaque carte** : du décor sans rapport avec un geste.
- **Un flou fort ou des lueurs** : le flou est réservé au thème Rose, et léger.
- **Une mosaïque en colonnes** (`columns`) : les sections se suivaient de haut en bas, ce qui faisait « fouillis ». Elle est remplacée par des cartes en rangées.
- **Une barre d'onglets en bas sur téléphone** : il n'y a que deux onglets, et ils sont déjà en haut avec le glisser au doigt.
