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
import time
import unicodedata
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
CATALOGUE = HUB_DIR / "data" / "catalogue.json"          # artefacts claude.ai copiés (scripts/maj-perso.py)
CORBEILLE = HUB_DIR / "data" / "corbeille"               # ce que le crayon supprime
MAX_COPIE = 8 * 1024 * 1024                              # une copie d'artefact (images comprises)
PROGRESSION_DIR = HUB_DIR / "data" / "progression"       # progression des fiches (hors Git)
STORE_JS = Path(__file__).resolve().parent / "hub-store.js"
MAX_BODY = 512 * 1024                                    # 512 Ko max par envoi
ALLOWED_HOSTS = allowed_hosts(PORT, os.environ.get("HUB_ALLOWED_HOSTS", ""))
FICHES_ALLOWED_HOSTS = allowed_hosts(FICHES_PORT, os.environ.get("HUB_FICHES_ALLOWED_HOSTS", ""))
FICHES_URL = os.environ.get("HUB_FICHES_URL", f"http://127.0.0.1:{FICHES_PORT}")

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")       # nom de dossier ou de fiche
PROG_LOCK = threading.Lock()
EDIT_LOCK = threading.Lock()                            # crayon et copies : un à la fois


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


def _titres(fiches, meta):
    """Titre choisi avec le crayon (gardé quand la copie est remise à jour)."""
    t = meta.get("titres") if isinstance(meta.get("titres"), dict) else {}
    for f in fiches:
        nom = f["chemin"].rsplit("/", 1)[-1]
        if isinstance(t.get(nom), str) and t[nom].strip():
            f["titre"] = t[nom].strip()[:120]
    return fiches


def _attente(espace, groupe):
    """Artefacts ajoutés avec le crayon, pas encore copiés : [{titre, url}]."""
    out = []
    for e in read_catalogue()["artefacts"]:
        dest = str(e.get("dest", ""))
        if dest.rsplit("/", 1)[0] == f"{espace}/{groupe}" and not e.get("maj"):
            out.append({"titre": str(e.get("titre") or dest.rsplit("/", 1)[-1]), "url": e["url"]})
    return out


def scan_revision(root=None):
    """Semestres → UE → fiches, lu dans les dossiers (rien à tenir à jour)."""
    root = root or REVISION_DIR
    espace = "perso" if root == PERSO_DIR else "revision"
    if not root.is_dir():
        return []
    tree = []
    for sem in sorted(d for d in root.iterdir() if d.is_dir() and NAME.match(d.name)):
        ues = []
        for ue in sorted(d for d in sem.iterdir() if d.is_dir() and NAME.match(d.name)):
            meta = _read_json(ue / "ue.json")
            ues.append({"id": ue.name, "nom": str(meta.get("nom", ue.name)),
                        "fiches": _titres(_fiches(ue, f"{sem.name}/{ue.name}"), meta), "liens": _liens(meta),
                        "attente": _attente(espace, f"{sem.name}/{ue.name}")})
        smeta = _read_json(sem / "semestre.json")
        tree.append({"id": sem.name, "nom": str(smeta.get("nom", sem.name)),
                     "fiches": _titres(_fiches(sem, sem.name), smeta), "ues": ues})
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
# Le crayon des onglets Révision et Perso
# ---------------------------------------------------------------------
# Tout passe par edit(espace, {op, ...}) : le serveur est le seul à ranger
# les dossiers et le catalogue, quel que soit l'appareil. Rien n'est effacé
# pour de bon : une fiche supprimée part dans data/corbeille/.
class EditError(ValueError):
    pass


def slug(texte, upper=False):
    """« Développement perso ! » -> « developpement-perso » (ou en majuscules)."""
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:40].strip("-")
    return t.upper() if upper else t.lower()


def read_catalogue():
    c = _read_json(CATALOGUE)
    c["artefacts"] = [e for e in c.get("artefacts", []) if isinstance(e, dict) and isinstance(e.get("url"), str)]
    return c


def _root(espace):
    if espace == "perso":
        return PERSO_DIR
    if espace == "revision":
        return REVISION_DIR
    raise EditError("espace inconnu")


def _dossier(root, rel, doit_exister=True):
    """« CAT » ou « CAT/GROUPE », vérifié, dans l'espace."""
    parts = str(rel or "").split("/")
    if not 1 <= len(parts) <= 2 or not all(NAME.match(p) for p in parts):
        raise EditError("dossier invalide")
    d = root.joinpath(*parts)
    if doit_exister and not d.is_dir():
        raise EditError("dossier introuvable")
    return d


def _fiche(root, chemin):
    if not fiche_path_ok(str(chemin or "")):
        raise EditError("chemin invalide")
    f = root / f"{chemin}.html"
    if not f.is_file():
        raise EditError("fiche introuvable")
    return f


def _libre(parent, base):
    nom, i = base, 2
    while (parent / nom).exists() or (parent / f"{nom}.html").exists():
        nom, i = f"{base}-{i}", i + 1
    return nom


