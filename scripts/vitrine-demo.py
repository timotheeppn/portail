#!/usr/bin/env python3
"""
=======================================================================
vitrine-demo.py — PRÉPARE LES FICHES DE LA VITRINE (hub/demo/)
-----------------------------------------------------------------------
La vitrine (site sans serveur, ex. Vercel) montre l'onglet Révision avec
les fiches copiées ici. On choisit lesquelles : rien de personnel (pas de
planning, pas de lien vers des artefacts privés).

  python3 scripts/vitrine-demo.py GI03/AI03/test-logiciel GI03/AI09/ppc …

Pour chaque fiche de data/revision/<chemin>.html :
  - copie dans hub/demo/fiches/<chemin>.html ;
  - ajoute en tête un petit stockage EN MÉMOIRE : dans la vitrine, la
    fiche s'ouvre dans un cadre sans « allow-same-origin » (même adresse
    que le Portail), où localStorage est interdit. Sans ce remède, une
    fiche qui l'utilise planterait. La progression dure donc le temps de
    la visite.
Puis écrit hub/demo/revision.json (même format que /api/revision), avec
les noms des semestres et des UE (semestre.json, ue.json) mais SANS leurs
liens. Le dossier hub/demo/ est entièrement recréé à chaque fois.
=======================================================================
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import hub_server as hs  # noqa: E402  (scan_revision, fiche_path_ok)

HUB_DIR = Path(__file__).resolve().parent.parent
SOURCE = HUB_DIR / "data" / "revision"
DEMO = HUB_DIR / "hub" / "demo"

# Stockage en mémoire, seulement si localStorage est interdit.
MEMOIRE = (
    "<script>/* vitrine : stockage en mémoire (voir scripts/vitrine-demo.py) */"
    "try{localStorage.length}catch(e){const m=new Map();Object.defineProperty(window,'localStorage',"
    "{configurable:true,value:{getItem:k=>m.has(String(k))?m.get(String(k)):null,"
    "setItem:(k,v)=>{m.set(String(k),String(v))},removeItem:k=>{m.delete(String(k))},"
    "clear:()=>m.clear(),key:i=>[...m.keys()][i]??null,get length(){return m.size}}})}</script>"
)


def ajoute_memoire(page: str) -> str:
    i = page.lower().find("<head")
    if i < 0:
        return MEMOIRE + page
    j = page.index(">", i) + 1
    return page[:j] + MEMOIRE + page[j:]


def main(chemins):
    if not chemins:
        sys.exit(__doc__)
    for c in chemins:
        if not hs.fiche_path_ok(c) or not (SOURCE / f"{c}.html").is_file():
            sys.exit(f"Fiche introuvable ou nom refusé : {c}")
    shutil.rmtree(DEMO, ignore_errors=True)
    for c in chemins:
        src = SOURCE / f"{c}.html"
        dst = DEMO / "fiches" / f"{c}.html"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(ajoute_memoire(src.read_text(encoding="utf-8")), encoding="utf-8")
        # noms du semestre et de l'UE (sans les liens)
        for meta in ("semestre.json", "ue.json"):
            for parent in (src.parent, src.parent.parent):
                if (parent / meta).is_file() and parent != SOURCE:
                    m = json.loads((parent / meta).read_text())
                    out = DEMO / "fiches" / parent.relative_to(SOURCE) / meta
                    out.write_text(json.dumps({"nom": m.get("nom", parent.name)}, ensure_ascii=False))
    arbre = hs.scan_revision(DEMO / "fiches")
    (DEMO / "revision.json").write_text(
        json.dumps({"semestres": arbre}, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(s["fiches"]) + sum(len(u["fiches"]) for u in s["ues"]) for s in arbre)
    print(f"Vitrine : {n} fiche(s) dans hub/demo/")


if __name__ == "__main__":
    main(sys.argv[1:])
