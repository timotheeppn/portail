#!/usr/bin/env python3
"""
=======================================================================
vitrine-perso.py — L'ONGLET PERSO DE LA DÉMO (vitrine, sans serveur)
-----------------------------------------------------------------------
Écrit hub/demo/perso.json et hub/demo/perso/<chemin>.html : des projets
FACTICES, rangés comme un vrai onglet Perso, et une fiche qui explique
comment les copies d'artefacts restent à jour.

  python3 scripts/vitrine-perso.py

Rien n'est lu dans data/ : l'onglet Perso réel ne part jamais dans la
vitrine. Les pages utilisent le même gabarit que les vraies copies
(scripts/ranger-artefact.py). Dans la démo, « Original ↗ » ouvre la
galerie d'artefacts de claude.ai, puisque ces projets n'existent pas.
=======================================================================
"""
import html
import importlib.util
import json
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent.parent
SORTIE = HUB_DIR / "hub" / "demo"
SOURCE = "https://claude.ai/artifacts"          # pas d'artefact réel derrière la démo

spec = importlib.util.spec_from_file_location("ranger", HUB_DIR / "scripts" / "ranger-artefact.py")
ranger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ranger)

# ---------------------------------------------------------------------
# Les documents factices : (chemin, titre, date, résumé, corps HTML)
# ---------------------------------------------------------------------
GUIDE = """
<h1>Comment l'onglet Perso reste à jour</h1>
<p><strong>Perso rassemble des documents écrits avec Claude</strong> (des artefacts) : plans de projets, notes sur ton
ordinateur, carnets. Le Portail en garde <strong>sa propre copie</strong>. Les artefacts ne sont pas le support : ils sont
la <strong>source vivante</strong> qui fait évoluer les éléments du Portail.</p>
<ul>
<li><strong>Tu ne dépends pas de claude.ai pour lire.</strong> Les copies sont sur ton serveur : elles s'ouvrent même si
claude.ai ne répond pas, et restent lisibles quoi qu'il arrive à l'original.</li>
<li><strong>Tes documents restent vivants.</strong> Quand un artefact évolue (tu le modifies, ou Claude le met à jour
pendant que tu travailles), la copie du Portail suit toute seule.</li>
<li><strong>Le rangement est à toi.</strong> Groupes, titres, ordre : tout se règle avec le crayon du Portail, et une
copie renommée ou déplacée continue d'être mise à jour.</li>
</ul>

<h2>Le trajet d'une mise à jour</h2>
<ol>
<li><strong>Ajouter</strong> : le crayon, puis « + Ajouter ». Tu colles le lien de l'artefact et choisis « Copie ». Sa
tuile affiche « Copie à venir » et ouvre l'original en attendant.</li>
<li><strong>Comparer</strong> : une tâche planifiée de Claude (toutes les 3 heures en journée, sur ton ordinateur)
compare la date de chaque artefact avec celle de sa copie.</li>
<li><strong>Copier</strong> : seul ce qui a changé est recopié. Une page HTML est reprise telle quelle ; un document
Docs est exporté en Word puis converti en page (titres, listes, tableaux, code, images).</li>
<li><strong>Ranger</strong> : la copie est envoyée au serveur du Portail, qui la met à sa place.</li>
<li><strong>Lire</strong> : la tuile affiche la date de la copie, et « Original ↗ » ouvre l'artefact sur claude.ai.</li>
</ol>

<h2>Qui fait quoi</h2>
<div class="tableau"><table>
<tr><th>Élément</th><th>Où il vit</th><th>Qui le change</th></tr>
<tr><td>Le document original</td><td>claude.ai (l'artefact)</td><td>Toi, ou Claude pendant une conversation</td></tr>
<tr><td>La copie affichée</td><td>Ton serveur du Portail</td><td>La tâche de mise à jour, toute seule</td></tr>
<tr><td>Le rangement (groupes, titres)</td><td>Ton serveur du Portail</td><td>Toi, avec le crayon</td></tr>
<tr><td>Ta progression (cases, quiz)</td><td>Ton serveur du Portail</td><td>Toi, en lisant, sur n'importe quel appareil</td></tr>
</table></div>
<p>Si claude.ai ou ton ordinateur est indisponible, <strong>rien ne disparaît</strong> : seule la mise à jour attend le
prochain passage.</p>

<h2>Dans cette démo</h2>
<p>Les projets sont <strong>factices</strong>. « Original ↗ » ouvre la galerie d'artefacts de claude.ai, et le crayon est
désactivé (pas de serveur). Chez toi, le dépôt fournit les scripts : <code>scripts/maj-perso.py</code> (la mise à jour),
<code>scripts/ranger-artefact.py</code> (la conversion) et <code>scripts/exports-docs.py</code> (les exports Word).</p>
"""

