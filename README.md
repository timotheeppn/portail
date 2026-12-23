<p align="center"><img src="hub/icon.svg" alt="" width="88"></p>

<h1 align="center">Portail</h1>

<p align="center">
  Une page d'accueil personnelle : tes sites rangés en cartes, et tes fiches de révision au même endroit.<br>
  HTML, CSS et JavaScript sans framework ni build. Un petit serveur Python (bibliothèque standard) pour partager tes réglages entre tes appareils.
</p>

<p align="center"><b><a href="https://portail-tmt.vercel.app">Essayer la démo</a></b> · <a href="#linstaller-chez-soi">L'installer chez soi</a> · licence MIT</p>

![Le Portail en thème Rose : sites rangés en cartes, logos en grand](docs/img/vitrine-rose.png)

<table>
  <tr>
    <td width="68%"><img src="docs/img/vitrine-revision.png" alt="L'onglet Révision en thème Lavande"></td>
    <td width="32%"><img src="docs/img/vitrine-iphone.png" alt="Le Portail sur iPhone"></td>
  </tr>
  <tr>
    <td align="center">L'onglet Révision (thème Lavande)</td>
    <td align="center">Sur iPhone</td>
  </tr>
</table>

## Ce qu'il fait

- **Tes sites en grille d'icônes**, comme un écran d'accueil : le logo en grand, le nom dessous, rangés en cartes par section. Recherche instantanée : Entrée ouvre le premier résultat, Échap efface.
- **Un mode édition** (le crayon) pour ajouter, modifier, déplacer ou supprimer sites et sections. Tu peux aussi glisser un lien depuis la barre d'adresse sur une section.
- **Un onglet Révision** : tes fiches de révision (des pages HTML, par exemple des artefacts Claude) rangées par semestre et par matière, ouvertes en plein écran. Chaque fiche tourne dans un cadre isolé, et sa progression est gardée sur ton serveur : tu la retrouves sur ton PC, ta tablette et ton téléphone.
- **Un onglet Perso** : tes autres documents écrits avec Claude (plans de projets, notes sur ton ordinateur…), gardés en copie sur ton serveur et **tenus à jour par leurs artefacts** (voir plus bas).
- **Un crayon dans Révision et Perso** : ajouter un artefact ou un lien, créer des groupes, renommer, déplacer d'un groupe à l'autre, supprimer (vers une corbeille, rien n'est effacé pour de bon).
- **Quatre thèmes** : Rose (dégradé façon fond d'écran, le thème de base), Lavande (clair), Ambre (sombre) et Automatique (Lavande le jour, Ambre la nuit).
- **Des gestes pour changer d'onglet** : glisser au doigt sur téléphone et tablette, ou glisser à deux doigts sur le pavé tactile. Le geste « retour » du navigateur, lancé depuis le bord de l'écran, est laissé tranquille.
- **Installable** comme une app sur iPhone et iPad (« Sur l'écran d'accueil »), et comme une icône dans le dock d'Ubuntu.
- **Rien à télécharger** : aucune dépendance, et les polices (Geist) sont fournies.

## Essayer

La démo est en ligne : **[portail-tmt.vercel.app](https://portail-tmt.vercel.app)**. C'est la version « sans serveur » :

- tes modifications restent dans ton navigateur ;
- l'onglet Révision montre quelques fiches d'exemple, et leur progression n'est gardée que le temps de la visite ;
- l'onglet Perso montre des **projets factices** et une fiche « Comment ça marche » ;
- le crayon marche aussi dans Révision et Perso : essaie de créer un groupe ou de déplacer une fiche (tout revient au rechargement).

## L'installer chez soi

Il faut Python 3 (déjà présent sur Ubuntu et macOS) et Git.

```bash
git clone https://github.com/timotheeppn/portail.git ~/Portail
```

### Sur ton PC seulement

```bash
python3 ~/Portail/server/hub_server.py
```

Ouvre ensuite <http://127.0.0.1:47321/>. Tes sites sont enregistrés dans `~/Portail/data/` (jamais envoyé sur Git).

**Sous Ubuntu**, pour avoir une icône « Portail » dans le dock et le serveur démarré à l'ouverture de session :

```bash
~/Portail/scripts/installer.sh
```

Clic droit sur l'icône du dock pour choisir Brave (fenêtre sans barre d'adresse) ou Firefox.

### Sur un petit serveur, pour tous tes appareils

Un vieux PC ou un Raspberry Pi fait l'affaire : le serveur consomme environ 15 Mo de RAM. Avec [Tailscale](https://tailscale.com), le Portail n'est joignable que par tes appareils, jamais depuis Internet.

Le serveur écoute sur deux ports :

- le Portail, sur `HUB_PORT` ;
- les fiches de révision, sur `HUB_FICHES_PORT`.

Les fiches sont sur une adresse à part pour que leur code ne puisse pas toucher au Portail. Exemple de service utilisateur `systemd` (`~/.config/systemd/user/portail.service`), où `mon-pc.mon-reseau.ts.net` est le nom Tailscale du serveur :

```ini
[Unit]
Description=Portail

[Service]
ExecStart=/usr/bin/python3 %h/Portail/server/hub_server.py
Environment=HUB_PORT=8570 HUB_FICHES_PORT=8571
Environment=HUB_ALLOWED_HOSTS=mon-pc.mon-reseau.ts.net:8446
Environment=HUB_FICHES_ALLOWED_HOSTS=mon-pc.mon-reseau.ts.net:8447
Environment=HUB_FICHES_URL=https://mon-pc.mon-reseau.ts.net:8447
Restart=always
MemoryMax=128M

[Install]
WantedBy=default.target
```

```bash
systemctl --user enable --now portail
```

```bash
tailscale serve --bg --https=8446 http://127.0.0.1:8570
```

```bash
tailscale serve --bg --https=8447 http://127.0.0.1:8571
```

Le Portail est alors sur `https://mon-pc.mon-reseau.ts.net:8446/` pour tous tes appareils du réseau Tailscale. Sur ton PC Ubuntu, pour que l'icône du dock ouvre ce serveur (avec le serveur local en secours s'il ne répond pas) :

```bash
~/Portail/scripts/installer.sh https://mon-pc.mon-reseau.ts.net:8446/
```

Sur iPhone et iPad : ouvre l'adresse dans Safari, puis **Partager** → **Sur l'écran d'accueil**.

## Ajouter tes fiches de révision

Une fiche est une page HTML d'un seul fichier, par exemple un artefact Claude téléchargé. Range-la par semestre et par matière :

```text
data/revision/
└── S1/                     ← un semestre (semestre.json facultatif : { "nom": "Semestre 1" })
    ├── planning.html       ← une fiche de tout le semestre
    └── MATH/               ← une matière (ue.json facultatif : { "nom": "Mathématiques" })
        └── algebre.html
```

```bash
~/Portail/scripts/revision-import.sh ~/Téléchargements/algebre.html MATH algebre S1
```

Le titre et le résumé de la fiche sont lus dans la page elle-même (`<title>` et `<meta name="claude:search">`). Une page qui ne peut pas être copiée (un document partagé, par exemple) s'ajoute comme lien dans `ue.json` :

```json
{ "nom": "Anglais", "liens": [{ "titre": "Mon oral", "url": "https://…" }] }
```

Sur un site sans serveur (comme la démo), `scripts/vitrine-demo.py` copie les fiches de ton choix dans `hub/demo/`.

## L'onglet Perso : des copies tenues à jour par tes artefacts

Le Portail **ne dépend pas de claude.ai** pour afficher tes documents : il en garde sa propre copie, sur ton serveur. Les artefacts Claude ne sont pas le support, ils sont la **source vivante** : quand un artefact évolue (tu le modifies, ou Claude le met à jour pendant une conversation), la copie du Portail suit.

1. **Ajouter** : le crayon de l'onglet, « + Ajouter », le lien de l'artefact, « Copie ». La tuile affiche « Copie à venir » en attendant.
2. **Comparer et copier** : une tâche planifiée de Claude sur ton ordinateur (Claude Code ou l'app de bureau, qui ont accès à tes artefacts) lance `scripts/maj-perso.py liste`, compare les dates avec la liste de tes artefacts, et ne télécharge que ce qui a changé. Une page HTML est reprise telle quelle ; un document Docs est exporté en Word (`scripts/exports-docs.py`) puis converti en page (`scripts/ranger-artefact.py`).
3. **Ranger** : `scripts/maj-perso.py ranger <id> <fichier> --maj <date>` envoie la copie au serveur (`PUT /api/copie`), qui la range là où tu l'as mise. Renommée ou déplacée avec le crayon, elle continue d'être mise à jour.
4. **Lire** : chaque tuile affiche la date de sa copie, et le bouton « Original ↗ » du lecteur ouvre l'artefact.

La liste des artefacts suivis (`data/catalogue.json`) est tenue par le serveur. Si claude.ai ou ton ordinateur est indisponible, rien ne disparaît : seule la mise à jour attend.

## Personnaliser

- **La liste de départ** est dans `hub/sites.js`. Une fois que tu as modifié quelque chose avec le crayon, c'est ta version enregistrée qui s'affiche.
- **Les couleurs des thèmes** sont des variables en tête de `hub/style.css`. Les choix de design (et ceux refusés) sont notés dans [`docs/design.md`](docs/design.md).

## Sécurité, en bref

- Le serveur n'écoute que sur `127.0.0.1` par défaut, vérifie l'en-tête `Host` et exige un en-tête `X-Hub` pour écrire.
- Les fiches sont servies par une autre adresse et ouvertes dans un cadre `sandbox`. Sur un site sans serveur, ce cadre est encore plus strict : sans `allow-same-origin`.
- Aucune adresse dangereuse (`javascript:`…) n'est acceptée, et les textes ne sont jamais insérés avec `innerHTML`.
- Les logos des sites viennent du service d'icônes de Google, qui reçoit donc le nom de domaine de chaque site (rien d'autre).

## Tests

```bash
node --test
```

```bash
python3 -m unittest discover tests
```

Aucun paquet à installer : les tests utilisent le testeur intégré de Node et `unittest` de Python.

## Fichiers

```text
hub/        le site (c'est ce dossier qui est publié sur Vercel)
server/     hub_server.py (serveur) et hub-store.js (progression des fiches)
scripts/    lanceur, installeur Ubuntu, import de fiches, copies d'artefacts (maj-perso.py), démo
tests/      tests automatiques
docs/       captures et notes de design
data/       tes données : jamais dans Git
```

## Licence

[MIT](LICENSE) © 2026 timotheeppn. Les polices Geist sont sous licence SIL Open Font License (`hub/fonts/LICENSE-Geist.txt`).
