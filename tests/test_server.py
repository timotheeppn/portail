"""
tests/test_server.py — TESTS DU SERVEUR LOCAL
Lancer depuis le dossier Hub :   python3 -m unittest discover tests
"""
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import hub_server as hs  # noqa: E402


class DataTests(unittest.TestCase):
    def test_check_data(self):
        self.assertEqual(hs.check_data(b"[]"), [])
        with self.assertRaises(ValueError):
            hs.check_data(b"{}")
        with self.assertRaises(ValueError):
            hs.check_data(b"x" * (hs.MAX_BODY + 1))
        with self.assertRaises(ValueError):
            hs.check_data(b"pas du json")


    def test_concurrent_writes(self):
        """Deux enregistrements en même temps ne cassent pas le fichier."""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "hub-data.json"
            data = [{"title": "A" * 1000, "items": []}] * 200
            errors = []

            def write():
                try:
                    hs.write_data(data, path)
                except OSError as e:
                    errors.append(e)

            threads = [threading.Thread(target=write) for _ in range(20)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(errors, [])
            self.assertEqual(json.loads(path.read_text()), data)
            self.assertEqual(list(Path(d).glob("*.tmp")), [])


class HttpTests(unittest.TestCase):
    """Démarre un vrai serveur sur un port libre et l'interroge."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        hs.DATA_FILE = Path(cls.tmp.name) / "data" / "hub-data.json"
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), hs.Handler)
        cls.port = cls.srv.server_address[1]
        hs.ALLOWED_HOSTS = {f"127.0.0.1:{cls.port}"}
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def req(self, path, method="GET", body=None, headers=None):
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=body,
                                   method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(r) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_ping_and_page(self):
        self.assertEqual(self.req("/api/ping"), (200, b'"ok"'))
        code, body = self.req("/")
        self.assertEqual(code, 200)
        self.assertIn(b"<title>Portail</title>", body)

    def test_data_roundtrip(self):
        h = {"X-Hub": "1", "Content-Type": "application/json"}
        self.assertEqual(self.req("/api/data", "PUT", b'[{"title":"A","items":[]}]', h)[0], 200)
        code, body = self.req("/api/data")
        self.assertEqual(json.loads(body), [{"title": "A", "items": []}])

    def test_put_without_header_refused(self):
        """Un autre site ne peut pas ajouter X-Hub : il ne peut pas écrire."""
        self.assertEqual(self.req("/api/data", "PUT", b"[]")[0], 403)

    def test_put_bad_json_refused(self):
        self.assertEqual(self.req("/api/data", "PUT", b"{}", {"X-Hub": "1"})[0], 400)

    def test_wrong_host_refused(self):
        """Protection DNS rebinding : Host inconnu -> 403."""
        self.assertEqual(self.req("/api/data", headers={"Host": "evil.com"})[0], 403)

    def test_unknown_api_404(self):
        self.assertEqual(self.req("/api/nimporte")[0], 404)

    def test_no_path_traversal(self):
        """Impossible de lire un fichier en dehors du dossier hub/."""
        code, body = self.req("/../server/hub_server.py")
        self.assertNotIn(b"ThreadingHTTPServer", body)


# ---------------------------------------------------------------------
# Hub privé : réglages réseau, onglet Révision, fiches et progression
# ---------------------------------------------------------------------
def fiche(title, resume=None):
    meta = f'<meta name="claude:search" content="{resume}">' if resume else ""
    return f"<!DOCTYPE html><html><head><title>{title}</title>{meta}</head><body>x</body></html>"


def make_revision(root: Path):
    """Arbre de test : GI03/{planning.html, AI03/a.html, LH16 (liens)}."""
    sem = root / "GI03"
    (sem / "AI03").mkdir(parents=True)
    (sem / "LH16").mkdir()
    (sem / "semestre.json").write_text('{"nom": "GI03 (automne)"}')
    (sem / "planning.html").write_text(fiche("Planning &amp; co"))
    (sem / "AI03" / "ue.json").write_text('{"nom": "Tests"}')
    (sem / "AI03" / "a.html").write_text(fiche("Fiche A", "Résumé de A"))
    (sem / "AI03" / "a.html.bak").write_text(fiche("Vieille"))
    (sem / "AI03" / "mauvais nom.html").write_text(fiche("Ignorée"))
    (sem / "LH16" / "ue.json").write_text(
        '{"nom": "Anglais", "liens": [{"titre": "Ethics", "url": "https://claude.ai/artifact/x"},'
        '{"titre": "Piège", "url": "javascript:alert(1)"}]}')


class ConfigTests(unittest.TestCase):
    def test_allowed_hosts(self):
        self.assertEqual(hs.allowed_hosts(8570, ""), {"127.0.0.1:8570", "localhost:8570"})
        self.assertEqual(hs.allowed_hosts(8570, " a.ts.net:8446 , b:1,"),
                         {"127.0.0.1:8570", "localhost:8570", "a.ts.net:8446", "b:1"})


class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        make_revision(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_tree(self):
        t = hs.scan_revision(self.root)
        self.assertEqual(len(t), 1)
        sem = t[0]
        self.assertEqual((sem["id"], sem["nom"]), ("GI03", "GI03 (automne)"))
        self.assertEqual(sem["fiches"], [{"chemin": "GI03/planning", "titre": "Planning & co", "resume": ""}])
        ues = {u["id"]: u for u in sem["ues"]}
        self.assertEqual(ues["AI03"]["nom"], "Tests")
        # .bak et noms avec espace ignorés
        self.assertEqual(ues["AI03"]["fiches"],
                         [{"chemin": "GI03/AI03/a", "titre": "Fiche A", "resume": "Résumé de A"}])
        # Seuls les liens http(s) sont gardés
        self.assertEqual(ues["LH16"]["liens"], [{"titre": "Ethics", "url": "https://claude.ai/artifact/x"}])

    def test_missing_dir(self):
        self.assertEqual(hs.scan_revision(self.root / "absent"), [])

    def test_broken_json_ignored(self):
        (self.root / "GI03" / "AI03" / "ue.json").write_text("{cassé")
        ues = {u["id"]: u for u in hs.scan_revision(self.root)[0]["ues"]}
        self.assertEqual(ues["AI03"]["nom"], "AI03")

    def test_fiche_path(self):
        for ok in ("GI03/AI03/a", "GI03/planning"):
            self.assertTrue(hs.fiche_path_ok(ok), ok)
        for bad in ("../x", "GI03/../x", "a/b/c/d", "a", "a/b.html", "a//b", "a/ b", ""):
            self.assertFalse(hs.fiche_path_ok(bad), bad)

    def test_fiche_file(self):
        """Perso : « perso/… » mène à data/perso/, le reste à data/revision/."""
        self.assertEqual(hs.fiche_file("GI03/AI03/a"), hs.REVISION_DIR / "GI03/AI03/a.html")
        self.assertEqual(hs.fiche_file("perso/1-PROJETS/JARVIS/carte"),
                         hs.PERSO_DIR / "1-PROJETS/JARVIS/carte.html")
        self.assertEqual(hs.fiche_file("perso/MOI/cv"), hs.PERSO_DIR / "MOI/cv.html")
        for bad in ("perso/x", "perso/a/b/c/d", "perso/../x", "a/b/c/d", "", "perso"):
            self.assertIsNone(hs.fiche_file(bad), bad)

    def test_source_and_date(self):
        """Une copie d'artefact donne son original et sa date ; adresse non https ignorée."""
        f = self.root / "GI03" / "copie.html"
        f.write_text('<html><head><meta name="hub:source" content="https://claude.ai/artifact/x">'
                     '<meta name="hub:maj" content="2026-12-10"><title>Copie</title></head></html>')
        info = hs._fiche_info(f, "GI03/copie")
        self.assertEqual((info["source"], info["maj"]), ("https://claude.ai/artifact/x", "2026-12-10"))
        f.write_text('<head><meta name="hub:source" content="javascript:alert(1)"><title>P</title></head>')
        self.assertNotIn("source", hs._fiche_info(f, "GI03/copie"))

    def test_inject(self):
        out = hs.inject_store('<html><head lang="fr"><title>t</title></head></html>', {"k": "</script>"})
        head = out.index('<head lang="fr">') + len('<head lang="fr">')
        self.assertTrue(out[head:].startswith("<script>"))
        self.assertIn('<script src="/hub-store.js"></script>', out)
        self.assertNotIn("</script>\"", out)          # la valeur ne ferme pas le script
        self.assertIn("\\u003c/script>", out)
        # Sans <head> : le script est mis tout au début
        self.assertTrue(hs.inject_store("<p>x</p>", {}).startswith("<script>"))

    def test_check_progression(self):
        self.assertEqual(hs.check_progression(b'{"a": "1", "b": null}'), {"a": "1", "b": None})
        for bad in (b"[]", b'{"a": 1}', b"pas du json", b'{"a": "' + b"x" * hs.MAX_BODY + b'"}'):
            with self.assertRaises(ValueError):
                hs.check_progression(bad)


class EditionTests(unittest.TestCase):
    """Le crayon des onglets Révision et Perso : groupes, ajout, déplacement, suppression."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = Path(self.tmp.name)
        make_revision(r / "revision")
        (r / "perso" / "1-PROJETS" / "JARVIS").mkdir(parents=True)
        (r / "perso" / "1-PROJETS" / "semestre.json").write_text('{"nom": "Projets"}')
        (r / "perso" / "1-PROJETS" / "JARVIS" / "ue.json").write_text('{"nom": "Jarvis"}')
        (r / "perso" / "1-PROJETS" / "JARVIS" / "carte.html").write_text(fiche("Carte"))
        (r / "progression" / "perso" / "1-PROJETS" / "JARVIS").mkdir(parents=True)
        (r / "progression" / "perso" / "1-PROJETS" / "JARVIS" / "carte.json").write_text('{"k": "1"}')
        (r / "catalogue.json").write_text(json.dumps({"artefacts": [
            {"url": "https://claude.ai/artifact/AAA", "dest": "perso/1-PROJETS/JARVIS/carte", "maj": "2026-12-19", "genre": "page"}]}))
        self.old = (hs.REVISION_DIR, hs.PERSO_DIR, hs.PROGRESSION_DIR, hs.CATALOGUE, hs.CORBEILLE)
        hs.REVISION_DIR, hs.PERSO_DIR, hs.PROGRESSION_DIR = r / "revision", r / "perso", r / "progression"
        hs.CATALOGUE, hs.CORBEILLE = r / "catalogue.json", r / "corbeille"
        self.r = r

    def tearDown(self):
        hs.REVISION_DIR, hs.PERSO_DIR, hs.PROGRESSION_DIR, hs.CATALOGUE, hs.CORBEILLE = self.old
        self.tmp.cleanup()

    def cat(self):
        return json.loads(hs.CATALOGUE.read_text())["artefacts"]

    def test_slug(self):
        self.assertEqual(hs.slug("Développement perso !", upper=True), "DEVELOPPEMENT-PERSO")
        self.assertEqual(hs.slug("Carte de Jarvis"), "carte-de-jarvis")
        self.assertEqual(hs.slug("///"), "")

    def test_new_group_and_category(self):
        res = hs.edit("perso", {"op": "nouveau-groupe", "categorie": "1-PROJETS", "nom": "Mes idées"})
        self.assertEqual(res["groupe"], "MES-IDEES")
        self.assertEqual(json.loads((hs.PERSO_DIR / "1-PROJETS/MES-IDEES/ue.json").read_text())["nom"], "Mes idées")
        # même nom : un identifiant libre
        self.assertEqual(hs.edit("perso", {"op": "nouveau-groupe", "categorie": "1-PROJETS", "nom": "Mes idées"})["groupe"], "MES-IDEES-2")
        res = hs.edit("perso", {"op": "nouvelle-categorie", "nom": "Lectures"})
        self.assertEqual(res["categorie"], "2-LECTURES")                       # garde l'ordre numéroté
        self.assertEqual(hs.scan_revision(hs.PERSO_DIR)[1]["nom"], "Lectures")

    def test_rename_group_keeps_links(self):
        hs.edit("revision", {"op": "renommer-groupe", "categorie": "GI03", "groupe": "LH16", "nom": "Anglais LH16"})
        ue = json.loads((hs.REVISION_DIR / "GI03/LH16/ue.json").read_text())
        self.assertEqual(ue["nom"], "Anglais LH16")
        self.assertEqual(len(ue["liens"]), 2)
        hs.edit("revision", {"op": "renommer-categorie", "categorie": "GI03", "nom": "GI03 automne"})
        self.assertEqual(hs.scan_revision(hs.REVISION_DIR)[0]["nom"], "GI03 automne")

    def test_rename_fiche_survives_refresh(self):
        hs.edit("perso", {"op": "renommer", "chemin": "1-PROJETS/JARVIS/carte", "titre": "Ma carte"})
        (hs.PERSO_DIR / "1-PROJETS/JARVIS/carte.html").write_text(fiche("Carte v2"))   # copie remise à jour
        f = hs.scan_revision(hs.PERSO_DIR)[0]["ues"][0]["fiches"][0]
        self.assertEqual(f["titre"], "Ma carte")

    def test_move_fiche_with_progress_and_catalogue(self):
        hs.edit("perso", {"op": "nouveau-groupe", "categorie": "1-PROJETS", "nom": "Archive"})
        hs.edit("perso", {"op": "deplacer", "chemin": "1-PROJETS/JARVIS/carte", "vers": "1-PROJETS/ARCHIVE"})
        self.assertTrue((hs.PERSO_DIR / "1-PROJETS/ARCHIVE/carte.html").is_file())
        self.assertFalse((hs.PERSO_DIR / "1-PROJETS/JARVIS/carte.html").exists())
        self.assertTrue((hs.PROGRESSION_DIR / "perso/1-PROJETS/ARCHIVE/carte.json").is_file())
        self.assertEqual(self.cat()[0]["dest"], "perso/1-PROJETS/ARCHIVE/carte")

    def test_move_keeps_custom_title(self):
        hs.edit("perso", {"op": "renommer", "chemin": "1-PROJETS/JARVIS/carte", "titre": "Ma carte"})
        hs.edit("perso", {"op": "nouveau-groupe", "categorie": "1-PROJETS", "nom": "Archive"})
        hs.edit("perso", {"op": "deplacer", "chemin": "1-PROJETS/JARVIS/carte", "vers": "1-PROJETS/ARCHIVE"})
        ues = {u["id"]: u for u in hs.scan_revision(hs.PERSO_DIR)[0]["ues"]}
        self.assertEqual(ues["ARCHIVE"]["fiches"][0]["titre"], "Ma carte")

    def test_link_without_title_shows_host(self):
        hs.edit("perso", {"op": "ajouter", "url": "https://vercel.com/", "vers": "1-PROJETS/JARVIS", "mode": "lien"})
        self.assertEqual(hs.scan_revision(hs.PERSO_DIR)[0]["ues"][0]["liens"][0]["titre"], "vercel.com")

    def test_move_refused(self):
        for bad in ({"op": "deplacer", "chemin": "1-PROJETS/JARVIS/carte", "vers": "../x"},
                    {"op": "deplacer", "chemin": "1-PROJETS/JARVIS/absente", "vers": "1-PROJETS"},
                    {"op": "deplacer", "chemin": "1-PROJETS/JARVIS/carte", "vers": "1-PROJETS/INCONNU"},
                    {"op": "inconnue"}, {"op": "renommer", "chemin": "../../x", "titre": "t"}):
            with self.assertRaises(hs.EditError, msg=bad):
                hs.edit("perso", bad)
        with self.assertRaises(hs.EditError):
            hs.edit("ailleurs", {"op": "nouvelle-categorie", "nom": "x"})

    def test_delete_goes_to_bin_and_leaves_catalogue(self):
        hs.edit("perso", {"op": "supprimer", "chemin": "1-PROJETS/JARVIS/carte"})
        self.assertFalse((hs.PERSO_DIR / "1-PROJETS/JARVIS/carte.html").exists())
        self.assertEqual(len(list((hs.CORBEILLE / "perso").glob("*.html"))), 1)
        self.assertEqual(self.cat(), [])                                    # la mise à jour ne la recrée pas

    def test_add_copy_is_pending_until_copied(self):
        res = hs.edit("perso", {"op": "ajouter", "url": "https://claude.ai/artifact/BBBBBBBBBBBB",
                                "vers": "1-PROJETS/JARVIS", "mode": "copie", "titre": "Nouveau plan"})
        self.assertEqual(res["dest"], "perso/1-PROJETS/JARVIS/nouveau-plan")
        ue = hs.scan_revision(hs.PERSO_DIR)[0]["ues"][0]
        self.assertEqual(ue["attente"], [{"titre": "Nouveau plan", "url": "https://claude.ai/artifact/BBBBBBBBBBBB"}])
        # la tâche envoie la copie : elle devient une fiche
        hs.save_copy({"url": "https://claude.ai/artifact/BBBBBBBBBBBB", "maj": "2026-12-23", "genre": "docs",
                      "html": fiche("Nouveau plan")})
        ue = hs.scan_revision(hs.PERSO_DIR)[0]["ues"][0]
        self.assertEqual(ue["attente"], [])
        self.assertIn("1-PROJETS/JARVIS/nouveau-plan", [f["chemin"] for f in ue["fiches"]])
        self.assertEqual(self.cat()[1]["maj"], "2026-12-23")
        # déjà dans le catalogue : refusé ; pas claude.ai : refusé en copie
        with self.assertRaises(hs.EditError):
            hs.edit("perso", {"op": "ajouter", "url": "https://claude.ai/artifact/BBBBBBBBBBBB", "vers": "1-PROJETS/JARVIS", "mode": "copie"})
        with self.assertRaises(hs.EditError):
            hs.edit("perso", {"op": "ajouter", "url": "https://evil.com/x", "vers": "1-PROJETS/JARVIS", "mode": "copie"})

    def test_pending_can_be_removed(self):
        hs.edit("perso", {"op": "ajouter", "url": "https://claude.ai/artifact/CCCCCCCCCCCC", "vers": "1-PROJETS/JARVIS", "mode": "copie"})
        hs.edit("perso", {"op": "supprimer", "attente": "https://claude.ai/artifact/CCCCCCCCCCCC"})
        self.assertEqual(len(self.cat()), 1)

    def test_links_add_move_delete(self):
        hs.edit("revision", {"op": "ajouter", "url": "https://claude.ai/artifact/D", "vers": "GI03/AI03", "mode": "lien", "titre": "Slides"})
        ues = {u["id"]: u for u in hs.scan_revision(hs.REVISION_DIR)[0]["ues"]}
        self.assertEqual(ues["AI03"]["liens"], [{"titre": "Slides", "url": "https://claude.ai/artifact/D"}])
        hs.edit("revision", {"op": "deplacer", "lien": {"groupe": "GI03/AI03", "url": "https://claude.ai/artifact/D"}, "vers": "GI03/LH16"})
        ues = {u["id"]: u for u in hs.scan_revision(hs.REVISION_DIR)[0]["ues"]}
        self.assertEqual(ues["AI03"]["liens"], [])
        self.assertEqual(ues["LH16"]["liens"][-1]["titre"], "Slides")
        hs.edit("revision", {"op": "supprimer", "lien": {"groupe": "GI03/LH16", "url": "https://claude.ai/artifact/D"}})
        self.assertEqual(len(json.loads((hs.REVISION_DIR / "GI03/LH16/ue.json").read_text())["liens"]), 1)  # le lien piégé est nettoyé
        with self.assertRaises(hs.EditError):     # lien javascript: refusé
            hs.edit("revision", {"op": "ajouter", "url": "javascript:alert(1)", "vers": "GI03/AI03", "mode": "lien"})

    def test_delete_group_only_if_empty(self):
        with self.assertRaises(hs.EditError):
            hs.edit("perso", {"op": "supprimer-groupe", "categorie": "1-PROJETS", "groupe": "JARVIS"})
        hs.edit("perso", {"op": "nouveau-groupe", "categorie": "1-PROJETS", "nom": "Vide"})
        hs.edit("perso", {"op": "supprimer-groupe", "categorie": "1-PROJETS", "groupe": "VIDE"})
        self.assertFalse((hs.PERSO_DIR / "1-PROJETS/VIDE").exists())

    def test_save_copy_refuses_unknown_or_bad(self):
        for bad in ({"url": "https://claude.ai/artifact/ZZZ", "maj": "2026-12-23", "html": "x"},
                    {"url": "https://claude.ai/artifact/AAA", "maj": "hier", "html": "x"},
                    {"url": "https://claude.ai/artifact/AAA", "maj": "2026-12-23"}):
            with self.assertRaises(hs.EditError, msg=bad):
                hs.save_copy(bad)


class FichesHttpTests(unittest.TestCase):
    """Le serveur des fiches (2e adresse) et l'API Révision du Hub."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        make_revision(root / "revision")
        make_revision(root / "perso")
        hs.REVISION_DIR = root / "revision"
        hs.PERSO_DIR = root / "perso"
        hs.CATALOGUE = root / "catalogue.json"
        hs.CORBEILLE = root / "corbeille"
        hs.PROGRESSION_DIR = root / "progression"
        hs.DATA_FILE = root / "hub-data.json"
        cls.fiches = ThreadingHTTPServer(("127.0.0.1", 0), hs.FichesHandler)
        cls.hub = ThreadingHTTPServer(("127.0.0.1", 0), hs.Handler)
        cls.fport, cls.hport = cls.fiches.server_address[1], cls.hub.server_address[1]
        hs.FICHES_ALLOWED_HOSTS = {f"127.0.0.1:{cls.fport}"}
        hs.ALLOWED_HOSTS = {f"127.0.0.1:{cls.hport}"}
        hs.FICHES_URL = "https://fiches.exemple:8447"
        for s in (cls.fiches, cls.hub):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.fiches, cls.hub):
            s.shutdown()
            s.server_close()
        cls.tmp.cleanup()

    def req(self, port, path, method="GET", body=None, headers=None):
        r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body,
                                   method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(r) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, b""

    def test_fiche_served_with_store(self):
        code, body = self.req(self.fport, "/GI03/AI03/a.html")
        self.assertEqual(code, 200)
        self.assertIn(b"<title>Fiche A</title>", body)
        self.assertIn(b'<script src="/hub-store.js"></script>', body)

    def test_store_script(self):
        code, body = self.req(self.fport, "/hub-store.js")
        self.assertEqual(code, 200)
        self.assertIn(b"/api/progression/", body)

    def test_fiche_refused(self):
        for p in ("/GI03/AI03/absente.html", "/GI03/AI03/a.html.bak", "/GI03/AI03/ue.json",
                  "/../hub-data.json", "/GI03/../../hub-data.json", "/", "/GI03/AI03/a"):
            self.assertEqual(self.req(self.fport, p)[0], 404, p)

    def test_fiches_wrong_host(self):
        self.assertEqual(self.req(self.fport, "/GI03/AI03/a.html", headers={"Host": "evil.com"})[0], 403)

    def test_progression_roundtrip(self):
        h = {"X-Hub": "1", "Content-Type": "application/json"}
        url = "/api/progression/GI03/AI03/a"
        self.assertEqual(self.req(self.fport, url, "PUT", b'{"quiz": "{\\"score\\":3}"}', h)[0], 200)
        _, body = self.req(self.fport, "/GI03/AI03/a.html")
        self.assertIn(b'score', body)
        # null efface la clé
        self.req(self.fport, url, "PUT", b'{"quiz": null}', h)
        _, body = self.req(self.fport, "/GI03/AI03/a.html")
        self.assertNotIn(b"score", body)

    def test_progression_refused(self):
        h = {"X-Hub": "1"}
        self.assertEqual(self.req(self.fport, "/api/progression/GI03/AI03/a", "PUT", b"{}")[0], 403)
        self.assertEqual(self.req(self.fport, "/api/progression/GI03/AI03/a", "PUT", b"[]", h)[0], 400)
        self.assertEqual(self.req(self.fport, "/api/progression/GI03/AI03/absente", "PUT", b"{}", h)[0], 404)
        self.assertEqual(self.req(self.fport, "/api/progression/../../x", "PUT", b"{}", h)[0], 404)

    def test_hub_revision_api(self):
        code, body = self.req(self.hport, "/api/revision")
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["fiches"], "https://fiches.exemple:8447")
        self.assertEqual(data["semestres"][0]["id"], "GI03")

    def test_perso_api_and_fiche(self):
        code, body = self.req(self.hport, "/api/perso")
        self.assertEqual(code, 200)
        data = json.loads(body)
        self.assertEqual(data["fiches"], "https://fiches.exemple:8447/perso")
        self.assertEqual(data["semestres"][0]["ues"][0]["fiches"][0]["chemin"], "GI03/AI03/a")
        code, body = self.req(self.fport, "/perso/GI03/AI03/a.html")
        self.assertEqual(code, 200)
        self.assertIn(b"hub-store.js", body)
        self.assertEqual(self.req(self.fport, "/perso/../revision/GI03/AI03/a.html")[0], 404)

    def test_perso_progression_separate(self):
        """La progression d'une fiche Perso est rangée à part de celle de Révision."""
        h = {"X-Hub": "1", "Content-Type": "application/json"}
        self.assertEqual(self.req(self.fport, "/api/progression/perso/GI03/AI03/a", "PUT",
                                  b'{"perso-cle": "1"}', h)[0], 200)
        self.assertIn(b"perso-cle", self.req(self.fport, "/perso/GI03/AI03/a.html")[1])
        self.assertNotIn(b"perso-cle", self.req(self.fport, "/GI03/AI03/a.html")[1])
        self.assertEqual(self.req(self.fport, "/api/progression/perso/GI03/AI03/absente", "PUT",
                                  b"{}", h)[0], 404)

    def test_edit_and_catalogue_http(self):
        """Le crayon passe par le Hub (pas par l'adresse des fiches), avec X-Hub."""
        body = json.dumps({"op": "nouveau-groupe", "categorie": "GI03", "nom": "Nouvelle UE"}).encode()
        self.assertEqual(self.req(self.hport, "/api/espace/revision", "POST", body)[0], 403)        # sans X-Hub
        h = {"X-Hub": "1", "Content-Type": "application/json"}
        code, res = self.req(self.hport, "/api/espace/revision", "POST", body, h)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(res)["groupe"], "NOUVELLE-UE")
        self.assertEqual(self.req(self.hport, "/api/espace/revision", "POST", b'{"op": "x"}', h)[0], 400)
        self.assertIn(self.req(self.fport, "/api/espace/revision", "POST", body, h)[0], (404, 501))  # pas par les fiches
        self.assertEqual(self.req(self.hport, "/api/catalogue")[0], 200)

    def test_hub_does_not_serve_fiches(self):
        """Les fiches (code écrit par Claude) ne passent jamais par l'adresse du Hub."""
        self.assertEqual(self.req(self.hport, "/GI03/AI03/a.html")[0], 404)


if __name__ == "__main__":
    unittest.main()
