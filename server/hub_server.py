#!/usr/bin/env python3
"""
=======================================================================
hub_server.py — PETIT SERVEUR DU HUB
-----------------------------------------------------------------------
Pourquoi un serveur ? Pour que tes sites et sections modifiés avec le
crayon soient enregistrés dans un fichier (data/hub-data.json) et donc
partagés entre tes navigateurs et tes appareils. Il sert aussi l'onglet
Révision : tes fiches (artefacts Claude) rangées dans data/revision/.

Il ne dépend que de Python et écoute sur DEUX adresses :
  - le Hub (HUB_PORT, 47321 par défaut) ;
  - les fiches (HUB_FICHES_PORT, 47322 par défaut). Elles contiennent du
    code écrit par Claude : sur une autre adresse, ce code ne peut ni lire
    ni modifier ta liste de sites (le navigateur sépare les deux).

Par défaut, il n'écoute QUE sur cet ordinateur (127.0.0.1).

Adresses du Hub :
  /                    -> le site (dossier hub/)
  /api/ping            -> "ok" (sert à savoir si le serveur tourne)
  /api/data      GET   -> sites et sections enregistrés
  /api/data      PUT   -> enregistre les sites et sections
  /api/revision  GET   -> l'arbre semestres → UE → fiches

Adresses des fiches :
  /<semestre>[/<UE>]/<fiche>.html       -> la fiche, avec hub-store.js
  /hub-store.js                         -> garde la progression sur le serveur
  /api/progression/<chemin>       PUT   -> enregistre la progression d'une fiche

Réglages (variables d'environnement, utiles sur le serveur) :
  HUB_HOST                 adresse d'écoute (127.0.0.1)
  HUB_PORT                 port du Hub (47321)
  HUB_FICHES_PORT          port des fiches (HUB_PORT + 1)
  HUB_ALLOWED_HOSTS        autres noms acceptés pour le Hub, séparés par des
                           virgules (ex. mon-pc.mon-reseau.ts.net:8446)
  HUB_FICHES_ALLOWED_HOSTS pareil pour les fiches
  HUB_FICHES_URL           adresse des fiches vue par le navigateur
                           (http://127.0.0.1:<HUB_FICHES_PORT> par défaut)

Lancer à la main :  python3 server/hub_server.py   (Ctrl+C pour arrêter)
=======================================================================
"""
import html
import json
import os
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def allowed_hosts(port, extra):
    """Noms acceptés dans l'en-tête Host : cet ordinateur + ceux de `extra`."""
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    return hosts | {h.strip() for h in extra.split(",") if h.strip()}


HOST = os.environ.get("HUB_HOST", "127.0.0.1")
PORT = int(os.environ.get("HUB_PORT", "47321"))
FICHES_PORT = int(os.environ.get("HUB_FICHES_PORT", str(PORT + 1)))
HUB_DIR = Path(__file__).resolve().parent.parent        # dossier Hub/
WEB_DIR = HUB_DIR / "hub"                                # le site
DATA_FILE = HUB_DIR / "data" / "hub-data.json"           # sites enregistrés (hors Git)
REVISION_DIR = HUB_DIR / "data" / "revision"             # fiches de révision (hors Git)
PERSO_DIR = HUB_DIR / "data" / "perso"                   # onglet Perso, même rangement (hors Git)
PROGRESSION_DIR = HUB_DIR / "data" / "progression"       # progression des fiches (hors Git)
STORE_JS = Path(__file__).resolve().parent / "hub-store.js"
MAX_BODY = 512 * 1024                                    # 512 Ko max par envoi
ALLOWED_HOSTS = allowed_hosts(PORT, os.environ.get("HUB_ALLOWED_HOSTS", ""))
FICHES_ALLOWED_HOSTS = allowed_hosts(FICHES_PORT, os.environ.get("HUB_FICHES_ALLOWED_HOSTS", ""))
FICHES_URL = os.environ.get("HUB_FICHES_URL", f"http://127.0.0.1:{FICHES_PORT}")

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")       # nom de dossier ou de fiche
PROG_LOCK = threading.Lock()


# ---------------------------------------------------------------------
# Données
# ---------------------------------------------------------------------
def check_data(payload: bytes):
    """Vérifie que les données envoyées sont une liste JSON raisonnable."""
    if len(payload) > MAX_BODY:
        raise ValueError("trop gros")
    data = json.loads(payload)
    if not isinstance(data, list):
        raise ValueError("doit être une liste")
    return data