def _nom(op):
    nom = str(op.get("nom") or "").strip()[:80]
    if not nom:
        raise EditError("nom vide")
    return nom


def _sur_catalogue(fn):
    cat = read_catalogue()
    fn(cat["artefacts"])
    write_data(cat, CATALOGUE)


def edit(espace, op):
    root = _root(espace)
    if not isinstance(op, dict):
        raise EditError("demande invalide")
    with EDIT_LOCK:
        return _edit(espace, root, op)


def _edit(espace, root, op):
    kind = op.get("op")
    if kind == "nouvelle-categorie":
        nom = _nom(op)
        ids = [d.name for d in root.iterdir() if d.is_dir()] if root.is_dir() else []
        nums = [int(m.group(1)) for i in ids if (m := re.match(r"(\d+)-", i))]
        base = slug(nom, upper=True) or "CATEGORIE"
        if nums:
            base = f"{max(nums) + 1}-{base}"
        d = root / _libre(root, base)
        d.mkdir(parents=True)
        write_data({"nom": nom}, d / "semestre.json")
        return {"categorie": d.name}
    if kind == "nouveau-groupe":
        cat = _dossier(root, op.get("categorie"))
        if "/" in str(op.get("categorie")):
            raise EditError("catégorie invalide")
        nom = _nom(op)
        d = cat / _libre(cat, slug(nom, upper=True) or "GROUPE")
        d.mkdir()
        write_data({"nom": nom}, d / "ue.json")
        return {"groupe": d.name}
    if kind in ("renommer-groupe", "renommer-categorie"):
        rel = op.get("categorie") if kind == "renommer-categorie" else f'{op.get("categorie")}/{op.get("groupe")}'
        d = _dossier(root, rel)
        f = d / ("semestre.json" if kind == "renommer-categorie" else "ue.json")
        meta = _read_json(f)
        meta["nom"] = _nom(op)
        write_data(meta, f)
        return {}
    if kind == "supprimer-groupe":
        d = _dossier(root, f'{op.get("categorie")}/{op.get("groupe")}')
        rel = f"{d.parent.name}/{d.name}"
        if any(d.glob("*.html")) or _liens(_read_json(d / "ue.json")) or _attente(espace, rel) \
                or any(p for p in d.iterdir() if p.is_dir()):
            raise EditError("le groupe n'est pas vide")
        for p in d.iterdir():
            p.unlink()
        d.rmdir()
        return {}
    if kind == "renommer":
        f = _fiche(root, op.get("chemin"))
        _titre_perso(root, f, str(op.get("titre") or "").strip()[:120])
        return {}
    if kind == "ajouter":
        return _ajouter(espace, root, op)
    if kind == "deplacer":
        vers = _dossier(root, op.get("vers"))
        if isinstance(op.get("lien"), dict):
            lien = _retire_lien(root, op["lien"])
            if vers.parent == root:
                raise EditError("un lien va dans un groupe")
            meta = _read_json(vers / "ue.json")
            meta["liens"] = _liens(meta) + [lien]
            write_data(meta, vers / "ue.json")
            return {}
        f = _fiche(root, op.get("chemin"))
        if (vers / f.name).exists():
            raise EditError("une fiche du même nom est déjà là")
        ancien, nouveau = str(op["chemin"]), f"{vers.relative_to(root).as_posix()}/{f.stem}"
        titre = _titre_perso(root, f, None)                 # le titre choisi suit la fiche
        f.rename(vers / f.name)
        if titre:
            _titre_perso(root, vers / f.name, titre)
        pre = "perso/" if espace == "perso" else ""
        prog = PROGRESSION_DIR / f"{pre}{ancien}.json"
        if prog.is_file():
            (PROGRESSION_DIR / f"{pre}{nouveau}.json").parent.mkdir(parents=True, exist_ok=True)
            prog.rename(PROGRESSION_DIR / f"{pre}{nouveau}.json")
        def bouge(arts):
            for e in arts:
                if e.get("dest") == f"{espace}/{ancien}":
                    e["dest"] = f"{espace}/{nouveau}"
        _sur_catalogue(bouge)
        return {"chemin": nouveau}
    if kind == "supprimer":
        if isinstance(op.get("lien"), dict):
            _retire_lien(root, op["lien"])
            return {}
        if isinstance(op.get("attente"), str):
            url = op["attente"]
            _sur_catalogue(lambda arts: arts.__setitem__(slice(None), [
                e for e in arts if not (e["url"] == url and not e.get("maj") and str(e.get("dest", "")).startswith(espace + "/"))]))
            return {}
        f = _fiche(root, op.get("chemin"))
        chemin = str(op["chemin"])
        poubelle = CORBEILLE / espace
        poubelle.mkdir(parents=True, exist_ok=True)
        f.rename(poubelle / f"{chemin.replace('/', '__')}.{time.strftime('%Y%m%d-%H%M%S')}.html")
        _sur_catalogue(lambda arts: arts.__setitem__(slice(None), [
            e for e in arts if e.get("dest") != f"{espace}/{chemin}"]))
        return {}
    raise EditError("action inconnue")


