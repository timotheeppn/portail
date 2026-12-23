/* =====================================================================
 * tests/utils.test.js — TESTS AUTOMATIQUES
 * ---------------------------------------------------------------------
 * Lancer depuis le dossier Hub :   node --test tests/
 * Aucun paquet à installer (utilise le testeur intégré à Node).
 * ===================================================================== */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const U = require("../hub/utils.js");

// Charge sites.js (fichier navigateur) dans un bac à sable pour lire HUB_DEFAULT.
function loadDefaults() {
  const ctx = {};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../hub/sites.js"), "utf8"), ctx);
  return ctx.HUB_DEFAULT;
}

test("normalizeUrl : ajoute https:// quand il manque", () => {
  assert.equal(U.normalizeUrl("wikipedia.org"), "https://wikipedia.org");
  assert.equal(U.normalizeUrl("  exemple.fr/page  "), "https://exemple.fr/page");
});

test("normalizeUrl : garde http et https tels quels", () => {
  assert.equal(U.normalizeUrl("http://x.fr"), "http://x.fr");
  assert.equal(U.normalizeUrl("https://x.fr/a?b=1"), "https://x.fr/a?b=1");
});

test("normalizeUrl : vide ou # = lien à confirmer", () => {
  assert.equal(U.normalizeUrl(""), "#");
  assert.equal(U.normalizeUrl("#"), "#");
  assert.equal(U.normalizeUrl(undefined), "#");
});

test("normalizeUrl : refuse les protocoles dangereux", () => {
  for (const bad of ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,<b>x</b>",
                     "file:///etc/passwd", "vbscript:x"]) {
    assert.equal(U.normalizeUrl(bad), null, bad);
  }
});

test("normalizeUrl : refuse le n'importe quoi", () => {
  assert.equal(U.normalizeUrl("pas une url"), null);
  assert.equal(U.normalizeUrl("motseul"), null);
  assert.equal(U.normalizeUrl("https://" + "a".repeat(3000) + ".fr"), null);
});

test("hostOf / isWeb", () => {
  assert.equal(U.hostOf("https://mail.google.com/x"), "mail.google.com");
  assert.equal(U.hostOf("#"), "");
  assert.equal(U.isWeb("https://a.fr"), true);
  assert.equal(U.isWeb("#"), false);
});

test("needsCheck : signale les liens à confirmer", () => {
  assert.equal(U.needsCheck({ url: "#", sub: "" }), true);
  assert.equal(U.needsCheck({ url: "https://a.fr", sub: "Lien à vérifier" }), true);
  assert.equal(U.needsCheck({ url: "https://a.fr", sub: "Musique" }), false);
});

test("matches : recherche dans le nom, la description et la section", () => {
  const s = { name: "Spotify", sub: "Musique" };
  assert.equal(U.matches(s, "Loisirs", "spot"), true);
  assert.equal(U.matches(s, "Loisirs", "MUSIQUE"), true);
  assert.equal(U.matches(s, "Loisirs", "loisirs"), true);
  assert.equal(U.matches(s, "Loisirs", "netflix"), false);
  assert.equal(U.matches(s, "Loisirs", ""), true);
});

test("validateData : refuse ce qui n'est pas une liste", () => {
  assert.throws(() => U.validateData({}));
  assert.throws(() => U.validateData("texte"));
  assert.throws(() => U.validateData(null));
});

test("validateData : nettoie un fichier importé piégé ou abîmé", () => {
  const out = U.validateData([
    { title: "A", color: "inconnue", items: [
      { name: "ok", url: "ok.fr" },
      { name: "piège", url: "javascript:alert(1)" },
      { name: "", url: "https://sans-nom.fr" },
      null,
    ]},
    "pas une section",
    { title: "x".repeat(500), items: "pas une liste" },
  ]);
  assert.equal(out.length, 2);
  assert.equal(out[0].color, "tools");
  assert.deepEqual(out[0].items, [{ name: "ok", url: "https://ok.fr", sub: "" }]);
  assert.equal(out[1].title.length, U.MAX.title);
  assert.deepEqual(out[1].items, []);
});