def page_carte(titre, sous_titre, branches):
    """Une « page » d'artefact (HTML libre), comme une carte de projet."""
    cartes = "".join(
        f'<section><h2>{html.escape(t)}</h2><ul>{"".join(f"<li>{x}</li>" for x in items)}</ul></section>'
        for t, items in branches)
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(titre)}</title>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#eef6f1,#0f1d17);--ink:light-dark(#10231a,#e3f3ea);--card:light-dark(#fff,#16291f);
--line:light-dark(#b9d8c6,#2c4d3c);--soft:light-dark(#40604f,#a6c7b5);--accent:#e0662d}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 system-ui,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:32px 16px 56px}}h1{{font-size:clamp(28px,4vw,42px);margin:0;letter-spacing:-.02em}}
.lead{{color:var(--soft);max-width:65ch}}.grille{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin-top:24px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;border-top:4px solid var(--accent)}}
h2{{font-size:19px;margin:0 0 10px}}ul{{margin:0;padding-left:18px}}li{{margin:4px 0}}
</style></head><body><main><h1>{html.escape(titre)}</h1><p class="lead">{sous_titre}</p>
<div class="grille">{cartes}</div></main></body></html>"""


DOCS = [
    ("0-GUIDE/PERSO/comment-ca-marche", "Comment l'onglet Perso reste à jour", "2026-12-23",
     "Pourquoi le Portail garde ses propres copies d'artefacts Claude, et comment une tâche planifiée les tient à jour.",
     GUIDE, "docs"),
    ("1-PROJETS/RECETTES/carte", "Appli de recettes : carte du projet", "2026-12-21",
     "Carte d'une petite appli web de recettes : écrans, données, idées et prochaines étapes.",
     page_carte("Appli de recettes", "Une appli pour ranger ses recettes, prévoir les repas de la semaine et sortir la liste de courses.",
                [("Écrans", ["Recettes, avec photo et temps de préparation", "Semaine : un repas par case",
                             "Liste de courses générée, cochable au magasin"]),
                 ("Données", ["Recettes et ingrédients en SQLite", "Portions recalculées toutes seules",
                              "Export et import en JSON"]),
                 ("Prochaines étapes", ["Mode hors ligne sur téléphone", "Partage d'une liste avec la coloc",
                                        "Suggestions selon ce qui reste au frigo"])]), "page"),
    ("1-PROJETS/RECETTES/plan-mobile", "Appli de recettes : plan de la version mobile", "2026-12-18",
     "Plan en quatre étapes pour adapter l'appli au téléphone : barre d'onglets, mode hors ligne, tests.",
     """<h1>Appli de recettes : plan de la version mobile</h1>
<p>Objectif : une appli agréable au pouce, qui marche aussi au magasin sans réseau.</p>
<h2>Étapes</h2><ol><li>Barre d'onglets en bas (Recettes, Semaine, Courses).</li>
<li>Cibles de 44 px et textes de 16 px minimum.</li><li>Liste de courses gardée hors ligne.</li>
<li>Tests sur un écran de téléphone à chaque changement.</li></ol>
<h2>À décider</h2><div class="tableau"><table><tr><th>Question</th><th>Piste</th></tr>
<tr><td>Photos des recettes</td><td>Compressées à l'envoi</td></tr>
<tr><td>Partage de la liste</td><td>Un lien, sans compte</td></tr></table></div>""", "docs"),
    ("1-PROJETS/CLUB/plan-site", "Site du club de course : plan", "2026-12-15",
     "Plan du site d'un club de course à pied : pages, calendrier des sorties, inscriptions.",
     """<h1>Site du club de course : plan</h1>
<p>Un site simple pour présenter le club, annoncer les sorties et recueillir les inscriptions aux courses.</p>
<h2>Pages</h2><ul><li><strong>Accueil</strong> : la prochaine sortie, en grand.</li>
<li><strong>Calendrier</strong> : sorties du mardi et du dimanche, courses de la saison.</li>
<li><strong>Rejoindre le club</strong> : horaires, niveau, contact.</li></ul>
<h2>Technique</h2><p>Site statique, mis à jour en modifiant un fichier <code>sorties.json</code>.</p>""", "docs"),
    ("2-PC/UBUNTU/ma-config", "Mon Ubuntu : thème, dock et commandes", "2026-12-12",
     "Ce qui a été changé sur l'ordinateur : thème, dock, logiciels installés, et les commandes pour revenir en arrière.",
     """<h1>Mon Ubuntu : thème, dock et commandes</h1>