def _titre_perso(root, f, titre):
    """Titre choisi d'une fiche, gardé dans ue.json (ou semestre.json).
    titre=None : le retire et le renvoie ; "" : l'efface ; sinon : l'enregistre."""
    mf = f.parent / ("semestre.json" if f.parent.parent == root else "ue.json")
    meta = _read_json(mf)
    titres = meta.get("titres") if isinstance(meta.get("titres"), dict) else {}
    ancien = titres.pop(f.stem, None)
    if titre:
        titres[f.stem] = titre
    if titres or "titres" in meta:
        meta["titres"] = titres
        write_data(meta, mf)
    return ancien


def _retire_lien(root, lien):
    d = _dossier(root, lien.get("groupe"))
    meta = _read_json(d / "ue.json")
    liens = _liens(meta)
    reste = [l for l in liens if l["url"] != lien.get("url")]
    if len(reste) == len(liens):
        raise EditError("lien introuvable")
    meta["liens"] = reste
    write_data(meta, d / "ue.json")
    return next(l for l in liens if l["url"] == lien.get("url"))


def _ajouter(espace, root, op):
    vers = _dossier(root, op.get("vers"))
    url = str(op.get("url") or "").strip()
    titre = str(op.get("titre") or "").strip()[:120]
    if op.get("mode") == "lien":
        if not re.match(r"https?://[^\s]+$", url) or vers.parent == root:
            raise EditError("adresse ou groupe invalide")
        meta = _read_json(vers / "ue.json")
        hote = re.sub(r"^www\.", "", url.split("/")[2])
        meta["liens"] = _liens(meta) + [{"titre": titre or hote, "url": url}]
        write_data(meta, vers / "ue.json")
        return {}
    m = re.match(r"https://claude\.ai/(?:code/)?artifact/(?:[^/?#]*-)?([A-Za-z0-9]{10,40})/?$", url)
    if not m:
        raise EditError("une copie demande un lien d'artefact claude.ai")
    url = f"https://claude.ai/artifact/{m.group(1)}"
    cat = read_catalogue()
    if any(e["url"] == url for e in cat["artefacts"]):
        raise EditError("cet artefact est déjà dans le Portail")
    nom = _libre(vers, slug(titre) or m.group(1).lower())
    dest = f"{espace}/{vers.relative_to(root).as_posix()}/{nom}"
    cat["artefacts"].append({"url": url, "dest": dest, "maj": "", "genre": "?", "titre": titre or nom})
    write_data(cat, CATALOGUE)
    return {"dest": dest}


def save_copy(d):
    """Une copie envoyée par la tâche du PC : rangée là où le catalogue l'attend."""
    if not isinstance(d, dict) or not isinstance(d.get("html"), str) \
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("maj"))):
        raise EditError("copie invalide")
    with EDIT_LOCK:
        cat = read_catalogue()
        e = next((x for x in cat["artefacts"] if x["url"] == d.get("url")), None)
        if not e:
            raise EditError("artefact inconnu du catalogue")
        espace, _, chemin = str(e.get("dest", "")).partition("/")
        root = _root(espace)
        if not fiche_path_ok(chemin):
            raise EditError("destination invalide")
        f = root / f"{chemin}.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f"{f.name}.{threading.get_ident()}.tmp")
        tmp.write_text(d["html"])
        os.replace(tmp, f)
        e["maj"] = d["maj"]
        if d.get("genre") in ("page", "docs"):
            e["genre"] = d["genre"]
        write_data(cat, CATALOGUE)
        return {"dest": e["dest"]}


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
        if self.path == "/api/catalogue":
            return self._send_json(read_catalogue())
        if self.path == "/api/perso":
            return self._send_json({"fiches": FICHES_URL + "/perso", "semestres": scan_revision(PERSO_DIR)})
        if self.path.startswith("/api/"):
            return self.send_error(404)
        return super().do_GET()  # fichiers du site

    # --- Écriture ---
    def do_POST(self):
        """Le crayon des onglets : POST /api/espace/<revision|perso> {op, ...}."""
        if not self._host_ok():
            return self.send_error(403)
        m = re.fullmatch(r"/api/espace/(revision|perso)", self.path)
        if not m:
            return self.send_error(404)
        if self.headers.get("X-Hub") != "1":
            return self.send_error(403)
        try:
            return self._send_json(edit(m.group(1), json.loads(self._body())))
        except (EditError, ValueError) as e:
            return self._send_json({"erreur": str(e)}, 400)

    def do_PUT(self):
        if not self._host_ok():
            return self.send_error(403)
        if self.path == "/api/copie":
            if self.headers.get("X-Hub") != "1":
                return self.send_error(403)
            n = int(self.headers.get("Content-Length", "0"))
            if n > MAX_COPIE:
                return self.send_error(413)
            try:
                return self._send_json(save_copy(json.loads(self.rfile.read(n))))
            except (EditError, ValueError) as e:
                return self._send_json({"erreur": str(e)}, 400)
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
