#!/usr/bin/env python3
"""
=======================================================================
maj-perso.py — REMET À JOUR LES COPIES D'ARTEFACTS (onglets Perso et Révision)
-----------------------------------------------------------------------
Le catalogue (data/catalogue.json) est tenu par le SERVEUR du Portail :
le crayon des onglets y ajoute, déplace ou retire des artefacts depuis
n'importe quel appareil. La tâche planifiée du PC (qui, elle, peut lire
claude.ai) le lit, télécharge ce qui a changé, et renvoie chaque copie
au serveur, qui la range à l'endroit voulu.

  python3 scripts/maj-perso.py liste
        une ligne par artefact : id, genre (page, docs, ? = pas encore
        copié), date de la dernière copie (- = jamais), destination
  python3 scripts/maj-perso.py ranger <id ou adresse> <fichier> --maj AAAA-MM-JJ
        convertit le fichier téléchargé (page HTML ou export Word d'un
        Docs) et l'envoie au serveur (PUT /api/copie)
  python3 scripts/maj-perso.py tirer
        recopie sur ce PC les onglets et le catalogue du serveur (secours
        local à jour) ; adresse ssh dans ~/.config/hub/serveur-ssh

Adresse du Portail : ~/.config/hub/adresse (écrite par scripts/installer.sh),
ou la variable HUB_ADRESSE pour un essai.
=======================================================================
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

HUB_DIR = Path(__file__).resolve().parent.parent
CONF = Path.home() / ".config" / "hub"


def portail():
    if os.environ.get("HUB_ADRESSE"):                  # essais : un autre Portail
        return os.environ["HUB_ADRESSE"].rstrip("/")
    f = CONF / "adresse"
    if not f.is_file() or not f.read_text().strip():
        sys.exit(f"Adresse du Portail absente : {f}")
    return f.read_text().strip().rstrip("/")


def api(chemin, corps=None):
    req = urllib.request.Request(portail() + chemin, method="PUT" if corps else "GET",
                                 data=json.dumps(corps).encode() if corps else None,
                                 headers={"X-Hub": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Refusé par le serveur ({e.code}) : {e.read().decode(errors='replace')[:200]}")
    except OSError as e:
        sys.exit(f"Serveur injoignable ({e}). Tailscale est-il allumé ?")


def ident(url):
    return url.rstrip("/").rsplit("/", 1)[-1]


def liste():
    for e in api("/api/catalogue")["artefacts"]:
        print(f'{ident(e["url"])}  {e.get("genre") or "?":5}  {e.get("maj") or "-":10}  {e["dest"]}'
              + (f'  ({e["titre"]})' if not e.get("maj") and e.get("titre") else ""))


def ranger(cle, fichier, maj):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", maj):
        sys.exit("Date invalide (AAAA-MM-JJ)")
    e = next((x for x in api("/api/catalogue")["artefacts"] if ident(x["url"]) == ident(cle)), None)
    if not e:
        sys.exit(f"{cle} n'est pas dans le catalogue")
    with tempfile.TemporaryDirectory() as t:
        sortie = Path(t) / "page.html"
        r = subprocess.run([sys.executable, str(HUB_DIR / "scripts" / "ranger-artefact.py"), fichier, e["dest"],
                            "--source", e["url"], "--maj", maj, "--titre", e.get("titre", ""), "--vers", str(sortie)],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stderr.strip() or r.stdout.strip())
        genre = r.stdout.strip().splitlines()[-1]
        res = api("/api/copie", {"url": e["url"], "maj": maj, "genre": genre, "html": sortie.read_text()})
    print(f"Envoyé ({genre}) : {res['dest']}")


def tirer():
    f = CONF / "serveur-ssh"
    if not f.is_file():
        sys.exit(f"Adresse ssh absente : {f}")
    cible = f.read_text().strip().rstrip("/")
    for d in ("perso", "revision"):
        subprocess.run(["rsync", "-a", "--delete", f"{cible}/data/{d}/", f"{HUB_DIR}/data/{d}/"], check=True)
    subprocess.run(["rsync", "-a", f"{cible}/data/catalogue.json", f"{HUB_DIR}/data/catalogue.json"], check=True)
    print("Secours local à jour")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["liste"]:
        liste()
    elif a[:1] == ["ranger"] and len(a) == 5 and a[3] == "--maj":
        ranger(a[1], a[2], a[4])
    elif a[:1] == ["tirer"]:
        tirer()
    else:
        sys.exit(__doc__)