test("sites.js : la liste par défaut est valide et rien n'est retiré", () => {
  const def = loadDefaults();
  const clean = U.validateData(def);
  assert.equal(clean.length, def.length);
  def.forEach((sec, i) => {
    assert.equal(clean[i].items.length, sec.items.length, `section ${sec.title}`);
    assert.ok(U.COLORS.includes(sec.color), `couleur de ${sec.title}`);
  });
});

test("sites.js : liste publique sans site de streaming non officiel", () => {
  const urls = loadDefaults().flatMap(sec => sec.items.map(s => s.url)).join(" ");
  for (const bad of ["streamz", "streamguin", "senpaistream", "anime-sama", "chillenzie"]) assert.doesNotMatch(urls, new RegExp(bad, "i"), bad);
});

test("sites.js : pas de doublon d'adresse", () => {
  const urls = loadDefaults().flatMap(s => s.items.map(i => i.url)).filter(u => u !== "#");
  assert.equal(new Set(urls).size, urls.length);
});

test("style.css : chaque couleur autorisée existe", () => {
  const css = fs.readFileSync(path.join(__dirname, "../hub/style.css"), "utf8");
  for (const c of U.COLORS) assert.match(css, new RegExp(`--${c}:`), c);
});

test("app.js : les logos ne sont pas en chargement différé (sinon ils ne se chargent jamais)", () => {
  const app = fs.readFileSync(path.join(__dirname, "../hub/app.js"), "utf8");
  assert.doesNotMatch(app, /\.loading\s*=\s*["']lazy["']/);
});

test("iconDomains : domaine exact, puis domaine principal", () => {
  assert.deepEqual(U.iconDomains({ url: "https://app.todoist.com/app" }), ["app.todoist.com", "todoist.com"]);
  assert.deepEqual(U.iconDomains({ url: "https://www.netflix.com" }), ["netflix.com"]);
  assert.deepEqual(U.iconDomains({ url: "https://exemple.com.co/" }), ["exemple.com.co"]); // pas "com.co"
  assert.deepEqual(U.iconDomains({ url: "https://ent.univ-exemple.fr", icon: "webmail.univ-exemple.fr" }), ["webmail.univ-exemple.fr", "ent.univ-exemple.fr", "univ-exemple.fr"]);
  assert.deepEqual(U.iconDomains({ url: "#" }), []);
});

test("validateData : garde un champ icon valide, retire un icon piégé", () => {
  const out = U.validateData([{ title: "A", color: "work", items: [
    { name: "a", url: "a.fr", icon: "webmail.univ-exemple.fr" },
    { name: "b", url: "b.fr", icon: "x\" onerror=\"alert(1)" },
  ]}]);
  assert.equal(out[0].items[0].icon, "webmail.univ-exemple.fr");
  assert.equal(out[0].items[1].icon, undefined);
});

test("keepIcon : modifier un site garde son logo forcé, sauf s'il change de domaine", () => {
  const old = { name: "ENT", url: "https://ent.univ-exemple.fr", sub: "", icon: "webmail.univ-exemple.fr" };
  assert.equal(U.keepIcon(old, { name: "ENT", url: "https://ent.univ-exemple.fr", sub: "Cours" }).icon, "webmail.univ-exemple.fr");
  assert.equal(U.keepIcon(old, { name: "ENT", url: "https://autre.fr", sub: "" }).icon, undefined);
  assert.equal(U.keepIcon(undefined, { name: "Nouveau", url: "https://a.fr", sub: "" }).icon, undefined);
});

test("COLOR_NAMES : chaque couleur a un nom en français (lecteurs d'écran)", () => {
  for (const c of U.COLORS) assert.ok(U.COLOR_NAMES[c], c);
});

/* ---- Vérifications du code de la page --------------------------------
 * Ces comportements touchent la page (DOM) : Node ne peut pas les jouer.
 * On vérifie que le code qui les assure est bien là ; le reste est dans
 * la checklist manuelle de TESTS.md. */
const read = f => fs.readFileSync(path.join(__dirname, "../hub", f), "utf8");

test("recherche : la page utilise matches() et affiche « Aucun site trouvé »", () => {
  assert.match(read("app.js"), /U\.matches\(/);
  assert.match(read("index.html"), /id="noResult"[^>]*hidden/);
});

test("clavier : après un redessin, la sélection revient sur le même élément", () => {
  assert.match(read("app.js"), /querySelector\(`\[data-focus=/);
});

test("Brave/Firefox : la page relit le serveur au retour sur l'onglet", () => {
  assert.match(read("app.js"), /addEventListener\("visibilitychange"/);
});

test("erreur serveur : le message ne promet plus que les changements sont gardés", () => {
  assert.doesNotMatch(read("app.js"), /gardés dans le navigateur/);
});

test("index.html : titre h1, champs adaptés au téléphone, pas d'autofocus", () => {
  const html = read("index.html");
  assert.match(html, /<h1[^>]*>Portail<\/h1>/);
  assert.match(html, /name="url" inputmode="url" autocomplete="off" spellcheck="false"/);
  assert.doesNotMatch(html, /type="url"/); // refuserait « exemple.fr » sans https://
  assert.match(html, /id="search"[^>]*autocomplete="off"/);
  assert.doesNotMatch(html, /autofocus/);
});

test("style.css : les petits boutons de section font au moins 24 px", () => {
  const m = read("style.css").match(/\.secbtn \{[^}]*min-height: (\d+)px/);
  assert.ok(m && Number(m[1]) >= 24);
});

test("serveur : détecté en lui posant la question, pas d'après l'adresse (Portail sur un serveur)", () => {
  const app = read("app.js");
  assert.doesNotMatch(app, /isLocalHost/);
  assert.equal(U.isLocalHost, undefined);
  assert.match(app, /fetch\("\/api\/data"/);
  assert.match(app, /api: "\/api\/revision"/);
});

/* ---------- Onglet Révision ------------------------------------------ */

const REV = {
  fiches: "https://jarvis.ts.net:8447/",
  semestres: [{
    id: "GI03", nom: "GI03 (automne)",
    fiches: [{ chemin: "GI03/planning", titre: "Planning", resume: "" }],
    ues: [
      { id: "AI03", nom: "Tests", fiches: [{ chemin: "GI03/AI03/a", titre: "Fiche A", resume: "Couverture, McCabe" }], liens: [] },
      { id: "LH16", nom: "Anglais", fiches: [], liens: [{ titre: "Ethics", url: "https://claude.ai/artifact/x" }] },
    ],
  }],
};

test("validateRevision : garde un arbre propre et retire la barre finale de l'adresse", () => {
  const r = U.validateRevision(REV);
  assert.equal(r.base, "https://jarvis.ts.net:8447");
  assert.equal(r.semestres[0].nom, "GI03 (automne)");
  assert.deepEqual(r.semestres[0].fiches, [{ chemin: "GI03/planning", titre: "Planning", resume: "" }]);
  assert.equal(r.semestres[0].ues[1].liens[0].url, "https://claude.ai/artifact/x");
});

test("validateRevision : refuse ou nettoie une réponse piégée", () => {
  assert.equal(U.validateRevision(null), null);
  assert.equal(U.validateRevision({ semestres: "x" }), null);
  const r = U.validateRevision({
    fiches: "javascript:alert(1)",
    semestres: [null, { id: "S", ues: [{ id: "U",
      fiches: [{ chemin: "../../hub-data", titre: "x" }, { chemin: "S/U/ok", titre: "<b>T</b>".repeat(100) }],
      liens: [{ titre: "piège", url: "javascript:alert(1)" }, { titre: "ok", url: "https://claude.ai/a" }] }] }],
  });
  assert.equal(r.base, null);                          // adresse des fiches invalide
  const ue = r.semestres[0].ues[0];
  assert.deepEqual(ue.fiches.map(f => f.chemin), ["S/U/ok"]);
  assert.ok(ue.fiches[0].titre.length <= 120);         // titre coupé
  assert.deepEqual(ue.liens.map(l => l.titre), ["ok"]);
  assert.equal(r.semestres[0].nom, "S");               // nom manquant : l'identifiant
});

test("ficheUrl : adresse d'une fiche, refusée si le chemin est piégé", () => {
  assert.equal(U.ficheUrl("https://h:8447", "GI03/AI03/a"), "https://h:8447/GI03/AI03/a.html");
  assert.equal(U.ficheUrl("https://h:8447", "GI03/planning"), "https://h:8447/GI03/planning.html");
  for (const bad of ["../x", "GI03/../x", "a", "a/b/c/d", "a/b.html", "a//b"]) assert.equal(U.ficheUrl("https://h", bad), null, bad);
  assert.equal(U.ficheUrl(null, "GI03/AI03/a"), null);
});

test("ficheText : la recherche porte sur le titre, le résumé et l'UV", () => {
  const ue = REV.semestres[0].ues[0];
  const t = U.ficheText(ue.fiches[0], ue);
  for (const q of ["fiche a", "mccabe", "ai03", "tests"]) assert.ok(t.includes(q), q);
  assert.ok(U.ficheText({ titre: "Planning", resume: "" }, null).includes("planning"));
});

test("Révision : fiches dans un cadre isolé, jamais sur l'adresse du Hub", () => {
  const html = read("index.html");
  // Par défaut le plus strict ; app.js ajoute allow-same-origin seulement pour une fiche d'une autre adresse (U.sandboxFor).
  assert.match(html, /<iframe[^>]*id="ficheFrame"[^>]*sandbox="allow-scripts allow-popups/);
  assert.doesNotMatch(html, /id="ficheFrame"[^>]*allow-same-origin/);
  assert.doesNotMatch(html, /sandbox="[^"]*allow-top-navigation/);
  assert.match(read("app.js"), /U\.ficheUrl\(sp\.tree\.base,/);
});

test("app.js : `view` est déclarée avant le premier affichage (sinon la page plante au démarrage)", () => {
  const app = read("app.js");
  assert.ok(app.indexOf("let view =") < app.indexOf("\nrender();"));
});

test("glisser entre onglets : au doigt seulement, jamais depuis les bords (geste retour du navigateur)", () => {
  const app = read("app.js"), css = read("style.css");
  assert.match(app, /e\.pointerType !== "touch"/);
  assert.match(app, /e\.clientX < SWIPE\.edge \|\| e\.clientX > innerWidth - SWIPE\.edge/);
  assert.match(app, /!viewer\.hidden/);                       // pas dans une fiche ouverte
  assert.match(css, /overscroll-behavior-x: none/);
  assert.match(css, /touch-action: pan-y pinch-zoom/);        // le zoom reste possible
});

test("pavé tactile : glissé horizontal à deux doigts, seuil, pause contre l'élan, pas dans une fiche", () => {
  const app = read("app.js");
  assert.match(app, /addEventListener\("wheel", e => \{\s*if \(tabs\(\)\.length < 2 \|\| !viewer\.hidden \|\| e\.ctrlKey/);
  assert.match(app, /Math\.abs\(e\.deltaX\) <= WHEEL\.ratio \* Math\.abs\(e\.deltaY\)\) return/); // vertical : rien
  assert.match(app, /\{ passive: false \}/);                // sinon preventDefault est ignoré
  assert.match(app, /wheelLock = e\.timeStamp \+ WHEEL\.pause/);
});

test("rangement : sections en cartes alignées, grosses sections sur deux cartes", () => {
  const css = read("style.css");
  assert.match(css, /#sections, \.espace \{ display: grid;[^}]*grid-auto-flow: row dense/);
  assert.match(css, /section\.large \{ grid-column: span 2; \}/);
  assert.match(read("app.js"), /sec\.items\.length > 8\) section\.classList\.add\("large"\)/);
});

test("thèmes : automatique, Lavande, Ambre et Rose, appliqués avant l'affichage", () => {
  const css = read("style.css"), html = read("index.html");
  for (const t of ["ambre", "rose"]) assert.match(css, new RegExp(`:root\\[data-theme="${t}"\\]`));
  assert.match(css, /prefers-color-scheme: dark\)[^@]*:root:not\(\[data-theme\]\)/);
  for (const t of ["auto", "lavande", "ambre", "rose"]) assert.match(html, new RegExp(`data-theme-choice="${t}"`));
  assert.ok(html.indexOf('localStorage.getItem("hub-theme")') < html.indexOf("<body>"));
  assert.match(css, /prefers-reduced-motion: reduce\)[^}]*animation: none/);
});

test("thème de base : Rose quand rien n'est enregistré, « auto » reste possible", () => {
  assert.match(read("index.html"), /localStorage\.getItem\("hub-theme"\) \|\| "rose"/);
  assert.match(read("app.js"), /localStorage\.setItem\(THEME_KEY, t\)/);     // « auto » est enregistré aussi
  assert.doesNotMatch(read("app.js"), /removeItem\(THEME_KEY\)/);
});

test("sandboxFor : même adresse que le Portail -> pas de allow-same-origin (la fiche ne peut pas sortir du cadre)", () => {
  const page = "https://portail.exemple";
  assert.doesNotMatch(U.sandboxFor("https://portail.exemple/demo/fiches/A/b.html", page), /allow-same-origin/);
  assert.match(U.sandboxFor("https://portail.exemple:8447/A/b.html", page), /allow-same-origin/); // autre port = autre origine
  assert.doesNotMatch(U.sandboxFor("pas une adresse", page), /allow-same-origin/);
  assert.match(U.sandboxFor("https://x/a.html", page), /^allow-scripts/);
  assert.match(read("app.js"), /f\.setAttribute\("sandbox", U\.sandboxFor\(url, location\.origin\)\);[^\n]*\n\s*f\.src = url;/); // sandbox avant src
  assert.doesNotMatch(read("app.js"), /\bframe\.src = /);    // cadre neuf : pas d'entrée d'historique (retour sous Safari)
});

test("mode démo : sans serveur, l'onglet Révision lit demo/revision.json", () => {
  const app = read("app.js");
  assert.match(app, /api: "\/api\/revision", demo: "demo\/revision\.json"/);
  assert.match(app, /let d = await fetchJson\(sp\.api\)[^\n]*\n\s*if \(!d && sp\.demo\)/); // le serveur d'abord
});

/* ---------- Onglet Perso ---------------------------------------------- */

test("Perso dans la vitrine : seulement la démo factice de hub/demo, jamais data/perso", () => {
  const app = read("app.js");
  assert.match(app, /api: "\/api\/perso", demo: "demo\/perso\.json", demoFiches: "demo\/perso"/);
  for (const f of ["vitrine-demo.py", "vitrine-perso.py"]) {
    const t = fs.readFileSync(path.join(__dirname, "../scripts", f), "utf8");
    assert.doesNotMatch(t, /data"\s*\/\s*"perso|data\/perso|PERSO_DIR/, f);           // le vrai Perso n'est jamais lu
  }
  const demo = JSON.parse(fs.readFileSync(path.join(__dirname, "../hub/demo/perso.json"), "utf8"));
  const r = U.validateRevision({ ...demo, fiches: "https://exemple/demo/perso" });
  const fiches = r.semestres.flatMap(s => s.ues.flatMap(u => u.fiches));
  assert.ok(fiches.length >= 5);
  for (const f of fiches) {
    assert.ok(f.source && f.maj, f.chemin);                                     // chaque copie montre son original et sa date
    assert.ok(fs.existsSync(path.join(__dirname, "../hub/demo/perso", f.chemin + ".html")), f.chemin);
  }
  assert.ok(r.semestres.some(s => s.ues.some(u => u.attente.length)));       // la mécanique « copie à venir » se voit
  assert.match(fs.readFileSync(path.join(__dirname, "../hub/demo/perso/0-GUIDE/PERSO/comment-ca-marche.html"), "utf8"),
               /source vivante/);
});

test("Perso : 3e onglet et son panneau, cachés tant qu'il n'y a rien", () => {
  const html = read("index.html");
  assert.match(html, /id="tabPerso"[^>]*aria-controls="perso"[^>]*hidden/);
  assert.match(html, /id="tabRevision"[^>]*hidden/);
  assert.match(html, /<div id="perso" class="espace" role="tabpanel"/);
});

test("nextTab : le geste mène à l'onglet voisin, rien au bout", () => {
  const all = ["sites", "revision", "perso"];
  assert.equal(U.nextTab(all, "sites", 1), "revision");
  assert.equal(U.nextTab(all, "revision", 1), "perso");
  assert.equal(U.nextTab(all, "perso", 1), "perso");
  assert.equal(U.nextTab(all, "perso", -1), "revision");
  assert.equal(U.nextTab(all, "sites", -1), "sites");
  assert.equal(U.nextTab(["sites", "perso"], "sites", 1), "perso");      // pas de Révision : on saute
  assert.equal(U.nextTab(["sites"], "perso", 1), "sites");               // onglet disparu
});

test("validateRevision : garde l'original (https) et la date d'une copie, rejette le reste", () => {
  const f = c => U.validateRevision({ fiches: "https://h", semestres: [{ id: "S", fiches: [{ chemin: "S/a", titre: "a", ...c }] }] })
    .semestres[0].fiches[0];
  const ok = f({ source: "https://claude.ai/artifact/x", maj: "2026-12-19" });
  assert.equal(ok.source, "https://claude.ai/artifact/x");
  assert.equal(ok.maj, "2026-12-19");
  const bad = f({ source: "javascript:alert(1)", maj: "<b>" });
  assert.equal(bad.source, undefined);
  assert.equal(bad.maj, undefined);
  assert.equal(f({ source: "http://claude.ai/x" }).source, undefined);   // https seulement
  assert.equal(U.dateFr("2026-12-19"), "19/12/2026");
});

test("code copiable : aucun nom de machine ni chemin perso dans le code publié", () => {
  const files = ["hub/app.js", "hub/utils.js", "hub/index.html", "hub/style.css", "hub/sites.js",
                 "server/hub_server.py", "server/hub-store.js", "scripts/hub-launch.sh", "scripts/installer.sh",
                 "scripts/portail.desktop", "scripts/portail-serveur.desktop", "scripts/revision-import.sh", "docs/design.md",
                 "scripts/vitrine-perso.py", "hub/demo/perso.json"];
  for (const f of files) {
    const t = fs.readFileSync(path.join(__dirname, "..", f), "utf8");
    assert.doesNotMatch(t, /\/home\/[a-z]|tail[0-9a-f]{6}\.ts\.net|@gmail\.com|utc\.fr/i, f); // chemin perso, nom de tailnet, mail, école
  }
});

test("polices : Geist auto-hébergée (aucun appel réseau)", () => {
  const css = read("style.css");
  assert.match(css, /url\("fonts\/Geist-Variable\.woff2"\)/);
  assert.doesNotMatch(css + read("index.html"), /fonts\.googleapis/);
  assert.ok(fs.existsSync(path.join(__dirname, "../hub/fonts/Geist-Variable.woff2")));
});

test("Révision : onglets et boutons assez grands pour le doigt (44 px)", () => {
  const css = read("style.css");
  assert.match(css, /\.tab \{[^}]*min-height: 44px/);
  assert.match(css, /\.viewbar \.btn \{[^}]*min-height: 44px/);
});

test("bouton Enregistrer : présent, et ne confirme que si l'enregistrement a réussi", () => {
  assert.match(read("index.html"), /id="saveBtn"/);
  assert.match(read("app.js"), /save\(\)\.then\(ok => \{\s*if \(!ok\) return;/);
});

test("aide : bouton « i » et explications pour Firefox, Chrome, Brave et iPhone", () => {
  const html = read("index.html");
  assert.match(html, /id="infoBtn"[^>]*aria-label=/);
  for (const nav of ["Firefox", "Google Chrome", "Brave", "iPhone"]) assert.match(html, new RegExp(`<summary>${nav}`), nav);
});

test("iPhone : l'icône de l'écran d'accueil est un PNG de 180 px", () => {
  assert.match(read("index.html"), /rel="apple-touch-icon" href="apple-touch-icon.png"/);
  const png = fs.readFileSync(path.join(__dirname, "../hub/apple-touch-icon.png"));
  assert.equal(png.toString("latin1", 1, 4), "PNG");
  assert.equal(png.readUInt32BE(16), 180); // largeur
  assert.equal(png.readUInt32BE(20), 180); // hauteur
});

test("lien glissé : adresse et titre lus selon le navigateur", () => {
  // Firefox : adresse puis titre
  assert.deepEqual(U.linkFromDrop({ moz: "https://fr.wikipedia.org/wiki/Lyon\nLyon — Wikipédia" }),
    { url: "https://fr.wikipedia.org/wiki/Lyon", name: "Lyon — Wikipédia" });
  // Liste d'adresses (avec commentaire) : nom tiré du domaine
  assert.deepEqual(U.linkFromDrop({ uri: "# favori\r\nhttps://www.bbc.co.uk/news" }),
    { url: "https://www.bbc.co.uk/news", name: "Bbc" });
  // Lien d'une page : titre = texte du lien, codes HTML remplacés
  assert.deepEqual(U.linkFromDrop({ html: '<a href="https://a.fr/?x=1&amp;y=2"><b>Mon</b> &amp; site</a>' }),
    { url: "https://a.fr/?x=1&y=2", name: "Mon & site" });
  // Le texte du lien est l'adresse elle-même : on préfère le nom du domaine
  assert.equal(U.linkFromDrop({ html: '<a href="https://notion.so">https://notion.so</a>' }).name, "Notion");
});

test("lien glissé : sécurité, seuls http et https sont acceptés", () => {
  assert.equal(U.linkFromDrop({ text: "javascript:alert(1)" }), null);
  assert.equal(U.linkFromDrop({ uri: "file:///etc/passwd" }), null);
  assert.equal(U.linkFromDrop({ html: '<a href="data:text/html,x">x</a>' }), null);
  assert.equal(U.linkFromDrop({ text: "bonjour.txt" }), null); // du texte, pas une adresse
  assert.equal(U.linkFromDrop({}), null);
  assert.ok(U.linkFromDrop({ moz: `https://x.fr\n${"a".repeat(200)}` }).name.length <= U.MAX.name);
});

test("lien glissé : chaque section accepte un lien et ouvre la fenêtre remplie", () => {
  const js = read("app.js");
  assert.match(js, /dropZone\(section, si\)/);
  assert.match(js, /openSite\(si, -1, link\)/);
  assert.match(read("style.css"), /section\.drop \{/);
});

test("Perso : une seule mosaïque de cartes (pas de parties), grosses cartes sur deux colonnes", () => {
  const app = read("app.js"), css = read("style.css");
  assert.match(app, /titreUe: ue => ue\.nom, parties: false/);
  assert.match(app, /if \(sp\.parties\) \{\s*const t = el\("p", "semtitle"/);
  assert.match(css, /#perso \{[^}]*grid-auto-flow: row dense/);
  assert.match(css, /#perso > section\.large \{ grid-column: span 2; \}|#perso > section\.large(, [^{]*)? \{ grid-column: span 2/);
});

/* ---------- Crayon des onglets Révision et Perso ---------------------- */

test("validateRevision : les copies à venir (claude.ai seulement) sont gardées", () => {
  const r = U.validateRevision({ fiches: "https://h", semestres: [{ id: "S", ues: [{ id: "U",
    attente: [{ titre: "Plan", url: "https://claude.ai/artifact/abc" }, { titre: "piège", url: "javascript:alert(1)" },
              { titre: "ailleurs", url: "https://evil.com/x" }] }] }] });
  assert.deepEqual(r.semestres[0].ues[0].attente, [{ titre: "Plan", url: "https://claude.ai/artifact/abc" }]);
  assert.deepEqual(U.validateRevision({ fiches: "https://h", semestres: [{ id: "S", ues: [{ id: "U" }] }] }).semestres[0].ues[0].attente, []);
});

test("crayon des onglets : l'API du serveur, ou dans le navigateur pour la démo", () => {
  const app = read("app.js"), html = read("index.html");
  assert.match(app, /fetch\(`\/api\/espace\/\$\{sp\.id\}`, \{\s*method: "POST"/);
  assert.match(app, /"X-Hub": "1"/);
  assert.match(app, /if \(sp\.demo\) \{[^}]*U\.applyEdit\(sp\.tree, op\)/);   // démo : rien n'est envoyé
  for (const id of ["itemDlg", "addDlg", "grpDlg"]) assert.match(html, new RegExp(`<dialog id="${id}"`), id);
  assert.match(html, /name="mode" value="copie" checked/);
});

/* ---------- applyEdit : le crayon de la démo (sans serveur) ----------- */

const arbre = () => U.validateRevision({ fiches: "https://h.exemple/demo/perso", semestres: [
  { id: "1-PROJETS", nom: "Projets", ues: [
    { id: "RECETTES", nom: "Recettes", fiches: [{ chemin: "1-PROJETS/RECETTES/carte", titre: "Carte" }],
      liens: [{ titre: "Maquette", url: "https://claude.ai/artifacts" }] },
    { id: "CLUB", nom: "Club", fiches: [], attente: [{ titre: "Calendrier", url: "https://claude.ai/artifacts" }] }] }] });

test("applyEdit : groupes et catégories", () => {
  const t = arbre();
  assert.equal(U.applyEdit(t, { op: "nouveau-groupe", categorie: "1-PROJETS", nom: "Mes idées" }).groupe, "MES-IDEES");
  assert.equal(U.applyEdit(t, { op: "nouveau-groupe", categorie: "1-PROJETS", nom: "Mes idées" }).groupe, "MES-IDEES-2");
  assert.equal(U.applyEdit(t, { op: "nouvelle-categorie", nom: "Lectures" }).categorie, "2-LECTURES");
  U.applyEdit(t, { op: "renommer-groupe", categorie: "1-PROJETS", groupe: "CLUB", nom: "Club de course" });
  assert.equal(t.semestres[0].ues[1].nom, "Club de course");
  assert.match(U.applyEdit(t, { op: "supprimer-groupe", categorie: "1-PROJETS", groupe: "CLUB" }).erreur, /pas vide/);
  assert.deepEqual(U.applyEdit(t, { op: "supprimer-groupe", categorie: "1-PROJETS", groupe: "MES-IDEES" }), {});
  assert.ok(!t.semestres[0].ues.some(u => u.id === "MES-IDEES"));
});

test("applyEdit : renommer, déplacer (la page reste trouvable), supprimer", () => {
  const t = arbre();
  U.applyEdit(t, { op: "renommer", chemin: "1-PROJETS/RECETTES/carte", titre: "Ma carte" });
  const r = U.applyEdit(t, { op: "deplacer", chemin: "1-PROJETS/RECETTES/carte", vers: "1-PROJETS/CLUB" });
  assert.equal(r.chemin, "1-PROJETS/CLUB/carte");
  const f = t.semestres[0].ues[1].fiches[0];
  assert.equal(f.titre, "Ma carte");
  assert.equal(U.ficheUrl(t.base, f.fichier || f.chemin), "https://h.exemple/demo/perso/1-PROJETS/RECETTES/carte.html"); // le fichier n'a pas bougé
  U.applyEdit(t, { op: "deplacer", lien: { groupe: "1-PROJETS/RECETTES", url: "https://claude.ai/artifacts" }, vers: "1-PROJETS/CLUB" });
  assert.equal(t.semestres[0].ues[1].liens[0].titre, "Maquette");
  U.applyEdit(t, { op: "supprimer", attente: "https://claude.ai/artifacts" });
  U.applyEdit(t, { op: "supprimer", chemin: "1-PROJETS/CLUB/carte" });
  assert.deepEqual(t.semestres[0].ues[1].fiches, []);
  assert.deepEqual(t.semestres[0].ues[1].attente, []);
  assert.ok(U.applyEdit(t, { op: "deplacer", chemin: "1-PROJETS/CLUB/absente", vers: "1-PROJETS/RECETTES" }).erreur);
});

test("applyEdit : ajouter une copie (claude.ai seulement) ou un lien", () => {
  const t = arbre();
  U.applyEdit(t, { op: "ajouter", url: "https://claude.ai/artifact/abc123", vers: "1-PROJETS/CLUB", mode: "copie", titre: "Plan" });
  assert.deepEqual(t.semestres[0].ues[1].attente.at(-1), { titre: "Plan", url: "https://claude.ai/artifact/abc123" });
  assert.ok(U.applyEdit(t, { op: "ajouter", url: "https://evil.com/x", vers: "1-PROJETS/CLUB", mode: "copie" }).erreur);
  assert.ok(U.applyEdit(t, { op: "ajouter", url: "javascript:alert(1)", vers: "1-PROJETS/CLUB", mode: "lien" }).erreur);
  U.applyEdit(t, { op: "ajouter", url: "https://www.vercel.com/", vers: "1-PROJETS/CLUB", mode: "lien" });
  assert.equal(t.semestres[0].ues[1].liens.at(-1).titre, "vercel.com");
  assert.ok(U.applyEdit(t, { op: "inconnue" }).erreur);
});