<p>Ce qui a été modifié, et comment l'annuler si besoin.</p>
<h2>Apparence</h2><div class="tableau"><table><tr><th>Réglage</th><th>Commande</th><th>Pour annuler</th></tr>
<tr><td>Thème sombre</td><td><code>gsettings set org.gnome.desktop.interface color-scheme prefer-dark</code></td>
<td><code>gsettings reset org.gnome.desktop.interface color-scheme</code></td></tr>
<tr><td>Dock en bas</td><td><code>gsettings set org.gnome.shell.extensions.dash-to-dock dock-position BOTTOM</code></td>
<td><code>gsettings reset org.gnome.shell.extensions.dash-to-dock dock-position</code></td></tr>
</table></div>
<h2>Logiciels ajoutés</h2><ul><li><code>sudo apt install git curl htop</code></li>
<li>Pour retirer : <code>sudo apt remove htop</code></li></ul>""", "docs"),
    ("2-PC/OUTILS/raccourcis-git", "Mes raccourcis Git", "2026-12-08",
     "Les commandes Git utilisées au quotidien, avec un exemple pour chacune.",
     """<h1>Mes raccourcis Git</h1>
<div class="tableau"><table><tr><th>Je veux…</th><th>Commande</th></tr>
<tr><td>Voir ce qui a changé</td><td><code>git status</code> puis <code>git diff</code></td></tr>
<tr><td>Enregistrer une étape</td><td><code>git add -A &amp;&amp; git commit -m "Ce qui change"</code></td></tr>
<tr><td>Partir d'une branche neuve</td><td><code>git switch -c ma-branche</code></td></tr>
<tr><td>Annuler un fichier modifié</td><td><code>git restore fichier.txt</code></td></tr>
</table></div>""", "docs"),
]

GROUPES = {
    "0-GUIDE": ("Mode d'emploi", {"PERSO": "Comment ça marche"}),
    "1-PROJETS": ("Projets", {"RECETTES": "Appli de recettes", "CLUB": "Site du club de course"}),
    "2-PC": ("Mon PC", {"UBUNTU": "Ubuntu", "OUTILS": "Outils de dev"}),
}
LIENS = {"1-PROJETS/RECETTES": [{"titre": "Maquette des écrans (Design)", "url": SOURCE}]}
ATTENTE = {"1-PROJETS/CLUB": [{"titre": "Calendrier des courses 2027", "url": SOURCE}]}


def main():
    dossier = SORTIE / "perso"
    if dossier.exists():
        for f in sorted(dossier.rglob("*"), reverse=True):
            f.unlink() if f.is_file() else f.rmdir()
    arbre = []
    for cat, (nom_cat, groupes) in GROUPES.items():
        ues = []
        for gid, nom in groupes.items():
            fiches = []
            for chemin, titre, maj, resume, corps, genre in DOCS:
                if chemin.rsplit("/", 1)[0] != f"{cat}/{gid}":
                    continue
                if genre == "page":
                    page = corps
                else:
                    page = ranger.PAGE.format(titre=html.escape(titre), source=SOURCE, maj=maj, corps=corps)
                page = ranger.ajoute_en_tete(page, ranger.balises(SOURCE, maj, resume))
                f = dossier / f"{chemin}.html"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(page, encoding="utf-8")
                fiches.append({"chemin": chemin, "titre": titre, "resume": resume, "source": SOURCE, "maj": maj})
            ues.append({"id": gid, "nom": nom, "fiches": fiches, "liens": LIENS.get(f"{cat}/{gid}", []),
                        "attente": ATTENTE.get(f"{cat}/{gid}", [])})
        arbre.append({"id": cat, "nom": nom_cat, "fiches": [], "ues": ues})
    (SORTIE / "perso.json").write_text(json.dumps({"semestres": arbre}, ensure_ascii=False, indent=1))
    print(f"Démo Perso : {len(DOCS)} documents factices dans {dossier.relative_to(HUB_DIR)}")


if __name__ == "__main__":
    main()
