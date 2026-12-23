#!/usr/bin/env python3
"""
=======================================================================
maj-perso.py — REMET À JOUR LES COPIES D'ARTEFACTS (onglets Perso et Révision)
-----------------------------------------------------------------------
Le catalogue data/catalogue.json liste les artefacts claude.ai copiés dans
le Portail : adresse, destination, genre (page ou docs) et date de la
dernière copie. Claude (tâche planifiée) compare ces dates à celles de
claude.ai, télécharge ce qui a changé, puis appelle ce script :

  python3 scripts/maj-perso.py liste
        le catalogue, une ligne par artefact (id, genre, date, destination)
  python3 scripts/maj-perso.py ranger <id ou adresse> <fichier> --maj AAAA-MM-JJ
        range la copie (scripts/ranger-artefact.py) et note la nouvelle date
  python3 scripts/maj-perso.py envoyer
        copie data/perso/ et data/revision/ sur le serveur (rsync, sans rien
        effacer là-bas) ; adresse ssh dans ~/.config/hub/serveur-ssh,
        ex. moi@serveur:Hub
=======================================================================
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent.parent
CATALOGUE = HUB_DIR / "data" / "catalogue.json"
SERVEUR = Path.home() / ".config" / "hub" / "serveur-ssh"


def lire():
    return json.loads(CATALOGUE.read_text())


def ident(url):
    return url.rstrip("/").rsplit("/", 1)[-1]


def liste():
    for e in lire()["artefacts"]:
        print(f'{ident(e["url"])}  {e.get("genre", "?"):5}  {e["maj"]}  {e["dest"]}')


def ranger(cle, fichier, maj):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", maj):
        sys.exit("Date invalide (AAAA-MM-JJ)")
    cat = lire()
    e = next((x for x in cat["artefacts"] if ident(x["url"]) == ident(cle)), None)
    if not e:
        sys.exit(f"{cle} n'est pas dans le catalogue")
    subprocess.run([sys.executable, str(HUB_DIR / "scripts" / "ranger-artefact.py"), fichier, e["dest"],
                    "--source", e["url"], "--maj", maj], check=True)
    e["maj"] = maj
    tmp = CATALOGUE.with_suffix(".tmp")
    tmp.write_text(json.dumps(cat, ensure_ascii=False, indent=1))
    tmp.replace(CATALOGUE)


def envoyer():
    if not SERVEUR.is_file():
        sys.exit(f"Adresse du serveur absente : {SERVEUR}")
    cible = SERVEUR.read_text().strip().rstrip("/")
    for d in ("perso", "revision"):
        subprocess.run(["rsync", "-a", f"{HUB_DIR}/data/{d}/", f"{cible}/data/{d}/"], check=True)
    print(f"Envoyé sur {cible}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["liste"]:
        liste()
    elif a[:1] == ["ranger"] and len(a) == 5 and a[3] == "--maj":
        ranger(a[1], a[2], a[4])
    elif a[:1] == ["envoyer"]:
        envoyer()
    else:
        sys.exit(__doc__)