def write_data(data, path=None):
    """Écrit le fichier de façon « atomique » (jamais à moitié écrit)."""
    path = path or DATA_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    # Un fichier temporaire par requête : deux enregistrements simultanés
    # ne doivent pas écrire dans le même.
    tmp = path.with_name(f"{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(tmp, path)


# ---------------------------------------------------------------------
# Révision : l'arbre des fiches
# ---------------------------------------------------------------------
def _read_json(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _meta(head, name):
    m = re.search(r'<meta\s+name="' + name + r'"\s+content="([^"]*)"', head, re.I)
    return html.unescape(m.group(1)) if m else ""


def _fiche_info(path, chemin):
    """Titre et résumé lus dans la fiche (<title> et <meta name="claude:search">).
    Une copie d'artefact (scripts/ranger-artefact.py) donne aussi son original
    (hub:source) et sa date de mise à jour (hub:maj)."""
    head = path.read_text(errors="replace")[:65536]
    t = re.search(r"<title>(.*?)</title>", head, re.S | re.I)
    info = {"chemin": chemin,
            "titre": html.unescape(t.group(1).strip()) if t else path.stem,
            "resume": _meta(head, "claude:search")}
    source, maj = _meta(head, "hub:source"), _meta(head, "hub:maj")
    if source.startswith("https://"):
        info["source"] = source
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", maj):
        info["maj"] = maj
    return info


def _fiches(folder, prefix):
    return [_fiche_info(f, f"{prefix}/{f.stem}") for f in sorted(folder.glob("*.html"))
            if NAME.match(f.stem)]


def _liens(meta):
    return [{"titre": str(l.get("titre", "")), "url": l["url"]}
            for l in meta.get("liens", []) if isinstance(l, dict)
            and isinstance(l.get("url"), str) and re.match(r"https?://", l["url"])]


def scan_revision(root=None):
    """Semestres → UE → fiches, lu dans les dossiers (rien à tenir à jour)."""
    root = root or REVISION_DIR
    if not root.is_dir():
        return []
    tree = []
    for sem in sorted(d for d in root.iterdir() if d.is_dir() and NAME.match(d.name)):
        ues = []
        for ue in sorted(d for d in sem.iterdir() if d.is_dir() and NAME.match(d.name)):
            meta = _read_json(ue / "ue.json")
            ues.append({"id": ue.name, "nom": str(meta.get("nom", ue.name)),
                        "fiches": _fiches(ue, f"{sem.name}/{ue.name}"), "liens": _liens(meta)})
        tree.append({"id": sem.name, "nom": str(_read_json(sem / "semestre.json").get("nom", sem.name)),
                     "fiches": _fiches(sem, sem.name), "ues": ues})
    return tree


def fiche_path_ok(chemin):
    """« semestre/fiche » ou « semestre/UE/fiche », sans rien de piégé."""
    parts = chemin.split("/")
    return 2 <= len(parts) <= 3 and all(NAME.match(p) for p in parts)


def fiche_file(chemin):
    """Le fichier d'une fiche : « perso/… » dans data/perso/, sinon data/revision/.
    None si le chemin est piégé."""
    if chemin.startswith("perso/"):
        rest = chemin[len("perso/"):]
        return PERSO_DIR / f"{rest}.html" if fiche_path_ok(rest) else None
    return REVISION_DIR / f"{chemin}.html" if fiche_path_ok(chemin) else None


# ---------------------------------------------------------------------
# Progression d'une fiche (ce qu'elle garde dans le navigateur)
# ---------------------------------------------------------------------
def check_progression(payload: bytes):
    """Un objet { clé: texte ou null } (null = clé effacée)."""
    if len(payload) > MAX_BODY:
        raise ValueError("trop gros")
    data = json.loads(payload)
    if not isinstance(data, dict) or not all(
            isinstance(k, str) and (v is None or isinstance(v, str)) for k, v in data.items()):
        raise ValueError("doit être un objet de textes")
    return data


def read_progression(chemin):
    return _read_json(PROGRESSION_DIR / f"{chemin}.json")


def inject_store(page, prog):
    """Ajoute, tout en haut de <head>, la progression enregistrée et hub-store.js.
    Ils passent avant le code de la fiche, qui retrouve donc ses données."""
    data = json.dumps(prog, ensure_ascii=False).replace("<", "\\u003c")  # ne ferme pas <script>
    tag = f'<script>window.__HUB_PROG={data}</script><script src="/hub-store.js"></script>'
    m = re.search(r"<head[^>]*>", page, re.I)
    return page[:m.end()] + tag + page[m.end():] if m else tag + page


# ---------------------------------------------------------------------
# Serveur HTTP
# ---------------------------------------------------------------------
class JsonMixin:
    def _send(self, body: bytes, ctype, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, code=200):
        self._send(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", code)

    def end_headers(self):
        # Pas de cache : une modification est visible au rechargement.
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _body(self):
        length = int(self.headers.get("Content-Length", "0"))
        return self.rfile.read(min(length, MAX_BODY + 1))

    def log_message(self, fmt, *args):
        # Journal discret : seulement les erreurs.
        if args and str(args[1])[:1] in "45":
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class Handler(JsonMixin, SimpleHTTPRequestHandler):
    """Le Hub : le site, ta liste de sites et l'arbre des fiches."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    # --- Sécurité ---
    def _host_ok(self) -> bool:
        """
        Refuse les requêtes dont l'en-tête Host n'est pas le nôtre.
        Protège contre le « DNS rebinding » (un site malveillant qui se fait
        passer pour 127.0.0.1 afin de lire nos données).
        """
        return self.headers.get("Host", "") in ALLOWED_HOSTS

    # --- Lecture ---
    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        if self.path == "/api/ping":
            return self._send_json("ok")
        if self.path == "/api/data":
            try:
                return self._send_json(json.loads(DATA_FILE.read_text()))
            except (OSError, ValueError):
                return self._send_json(None)
        if self.path == "/api/revision":
            return self._send_json({"fiches": FICHES_URL, "semestres": scan_revision()})
        if self.path == "/api/perso":
            return self._send_json({"fiches": FICHES_URL + "/perso", "semestres": scan_revision(PERSO_DIR)})
        if self.path.startswith("/api/"):
            return self.send_error(404)
        return super().do_GET()  # fichiers du site

    # --- Écriture ---
    def do_PUT(self):
        if not self._host_ok():
            return self.send_error(403)
        if self.path != "/api/data":
            return self.send_error(404)
        # En-tête obligatoire : un autre site ne peut pas l'ajouter sans
        # autorisation (CORS), donc il ne peut pas écrire dans nos données.
        if self.headers.get("X-Hub") != "1":
            return self.send_error(403)
        try:
            data = check_data(self._body())
        except (ValueError, json.JSONDecodeError):
            return self.send_error(400)
        write_data(data)
        return self._send_json("ok")


class FichesHandler(JsonMixin, BaseHTTPRequestHandler):
    """Les fiches : seulement les .html de data/revision/ et data/perso/, et leur progression."""

    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in FICHES_ALLOWED_HOSTS

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        if self.path == "/hub-store.js":
            return self._send(STORE_JS.read_bytes(), "text/javascript; charset=utf-8")
        chemin = self.path.split("?")[0].lstrip("/")
        f = fiche_file(chemin[:-5]) if chemin.endswith(".html") else None
        if not f:
            return self.send_error(404)
        chemin = chemin[:-5]
        try:
            page = f.read_text(errors="replace")
        except OSError:
            return self.send_error(404)
        body = inject_store(page, read_progression(chemin)).encode()
        return self._send(body, "text/html; charset=utf-8")

    def do_PUT(self):
        if not self._host_ok():
            return self.send_error(403)
        prefix = "/api/progression/"
        chemin = self.path[len(prefix):] if self.path.startswith(prefix) else ""
        f = fiche_file(chemin)
        if not f or not f.is_file():
            return self.send_error(404)
        if self.headers.get("X-Hub") != "1":
            return self.send_error(403)
        try:
            changes = check_progression(self._body())
        except (ValueError, json.JSONDecodeError):
            return self.send_error(400)
        # Une clé à null est gardée : un autre appareil saura l'effacer aussi.
        with PROG_LOCK:  # deux envois simultanés ne perdent pas de clé
            prog = read_progression(chemin)
            prog.update(changes)
            write_data(prog, PROGRESSION_DIR / f"{chemin}.json")
        return self._send_json("ok")


def main():
    hub = ThreadingHTTPServer((HOST, PORT), Handler)
    fiches = ThreadingHTTPServer((HOST, FICHES_PORT), FichesHandler)
    threading.Thread(target=fiches.serve_forever, daemon=True).start()
    print(f"Hub : http://{HOST}:{PORT}/  ·  fiches : {FICHES_URL}  (Ctrl+C pour arrêter)")
    try:
        hub.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
