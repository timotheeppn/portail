/* =====================================================================
 * app.js — COMPORTEMENT DU HUB
 * ---------------------------------------------------------------------
 * Sommaire :
 *   1. Données : chargement / sauvegarde (navigateur + serveur local)
 *   2. Petits outils pour créer des éléments HTML
 *   3. Affichage des sections et des sites (render)
 *   4. Fenêtre « site » (ajouter / modifier)
 *   5. Fenêtre « section » (ajouter / modifier / déplacer / supprimer)
 *   6. Mode édition, export, import, réinitialisation
 *   7. Thème jour / nuit
 *   8. Recherche
 *  10. Glisser un lien sur une section pour l'ajouter
 *  11. Onglets Révision et Perso : fiches par semestre et UV, lecteur plein écran
 *
 * Règle de sécurité suivie partout : on n'insère JAMAIS du texte venant
 * de l'utilisateur avec innerHTML, toujours avec textContent. Ça empêche
 * qu'un nom de site du genre "<script>…" soit exécuté.
 * ===================================================================== */
"use strict";

const U = HubUtils;              // fonctions de utils.js
const STORAGE_KEY = "hub-data-v1";
const THEME_KEY = "hub-theme";
let view = "sites";              // onglet affiché : "sites", "revision" ou "perso" (voir §11)

/* ---------- 1. Données ------------------------------------------------ */

/** Lit les données enregistrées, ou renvoie la liste par défaut (sites.js). */
function load() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) return U.validateData(JSON.parse(raw));
  } catch (e) {
    console.warn("Données enregistrées illisibles, retour à la liste par défaut.", e);
  }
  return structuredClone(HUB_DEFAULT);
}

/**
 * true quand la page est servie par le serveur local (hub_server.py).
 * Dans ce cas, les données sont AUSSI enregistrées dans data/hub-data.json :
 * elles sont alors partagées entre Brave et Firefox.
 */
let serverMode = false;

/**
 * Demande les données au serveur (sur ce PC ou sur ton serveur). Renvoie null
 * s'il n'y en a pas : page ouverte en file://, ou site public sans serveur.
 */
async function loadFromServer() {
  try {
    const r = await fetch("/api/data", { cache: "no-store" });
    if (!r.ok) return null;
    serverMode = true;
    const d = await r.json();
    return d ? U.validateData(d) : null;
  } catch (e) {
    return null; // page ouverte sans serveur (file://) : pas grave
  }
}

/**
 * Enregistre les données : dans le navigateur, et sur le serveur s'il est là.
 * Renvoie une promesse : true si c'est bien enregistré (voir bouton Enregistrer).
 */
function save() {
  let ok = true;
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(data)); }
  catch (e) {
    ok = false;
    if (!serverMode) alert("Impossible d'enregistrer dans ce navigateur. Utilise « Exporter » pour garder une copie.");
  }
  if (!serverMode) return Promise.resolve(ok);
  return fetch("/api/data", {
    method: "PUT",
    headers: { "Content-Type": "application/json", "X-Hub": "1" }, // X-Hub : voir hub_server.py
    body: JSON.stringify(data),
  }).then(r => { if (!r.ok) throw new Error(r.status); return true; })
    .catch(() => {
      alert("Le serveur du Hub n'a pas pu enregistrer. Clique sur « Exporter » pour garder une copie de tes changements.");
      return false;
    });
}

/** Les données affichées : une liste de sections { title, color, items }. */
let data = load();

/* ---------- 2. Petits outils DOM -------------------------------------- */

const $ = sel => document.querySelector(sel);

/** Crée un élément : el("div", "classe", "texte"). Le texte est sûr (textContent). */
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

/** Bouton texte avec une étiquette pour les lecteurs d'écran. */
function button(cls, text, label, onClick) {
  const b = el("button", cls, text);
  b.type = "button";
  b.title = label;
  b.setAttribute("aria-label", label);
  b.dataset.focus = label;
  b.addEventListener("click", onClick);
  return b;
}

/**
 * Icône d'un site : d'abord la première lettre du nom, puis on essaie de
 * charger le vrai logo. Si un logo arrive, il remplace la lettre.
 *
 * Ordre des essais :
 *  1. le service de logos de Google, pour chaque domaine de iconDomains()
 *     (Google reçoit donc le nom de domaine du site, rien d'autre) ;
 *     quand Google ne connaît pas le logo, il renvoie un globe générique
 *     de 16 px : on l'ignore (minWidth 17) et on passe au suivant ;
 *  2. le fichier /favicon.ico du site lui-même (accepté quelle que soit
 *     sa taille : s'il n'existe pas, le navigateur renvoie une erreur).
 * Si rien ne marche, la lettre reste.
 */
function siteIcon(site) {
  const box = el("div", "ico", (site.name || "?")[0].toUpperCase());
  box.setAttribute("aria-hidden", "true");
  if (U.isWeb(site.url)) {
    const tries = U.iconDomains(site).map(d => ({
      src: `https://www.google.com/s2/favicons?domain=${encodeURIComponent(d)}&sz=128`, minWidth: 17 }));
    tries.push({ src: new URL("/favicon.ico", site.url).href, minWidth: 1 });
    tryIcon(box, tries);
  }
  return box;
}

/**
 * Essaie les images une par une jusqu'à en trouver une assez grande.
 * (Pas de loading="lazy" ici : une image différée qui n'est pas encore
 * dans la page ne se charge jamais.)
 */
function tryIcon(box, tries) {
  if (!tries.length) return;
  const [first, ...rest] = tries;
  const img = new Image();
  img.alt = "";
  img.referrerPolicy = "no-referrer";
  img.onload = () => {
    if (img.naturalWidth >= first.minWidth) { box.textContent = ""; box.classList.add("img"); box.append(img); }
    else tryIcon(box, rest);
  };
  img.onerror = () => tryIcon(box, rest);
  img.src = first.src;
}

/* ---------- 3. Affichage ---------------------------------------------- */

/**
 * Élément à resélectionner après le prochain affichage (voir openSite).
 * Chaque tuile et bouton porte une clé `data-focus` qui survit au redessin.
 */
let returnFocus = null;

/** Redessine toutes les sections. Appelée après chaque modification. */
function render() {
  const root = $("#sections");
  // Au clavier, on garde sa place : sinon la sélection repart en haut de la page.
  // Fenêtre ouverte : on revient sur l'élément qui l'a ouverte.
  const dlg = document.querySelector("dialog[open]");
  const key = dlg ? returnFocus : document.activeElement?.dataset?.focus;
  root.textContent = "";

  data.forEach((sec, si) => {
    const section = el("section");
    section.style.setProperty("--c", `var(--${sec.color})`);
    if (sec.items.length > 8) section.classList.add("large"); // carte deux fois plus large (style.css §3)

    // Titre de section + boutons d'édition
    const head = el("div", "sechead");
    head.append(el("span", "dot"), el("h2", null, sec.title));
    const tools = el("span", "edit-only");
    tools.append(
      button("secbtn", "✎", `Modifier la section ${sec.title}`, () => openSection(si)),
      button("secbtn", "↑", `Monter la section ${sec.title}`, () => moveSection(si, -1)),
      button("secbtn", "↓", `Descendre la section ${sec.title}`, () => moveSection(si, 1)),
      button("secbtn", "🗑", `Supprimer la section ${sec.title}`, () => deleteSection(si)),
    );
    head.append(tools);
    section.append(head);

    // Grille des sites
    const grid = el("div", "grid");
    sec.items.forEach((site, ii) => grid.append(siteCell(site, sec, si, ii)));

    const add = button("add edit-only", "+ Ajouter un site", `Ajouter un site dans ${sec.title}`, () => openSite(si, -1));
    grid.append(add);
    section.append(grid);
    dropZone(section, si);
    root.append(section);
  });

  filter();
  // Une fenêtre encore ouverte bloque le reste de la page : on attend sa fermeture.
  const refocus = () => key && root.querySelector(`[data-focus="${CSS.escape(key)}"]`)?.focus();
  if (dlg) dlg.addEventListener("close", refocus, { once: true }); else refocus();
}

/** Une tuile de site (lien + bouton supprimer). */
function siteCell(site, sec, si, ii) {
  const cell = el("div", "cell");

  const a = el("a", "tile" + (U.needsCheck(site) ? " todo" : ""));
  a.href = site.url;
  a.dataset.focus = `site ${si} ${ii}`;
  if (site.sub) a.title = site.sub;            // la description, au survol (et lue par .sub)
  if (U.isWeb(site.url)) { a.target = "_blank"; a.rel = "noopener noreferrer"; }

  const txt = el("div", "txt");
  txt.append(el("div", "name", site.name), el("div", "sub", site.sub || U.hostOf(site.url)));
  a.append(siteIcon(site), txt);

  // En mode édition, cliquer sur une tuile ouvre la fenêtre de modification.
  // Sinon, un lien "#" (pas encore d'adresse) ne fait rien.
  a.addEventListener("click", e => {
    if (document.body.classList.contains("editing")) { e.preventDefault(); openSite(si, ii); }
    else if (!U.isWeb(site.url)) e.preventDefault();
  });

  const del = button("del", "×", `Supprimer ${site.name}`, () => {
    if (confirm(`Supprimer « ${site.name} » ?`)) { sec.items.splice(ii, 1); save(); render(); }
  });

  cell.append(a, del);
  return cell;
}

/* ---------- 4. Fenêtre « site » --------------------------------------- */

let siteCtx = null; // { si: index de section, ii: index du site ou -1 si nouveau }

/** `prefill` (facultatif) : { name, url } d'un lien glissé sur la section. */
function openSite(si, ii, prefill) {
  siteCtx = { si, ii };
  returnFocus = document.activeElement?.dataset?.focus;
  const f = $("#siteForm");
  const site = ii >= 0 ? data[si].items[ii] : { name: "", url: "", sub: "", ...prefill };
  $("#siteTitle").textContent = ii >= 0 ? "Modifier le site" : "Ajouter un site";
  $("#siteError").textContent = "";
  f.elements.name.value = site.name;
  f.elements.url.value = site.url === "#" ? "" : site.url;
  f.elements.sub.value = site.sub || "";
  // Liste déroulante des sections
  const select = f.elements.section;
  select.textContent = "";
  data.forEach((sec, i) => { const o = el("option", null, sec.title); o.value = i; select.append(o); });
  select.value = si;
  $("#siteDlg").showModal();
  f.elements.name.focus();
}

// « submit » est déclenché par le bouton Enregistrer ou la touche Entrée.
$("#siteForm").addEventListener("submit", e => {
  const f = e.target;
  const url = U.normalizeUrl(f.elements.url.value);
  if (url === null) {
    e.preventDefault(); // garde la fenêtre ouverte
    $("#siteError").textContent = "Adresse invalide. Exemple : exemple.fr ou https://exemple.fr";
    return;
  }
  const { si, ii } = siteCtx;
  const item = U.keepIcon(data[si].items[ii], { name: f.elements.name.value.trim(), url, sub: f.elements.sub.value.trim() });
  const target = Number(f.elements.section.value);
  if (ii >= 0 && target === si) {
    data[si].items[ii] = item;                // modification sur place
  } else {
    if (ii >= 0) data[si].items.splice(ii, 1); // changement de section
    data[target].items.push(item);
  }
  save(); render();
});

/* ---------- 5. Fenêtre « section » ------------------------------------ */

let secCtx = -1;          // index de la section modifiée, -1 = nouvelle
let secColor = "work";    // couleur choisie dans la fenêtre

function openSection(si) {
  secCtx = si;
  returnFocus = document.activeElement?.dataset?.focus;
  const sec = si >= 0 ? data[si] : { title: "", color: U.COLORS[data.length % U.COLORS.length] };
  $("#secTitle").textContent = si >= 0 ? "Modifier la section" : "Nouvelle section";
  $("#secForm").elements.title.value = sec.title;
  secColor = sec.color;
  drawSwatches();
  $("#secDlg").showModal();
  $("#secForm").elements.title.focus();
}

/** Dessine les pastilles de couleur. */
function drawSwatches() {
  const box = $("#swatches");
  box.textContent = "";
  U.COLORS.forEach(c => {
    const b = el("button", "swatch");
    b.type = "button";
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(c === secColor));
    b.setAttribute("aria-label", U.COLOR_NAMES[c]);
    b.style.setProperty("--c", `var(--${c})`);
    b.addEventListener("click", () => { secColor = c; drawSwatches(); });
    box.append(b);
  });
}

$("#secForm").addEventListener("submit", e => {
  const title = e.target.elements.title.value.trim();
  if (secCtx >= 0) Object.assign(data[secCtx], { title, color: secColor });
  else data.push({ title, color: secColor, items: [] });
  save(); render();
});

function moveSection(si, d) {
  const j = si + d;
  if (j < 0 || j >= data.length) return;
  [data[si], data[j]] = [data[j], data[si]];
  save(); render();
}

function deleteSection(si) {
  const sec = data[si];
  if (confirm(`Supprimer la section « ${sec.title} » et ses ${sec.items.length} site(s) ?`)) {
    data.splice(si, 1); save(); render();
  }
}

// Boutons « Annuler » des deux fenêtres
document.querySelectorAll("[data-close]").forEach(b =>
  b.addEventListener("click", () => b.closest("dialog").close()));

$("#newSection").addEventListener("click", () => openSection(-1));

// Bouton « ? » : aide pour mettre le Portail en page d'accueil, avec
// l'adresse actuelle (ce PC ou le site en ligne) prête à copier.
$("#infoBtn").addEventListener("click", () => {
  document.querySelectorAll("#infoDlg .here").forEach(c => { c.textContent = location.href.split("#")[0]; });
  $("#infoDlg").showModal();
});

/* ---------- 6. Mode édition / export / import / reset ----------------- */

const FOOT_NORMAL = "Clique sur le crayon pour ajouter, modifier ou supprimer des sites et des sections.";
const FOOT_EDIT = "Mode édition : clique sur un site pour le modifier. Re-clique sur le crayon pour terminer.";
$("#foot").textContent = FOOT_NORMAL;

function setEditing(on) {
  document.body.classList.toggle("editing", on);
  $("#editBtn").setAttribute("aria-pressed", String(on));
  const sp = view !== "sites" && SPACES[view];          // onglet de fiches : son propre texte (§11)
  $("#foot").textContent = sp ? (on ? sp.footEdit : sp.foot) : (on ? FOOT_EDIT : FOOT_NORMAL);
}
$("#editBtn").addEventListener("click", () => setEditing(!document.body.classList.contains("editing")));

// Enregistrer : chaque changement est déjà enregistré tout seul ; ce bouton
// enregistre encore une fois, le confirme et quitte le mode édition.
$("#saveBtn").addEventListener("click", () => save().then(ok => {
  if (!ok) return;
  setEditing(false);
  $("#foot").textContent = "✓ Modifications enregistrées.";
}));

// Export : télécharge un fichier hub-sauvegarde.json
$("#exportBtn").addEventListener("click", () => {
  const a = el("a");
  a.download = "hub-sauvegarde.json";
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});

// Import : lit un fichier .json, le vérifie (validateData) puis l'applique
$("#importBtn").addEventListener("click", () => $("#importFile").click());
$("#importFile").addEventListener("change", async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try {
    data = U.validateData(JSON.parse(await file.text()));
    save(); render();
  } catch (err) {
    alert("Fichier invalide : " + err.message);
  }
});

$("#resetBtn").addEventListener("click", () => {
  if (confirm("Revenir à la liste d'origine ? Tes modifications seront perdues (pense à exporter avant).")) {
    data = structuredClone(HUB_DEFAULT); save(); render();
  }
});

/* ---------- 7. Thème ------------------------------------------------
 * Quatre choix, dans le menu du bouton du haut (#themeMenu) :
 *   rose    -> thème de base (rien d'enregistré)
 *   auto    -> comme l'appareil : Lavande le jour, Ambre la nuit
 *   lavande -> clair, accent bleu-lavande (comme Jarvis)
 *   ambre   -> sombre, noir et ambre (comme Jarvis)
 *   rose    -> fond dégradé rose, comme les fonds d'écran Apple
 * Le choix est gardé dans le navigateur et appliqué avant l'affichage
 * par le petit script de index.html. Les couleurs sont dans style.css §2.
 */
const THEMES = ["auto", "lavande", "ambre", "rose"];
const THEME_NAMES = { auto: "automatique", lavande: "Lavande", ambre: "Ambre", rose: "Rose" };
const BAR_COLORS = { lavande: "#f7f7f9", ambre: "#0e0e10", rose: "#fbe3ee" }; // barre d'état du téléphone
const darkQuery = matchMedia("(prefers-color-scheme: dark)");

function currentTheme() {
  return document.documentElement.dataset.theme || "auto";
}

function applyTheme(t) {
  if (!THEMES.includes(t)) t = "auto";
  if (t === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = t;
  try { localStorage.setItem(THEME_KEY, t); } catch (e) {}   // « auto » aussi : sans rien, c'est Rose
  const shown = t === "auto" ? (darkQuery.matches ? "ambre" : "lavande") : t;
  document.querySelector('meta[name="theme-color"]').content = BAR_COLORS[shown];
  document.querySelectorAll(".themeopt").forEach(b => b.setAttribute("aria-checked", String(b.dataset.themeChoice === t)));
  const btn = $("#themeBtn");
  btn.title = `Thème : ${THEME_NAMES[t]} (clic pour changer)`;
  btn.setAttribute("aria-label", btn.title);
}

document.querySelectorAll(".themeopt").forEach(b => b.addEventListener("click", () => {
  applyTheme(b.dataset.themeChoice);
  $("#themeMenu").hidePopover();
}));
darkQuery.addEventListener("change", () => applyTheme(currentTheme())); // automatique : suit l'appareil
applyTheme(currentTheme());

/* ---------- 8. Recherche ---------------------------------------------- */

const search = $("#search");

/**
 * Cache les sites (et les sections vides) qui ne correspondent pas.
 * Les tuiles sont dans le même ordre que `data` (voir render).
 */
function filter() {
  if (view !== "sites") return filterSpace();
  const q = search.value.trim();
  let found = 0;
  document.querySelectorAll("#sections section").forEach((s, si) => {
    const cells = s.querySelectorAll(".cell");
    let shown = 0;
    data[si].items.forEach((site, ii) => {
      const ok = U.matches(site, data[si].title, q);
      cells[ii].classList.toggle("hidden", !ok);
      shown += ok;
    });
    s.classList.toggle("hidden", !!q && !shown);
    found += shown;
  });
  $("#noResult").hidden = !q || found > 0;
}
search.addEventListener("input", filter);

// Entrée = ouvre le premier site visible ; Échap = vide la recherche
search.addEventListener("keydown", e => {
  if (e.key === "Enter") {
    const panel = view === "sites" ? "#sections" : "#" + view;
    const a = document.querySelector(`${panel} .cell:not(.hidden) a.tile`);
    if (a?.target) window.open(a.href, "_blank", "noopener");
    else if (a) a.click();                       // fiche : s'ouvre dans le lecteur
  } else if (e.key === "Escape") {
    search.value = ""; filter();
  }
});

/* ---------- Démarrage --------------------------------------------------- */
render();                       // affichage immédiat (copie du navigateur)

/** Reprend la version du serveur, si elle existe. */
function syncFromServer() {
  loadFromServer().then(d => { if (d) { data = d; render(); } });
}
syncFromServer();
// Retour sur l'onglet : relit le serveur, sinon un onglet resté ouvert
// écraserait les changements faits entre-temps dans l'autre navigateur.
// Pas pendant qu'une fenêtre d'édition est ouverte (elle vise un site précis).
document.addEventListener("visibilitychange", () => {
  if (serverMode && !document.hidden && !document.querySelector("dialog[open]")) syncFromServer();
});

// Curseur dans la recherche, sauf sur écran tactile (le clavier cacherait la page).
if (matchMedia("(pointer: fine)").matches) search.focus();

/* ---------- 10. Glisser un lien --------------------------------------
 * On attrape un lien (cadenas de la barre d'adresse, lien d'une autre page,
 * favori) et on le lâche sur une section : la fenêtre « Ajouter un site »
 * s'ouvre, déjà remplie. Le site s'ajoute à la fin de la section.
 * Les tuiles du Portail lui-même ne sont pas concernées (dragFromPage).
 */
let dragFromPage = false;
document.addEventListener("dragstart", () => { dragFromPage = true; });
document.addEventListener("dragend", () => { dragFromPage = false; });

/** true si ce qu'on glisse peut être un lien venant d'ailleurs. */
function isLinkDrag(e) {
  const t = e.dataTransfer?.types || [];
  return !dragFromPage && ["text/uri-list", "text/x-moz-url", "text/plain"].some(x => t.includes(x));
}

/** Fait d'une section une zone où lâcher un lien. */
function dropZone(section, si) {
  section.addEventListener("dragover", e => {
    if (!isLinkDrag(e)) return;
    e.preventDefault();               // autorise le lâcher ici
    e.stopPropagation();              // (voir plus bas : ailleurs, c'est interdit)
    e.dataTransfer.dropEffect = "copy";
    section.classList.add("drop");
  });
  section.addEventListener("dragleave", e => {
    if (!section.contains(e.relatedTarget)) section.classList.remove("drop");
  });
  section.addEventListener("drop", e => {
    e.preventDefault();
    e.stopPropagation();
    section.classList.remove("drop");
    if (dragFromPage) return;
    const dt = e.dataTransfer;
    const link = U.linkFromDrop({ moz: dt.getData("text/x-moz-url"), uri: dt.getData("text/uri-list"),
                                  html: dt.getData("text/html"), text: dt.getData("text/plain") });
    if (link) openSite(si, -1, link);
  });
}

// Lien lâché à côté d'une section : sans ça, le navigateur quitterait le Portail
// pour ouvrir le lien. On l'interdit (curseur « interdit »), rien ne se passe.
document.addEventListener("dragover", e => {
  if (!isLinkDrag(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = "none";
});
document.addEventListener("drop", e => { if (!dragFromPage) e.preventDefault(); });

/* ---------- 11. Onglets Révision et Perso -----------------------------
 * Le serveur (hub_server.py) lit data/revision/ et data/perso/, rangés de
 * la même façon : semestres (ou catégories) → UV (ou projets) → fiches.
 * Une fiche est un artefact Claude. Elle est servie par l'AUTRE adresse du
 * serveur et s'ouvre dans un cadre isolé (#ficheFrame) : son code ne peut
 * ni lire ni modifier ta liste de sites. Sa progression est gardée sur le
 * serveur (server/hub-store.js), donc la même sur le PC et l'iPad.
 *
 * L'adresse d'une fiche ouverte finit par #fiche/<chemin> (Révision) ou
 * #perso/<chemin> (Perso) : le bouton retour (ou le geste retour de
 * l'iPad) referme le lecteur, et « Reprendre » rouvre la dernière fiche.
 *
 * Sans serveur (la vitrine), chaque onglet lit sa démo dans hub/demo/ : des
 * fiches d'exemple, et pour Perso des projets factices (scripts/vitrine-perso.py).
 */
const TAB_KEY = "hub-tab";
const SPACES = {
  revision: {
    id: "revision", api: "/api/revision", demo: "demo/revision.json", demoFiches: "demo/fiches", hash: "fiche", last: "hub-derniere-fiche",
    label: "Révision", recherche: "Rechercher une fiche ou une UV", vide: "Aucune fiche trouvée.",
    genre: "Fiche de révision", tout: "Tout le semestre", titreUe: ue => `${ue.id} · ${ue.nom}`, parties: true,
    foot: "Ta progression dans chaque fiche est gardée sur le serveur : tu la retrouves sur le PC et l'iPad.",
    footDemo: "Démo : des fiches d'exemple. Chez toi, ce sont tes fiches, et ta progression est gardée sur ton serveur.",
    footEdit: "Mode édition : clique sur une fiche pour la renommer, la déplacer ou la supprimer. Re-clique sur le crayon pour terminer.",
    tree: null, editable: false,
  },
  perso: {
    id: "perso", api: "/api/perso", demo: "demo/perso.json", demoFiches: "demo/perso", hash: "perso", last: "hub-dernier-perso",
    label: "Perso", recherche: "Rechercher un document ou un projet", vide: "Aucun document trouvé.",
    genre: "Document", tout: "Divers", titreUe: ue => ue.nom, parties: false,  // une seule mosaïque de cartes
    foot: "Tes artefacts Claude, copiés ici et remis à jour quand ils changent sur claude.ai.",
    footDemo: "Démo : des projets factices. Chez toi, ce sont des copies de tes artefacts Claude, remises à jour toutes seules : lis « Comment ça marche ».",
    footEdit: "Mode édition : clique sur un document pour le renommer, le déplacer ou le supprimer. Re-clique sur le crayon pour terminer.",
    tree: null, editable: false,
  },
};
const ORDER = ["sites", "revision", "perso"];
const TAB_ID = { sites: "#tabSites", revision: "#tabRevision", perso: "#tabPerso" };
const HASH = /^#(fiche|perso)\/(.+)$/;
/** Les onglets qui existent (Sites, puis ceux qui ont des fiches). */
const tabs = () => ORDER.filter(v => v === "sites" || SPACES[v].tree);
const spaceOfHash = h => Object.values(SPACES).find(s => s.hash === h);
let openedHere = false;          // lecteur ouvert depuis le Portail (le retour peut faire history.back)
let openSpace = null;            // l'espace de la fiche ouverte

const store = {
  get: k => { try { return localStorage.getItem(k); } catch (e) { return null; } },
  set: k => v => { try { localStorage.setItem(k, v); } catch (e) {} },
};

function setView(v) {
  const before = view;
  view = tabs().includes(v) ? v : "sites";
  document.body.dataset.view = view;
  // Le nouvel onglet arrive du côté où il se trouve.
  if (before !== view) {
    const panel = $(view === "sites" ? "#sections" : "#" + view);
    panel.classList.remove("arrive-droite", "arrive-gauche");
    void panel.offsetWidth;                           // relance l'animation
    panel.classList.add(ORDER.indexOf(view) > ORDER.indexOf(before) ? "arrive-droite" : "arrive-gauche");
  }
  for (const t of ORDER) $(TAB_ID[t]).setAttribute("aria-selected", String(view === t));
  const sp = SPACES[view];
  if (before !== view) setEditing(false);
  search.placeholder = sp ? sp.recherche : "Rechercher un site";
  search.setAttribute("aria-label", sp ? sp.recherche : "Rechercher un site");
  $("#foot").textContent = sp ? sp.foot : FOOT_NORMAL;
  $("#noResult").textContent = sp ? sp.vide : "Aucun site trouvé.";
  store.set(TAB_KEY)(view);
  filter();
}
for (const t of ORDER) $(TAB_ID[t]).addEventListener("click", () => setView(t));

/*
 * Glisser au doigt pour changer d'onglet, comme les pages d'un iPhone :
 * doigt vers la gauche -> l'onglet de droite, vers la droite -> celui de gauche.
 * Pour ne pas se battre avec le navigateur :
 *  - au doigt seulement (à la souris / au pavé tactile, le glissé
 *    horizontal sert déjà à « page précédente ») ;
 *  - jamais depuis les bords : c'est le geste « retour » de Safari ;
 *  - un vrai glissé horizontal (70 px, bien plus qu'en vertical), sinon
 *    c'est un défilement ;
 *  - pas dans une fiche ouverte, une fenêtre ou un champ.
 * style.css : touch-action: pan-y laisse le navigateur faire défiler en
 * vertical et nous laisse le glissé horizontal ; overscroll-behavior-x
 * empêche Chrome Android de lancer son propre retour arrière.
 */
const SWIPE = { edge: 28, min: 70, ratio: 1.8, maxMs: 700 };
let swipe = null;
document.addEventListener("pointerdown", e => {
  swipe = null;
  if (e.pointerType !== "touch" || !e.isPrimary || tabs().length < 2 || !viewer.hidden) return;
  if (e.clientX < SWIPE.edge || e.clientX > innerWidth - SWIPE.edge) return;
  if (document.querySelector("dialog[open], #themeMenu:popover-open") || e.target.closest("input, select, textarea")) return;
  swipe = { x: e.clientX, y: e.clientY, t: e.timeStamp };
}, { passive: true });
document.addEventListener("pointercancel", () => { swipe = null; });
document.addEventListener("pointerup", e => {
  if (!swipe || e.pointerType !== "touch") return;
  const dx = e.clientX - swipe.x, dy = e.clientY - swipe.y, dt = e.timeStamp - swipe.t;
  swipe = null;
  if (Math.abs(dx) < SWIPE.min || Math.abs(dx) < SWIPE.ratio * Math.abs(dy) || dt > SWIPE.maxMs) return;
  const next = U.nextTab(tabs(), view, dx < 0 ? 1 : -1);
  if (next !== view) { setView(next); window.scrollTo({ top: 0 }); }
});

/*
 * Même geste au pavé tactile : glisser à deux doigts vers la gauche ->
 * l'onglet de droite, vers la droite -> celui de gauche. C'est aussi le
 * geste « page précédente / suivante » du navigateur : sur le Hub, on le
 * garde pour nous (preventDefault ici, overscroll-behavior-x dans style.css).
 *  - seulement un glissé nettement horizontal : le défilement vertical
 *    reste normal ;
 *  - il faut cumuler 120 px, puis 0,9 s de pause absorbe l'élan du pavé
 *    tactile (sinon un seul geste ferait plusieurs bascules) ;
 *  - pas dans une fiche ouverte ni une fenêtre ; Ctrl + molette (zoom) ignoré.
 */
const WHEEL = { seuil: 120, ratio: 1.5, pause: 900, oubli: 250 };
let wheelX = 0, wheelLast = 0, wheelLock = 0;
addEventListener("wheel", e => {
  if (tabs().length < 2 || !viewer.hidden || e.ctrlKey || document.querySelector("dialog[open]")) return;
  if (Math.abs(e.deltaX) <= WHEEL.ratio * Math.abs(e.deltaY)) return;   // défilement vertical
  e.preventDefault();                                                   // pas de « page précédente »
  if (e.timeStamp < wheelLock) return;                                  // élan du geste précédent
  if (e.timeStamp - wheelLast > WHEEL.oubli) wheelX = 0;                // nouveau geste
  wheelLast = e.timeStamp;
  wheelX += e.deltaMode === 1 ? e.deltaX * 16 : e.deltaX;               // lignes -> pixels
  if (Math.abs(wheelX) < WHEEL.seuil) return;
  const next = U.nextTab(tabs(), view, wheelX > 0 ? 1 : -1);
  wheelX = 0;
  wheelLock = e.timeStamp + WHEEL.pause;
  if (next !== view) setView(next);
}, { passive: false });

/** Toutes les fiches d'un espace, avec leur UV (null pour une fiche de tout le semestre). */
function allFiches(sp) {
  return sp.tree.semestres.flatMap(s => [...s.fiches.map(f => ({ f, ue: null })),
                                         ...s.ues.flatMap(ue => ue.fiches.map(f => ({ f, ue })))]);
}

/**
 * Tuile d'une fiche : un lien vers #fiche/<chemin> (ou #perso/…), ouvert
 * dans le lecteur. Sous le titre : l'UV (dans « Reprendre ») ou le début
 * du résumé (ailleurs, l'UV est déjà dans le titre de la section), précédé
 * de la date de mise à jour pour une copie d'artefact.
 */
function ficheCell(sp, f, ue, showUe) {
  const cell = el("div", "cell");
  cell.dataset.q = U.ficheText(f, ue);
  const a = el("a", "tile");
  a.href = `#${sp.hash}/${f.chemin}`;
  a.dataset.focus = "fiche " + f.chemin;
  if (f.resume) a.title = f.resume;
  const txt = el("div", "txt");
  const sub = showUe ? (ue ? sp.titreUe(ue) : sp.tout)
    : [f.maj && `Mis à jour le ${U.dateFr(f.maj)}`, f.resume || (!f.maj && sp.genre)].filter(Boolean).join(" · ");
  txt.append(el("div", "name", f.titre), el("div", "sub", sub));
  const ico = el("div", "ico", ue ? ue.id.replace(/[^A-Za-z0-9]/g, "").slice(0, 4) : "★");
  ico.setAttribute("aria-hidden", "true");
  a.append(ico, txt);
  a.addEventListener("click", e => {
    if (editingSpace()) { e.preventDefault(); openItem(sp, { kind: "fiche", f }); }
    else openedHere = true;
  });
  cell.append(a);
  return cell;
}

/** Tuile d'un artefact ajouté avec le crayon, pas encore copié : il s'ouvre sur claude.ai. */
function attenteCell(sp, a, groupe) {
  const cell = lienCell({ titre: a.titre, url: a.url }, null, sp, groupe, true);
  cell.querySelector(".sub").textContent = "Copie à venir · claude.ai ↗";
  cell.querySelector(".ico").textContent = "…";
  cell.classList.add("attente");
  return cell;
}

/** Tuile d'un lien (ex. artefact Docs ou Design, qui s'ouvre sur claude.ai). */
function lienCell(l, ue, sp, groupe, attente) {
  const cell = el("div", "cell");
  cell.dataset.q = U.ficheText({ titre: l.titre, resume: U.hostOf(l.url) }, ue);
  const a = el("a", "tile");
  a.href = l.url;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  const txt = el("div", "txt");
  txt.append(el("div", "name", l.titre), el("div", "sub", `${U.hostOf(l.url)} ↗`));
  const ico = el("div", "ico", "↗");
  ico.setAttribute("aria-hidden", "true");
  a.append(ico, txt);
  a.addEventListener("click", e => {
    if (sp && editingSpace()) { e.preventDefault(); openItem(sp, { kind: attente ? "attente" : "lien", l, groupe }); }
  });
  cell.append(a);
  return cell;
}

/** Une section de l'onglet (même allure que les sections de sites). */
function revSection(title, color, cells) {
  const section = el("section");
  section.style.setProperty("--c", `var(--${color})`);
  const head = el("div", "sechead");
  head.append(el("span", "dot"), el("h2", null, title));
  const grid = el("div", "grid");
  grid.append(...cells);
  section.append(head, grid);
  return section;
}

function renderSpace(sp) {
  const root = $("#" + sp.id);
  root.textContent = "";
  // « Reprendre » : la dernière fiche ouverte, en tête.
  const last = allFiches(sp).find(x => x.f.chemin === store.get(sp.last));
  if (last) {
    const s = revSection("Reprendre", "tools", [ficheCell(sp, last.f, last.ue, true)]);
    s.classList.add("resume");
    root.append(s);
  }
  // Révision : un titre par semestre. Perso : toutes les cartes à la suite,
  // sur toute la largeur, comme les sites (une grosse carte en prend deux).
  if (sp.editable) root.append(spaceBar(sp));
  let n = 0;
  sp.tree.semestres.forEach(sem => {
    if (sp.parties) {
      const t = el("p", "semtitle", sem.nom);
      if (sp.editable) {
        const tools = el("span", "edit-only");
        tools.style.display = "inline-flex";
        tools.append(button("secbtn", "✎", `Renommer ${sem.nom}`, () => openGroup(sp, { categorie: sem.id, nom: sem.nom, seule: true })));
        t.append(" ", tools);
      }
      root.append(t);
      n = 0;
    }
    if (sem.fiches.length) root.append(revSection(sp.parties ? sp.tout : sem.nom, "tools", sem.fiches.map(f => ficheCell(sp, f, null))));
    sem.ues.forEach(ue => {
      const groupe = `${sem.id}/${ue.id}`;
      const cells = [...ue.fiches.map(f => ficheCell(sp, f, ue)), ...ue.liens.map(l => lienCell(l, ue, sp, groupe)),
                     ...ue.attente.map(a => attenteCell(sp, a, groupe))];
      if (!cells.length && !sp.editable) return;
      const s = revSection(sp.titreUe(ue), U.COLORS[n++ % U.COLORS.length], cells);
      if (!cells.length) s.classList.add("edit-only");             // groupe vide : visible seulement en édition
      if (!sp.parties && cells.length > 4) s.classList.add("large");
      if (sp.editable) groupTools(sp, s, sem, ue, groupe);
      root.append(s);
    });
  });
  if (view === sp.id) filterSpace();
}

/** Recherche dans l'onglet de fiches affiché (titre, résumé, UV). */
function filterSpace() {
  const q = search.value.trim().toLowerCase();
  let found = 0;
  document.querySelectorAll(`#${view} section`).forEach(s => {
    let shown = 0;
    s.querySelectorAll(".cell").forEach(c => {
      const ok = !q || c.dataset.q.includes(q);
      c.classList.toggle("hidden", !ok);
      shown += ok;
    });
    s.classList.toggle("hidden", !!q && (!shown || s.classList.contains("resume")));
    found += shown;
  });
  $("#noResult").hidden = !q || found > 0;
}

/* --- Lecteur de fiche --- */
const viewer = $("#viewer");
let frame = $("#ficheFrame");

/**
 * Charge une adresse dans un cadre NEUF. Changer le src d'un cadre déjà
 * affiché ajoute une entrée à l'historique (Safari) : le bouton retour
 * reculerait alors dans le cadre au lieu de refermer le lecteur.
 * Retirer l'ancien cadre arrête aussi la fiche (et envoie sa progression).
 */
function loadFrame(url) {
  const f = frame.cloneNode(false);
  f.setAttribute("sandbox", U.sandboxFor(url, location.origin)); // avant src : vaut pour ce chargement
  f.src = url;
  frame.replaceWith(f);
  frame = f;
}

function openFiche(sp, chemin) {
  const x = allFiches(sp).find(y => y.f.chemin === chemin);
  const url = x && U.ficheUrl(sp.tree.base, x.f.fichier || chemin);   // fichier : fiche déplacée dans la démo
  if (!url) return closeFiche();
  setView(sp.id);
  openSpace = sp;
  if (frame.src !== url) loadFrame(url);
  $("#viewBack").textContent = "← " + sp.label;
  $("#viewTitle").textContent = x.ue && sp.id === "revision" ? `${x.ue.id} · ${x.f.titre}` : x.f.titre;
  $("#viewTab").href = url;
  // Copie d'un artefact : lien vers l'original sur claude.ai, avec sa date
  const src = $("#viewSource");
  src.hidden = !x.f.source;
  if (x.f.source) {
    src.href = x.f.source;
    src.title = "Ouvrir l'original sur claude.ai" + (x.f.maj ? ` (copie du ${U.dateFr(x.f.maj)})` : "");
  }
  viewer.hidden = false;
  document.body.classList.add("viewing");
  store.set(sp.last)(chemin);
  $("#viewBack").focus();
}

function closeFiche() {
  if (viewer.hidden) return;
  viewer.hidden = true;
  document.body.classList.remove("viewing");
  loadFrame("about:blank");      // arrête la fiche (et envoie sa progression)
  const sp = openSpace;
  openSpace = null;
  if (!sp) return;
  renderSpace(sp);               // « Reprendre » à jour
  document.querySelector(`#${sp.id} [data-focus="fiche ${CSS.escape(store.get(sp.last) || "")}"]`)?.focus();
}

/** L'adresse décide : #fiche/<chemin> ou #perso/<chemin> = lecteur ouvert, sinon fermé. */
function onHash() {
  const m = location.hash.match(HASH);
  const sp = m && spaceOfHash(m[1]);
  if (sp?.tree) openFiche(sp, decodeURIComponent(m[2]));
  else closeFiche();
}
window.addEventListener("hashchange", onHash);

function leaveFiche() {
  if (openedHere) { openedHere = false; history.back(); }      // comme le bouton retour
  else { history.replaceState(null, "", location.pathname + location.search); onHash(); }
}
$("#viewBack").addEventListener("click", leaveFiche);
document.addEventListener("keydown", e => { if (e.key === "Escape" && !viewer.hidden) leaveFiche(); });

async function fetchJson(url) {
  try {
    const r = await fetch(url, { cache: "no-store" });
    return r.ok ? await r.json() : null;
  } catch (e) { return null; }
}

/**
 * Charge l'arbre d'un espace : celui du serveur, sinon (site sans serveur,
 * comme la vitrine) la démo de hub/demo/ s'il y en a une. Sans fiche ni
 * lien, l'onglet reste caché.
 */
async function loadSpace(sp) {
  let d = await fetchJson(sp.api), demo = false;
  if (!d && sp.demo) {
    d = await fetchJson(sp.demo);
    if (d) { demo = true; d.fiches = new URL(sp.demoFiches, location.href).href; }
  }
  const t = d && U.validateRevision(d);
  if (!t || !t.base || !t.semestres.some(s => s.fiches.length || s.ues.some(u => u.fiches.length || u.liens.length))) return;
  sp.tree = t;
  sp.editable = true;
  sp.demo = demo;
  if (demo) sp.foot = sp.footDemo;
  $(TAB_ID[sp.id]).hidden = false;
  document.body.classList.add("has-tabs");
  renderSpace(sp);
}

Promise.all(Object.values(SPACES).map(loadSpace)).then(() => {
  if (tabs().length < 2) return;
  const m = location.hash.match(HASH);
  setView(m && spaceOfHash(m[1])?.tree ? spaceOfHash(m[1]).id : store.get(TAB_KEY));
  onHash();
});

/* ---------- 12. Crayon des onglets Révision et Perso ------------------
 * Le crayon sert aussi dans ces onglets : ajouter un artefact (copie remise
 * à jour toute seule) ou un lien, renommer, déplacer d'un groupe à l'autre,
 * supprimer (la fiche part dans la corbeille du serveur), créer un groupe
 * ou une catégorie. Tout passe par le serveur (POST /api/espace/<onglet>),
 * qui range les dossiers : le changement se voit sur tous les appareils.
 * La copie d'un nouvel artefact arrive avec la mise à jour suivante
 * (tâche planifiée du PC, scripts/maj-perso.py) : en attendant, sa tuile
 * ouvre l'original sur claude.ai. Dans la démo (vitrine, sans serveur), le
 * crayon marche aussi, dans le navigateur (U.applyEdit), le temps de la visite.
 */
const editingSpace = () => document.body.classList.contains("editing") && view !== "sites" && SPACES[view]?.editable;

async function editSpace(sp, op) {
  if (sp.demo) {                                   // démo : dans le navigateur, le temps de la visite
    const r = U.applyEdit(sp.tree, op);
    if (!r.erreur) renderSpace(sp);
    return r;
  }
  try {
    const r = await fetch(`/api/espace/${sp.id}`, {
      method: "POST", body: JSON.stringify(op),
      headers: { "X-Hub": "1", "Content-Type": "application/json" },
    });
    const res = await r.json().catch(() => ({}));
    if (!r.ok) return { erreur: res.erreur || "Le serveur a refusé ce changement." };
    await reloadSpace(sp);
    return res;
  } catch (e) { return { erreur: "Serveur injoignable : rien n'a changé." }; }
}

async function reloadSpace(sp) {
  const t = U.validateRevision(await fetchJson(sp.api));
  if (t && t.base) { sp.tree = t; renderSpace(sp); }
}

/** Les groupes d'un espace, pour les listes « Groupe » (et les catégories si fiches au niveau du semestre). */
function groupOptions(sp, select, current, withCategories) {
  select.textContent = "";
  sp.tree.semestres.forEach(sem => {
    const g = el("optgroup");
    g.label = sem.nom;
    if (withCategories) g.append(new Option(`${sem.nom} (tout le semestre)`, sem.id));
    sem.ues.forEach(ue => g.append(new Option(sp.titreUe(ue), `${sem.id}/${ue.id}`)));
    select.append(g);
  });
  if (current) select.value = current;
}

/** Barre d'outils en haut de l'onglet, en mode édition. */
function spaceBar(sp) {
  const bar = el("div", "edit-only spacebar");
  bar.append(
    button("btn primary", "+ Ajouter", "Ajouter un artefact ou un lien", () => openAdd(sp, null)),
    button("btn", "+ Nouveau groupe", "Créer un groupe", () => openGroup(sp, null)),
    el("p", null, sp.demo
      ? "Démo : tes changements restent le temps de la visite. Chez toi, ils sont gardés sur ton serveur, et une copie d'artefact arrive à la mise à jour suivante."
      : "Une copie d'artefact arrive à la prochaine mise à jour (toutes les 3 h en journée, quand le PC est allumé)."),
  );
  return bar;
}

/** Boutons d'un groupe : ajouter, renommer, supprimer (s'il est vide). */
function groupTools(sp, section, sem, ue, groupe) {
  const tools = el("span", "edit-only");
  tools.append(
    button("secbtn", "＋", `Ajouter dans ${ue.nom}`, () => openAdd(sp, groupe)),
    button("secbtn", "✎", `Renommer ${ue.nom}`, () => openGroup(sp, { categorie: sem.id, groupe: ue.id, nom: ue.nom })),
    button("secbtn", "🗑", `Supprimer le groupe ${ue.nom}`, async () => {
      if (!confirm(`Supprimer le groupe « ${ue.nom} » ? (il doit être vide)`)) return;
      const r = await editSpace(sp, { op: "supprimer-groupe", categorie: sem.id, groupe: ue.id });
      if (r.erreur) alert(r.erreur === "le groupe n'est pas vide" ? "Ce groupe n'est pas vide : déplace ou supprime d'abord ce qu'il contient." : r.erreur);
    }),
  );
  section.querySelector(".sechead").append(tools);
}

/* --- Fenêtre « élément » : renommer, déplacer, supprimer --- */
let itemCtx = null;

function openItem(sp, item) {
  itemCtx = { sp, item };
  const form = $("#itemForm"), f = item.f;
  const groupe = f ? f.chemin.split("/").slice(0, -1).join("/") : item.groupe;
  $("#itemTitle").textContent = f ? f.titre : (item.l.titre || "Lien");
  $("#itemTitreLabel").hidden = !f;
  $("#itemVersLabel").hidden = item.kind === "attente";
  form.elements.titre.value = f ? f.titre : "";
  groupOptions(sp, form.elements.vers, groupe, !!f && sp.parties);
  $("#itemNote").textContent = item.kind === "attente"
    ? "Cet artefact sera copié à la prochaine mise à jour. Tu peux seulement l'enlever."
    : f?.source ? "Copie d'un artefact : elle reste remise à jour, même renommée ou déplacée." : "";
  $("#itemError").textContent = "";
  $("#itemDlg").showModal();
}

$("#itemForm").addEventListener("submit", async e => {
  e.preventDefault();
  const { sp, item } = itemCtx, form = e.target, f = item.f;
  const vers = form.elements.vers.value;
  const avant = f ? f.chemin.split("/").slice(0, -1).join("/") : item.groupe;
  let r = {};
  if (f && form.elements.titre.value.trim() !== f.titre)
    r = await editSpace(sp, { op: "renommer", chemin: f.chemin, titre: form.elements.titre.value });
  if (!r.erreur && item.kind !== "attente" && vers && vers !== avant)
    r = await editSpace(sp, f ? { op: "deplacer", chemin: f.chemin, vers }
                              : { op: "deplacer", lien: { groupe: item.groupe, url: item.l.url }, vers });
  if (r.erreur) { $("#itemError").textContent = r.erreur; return; }
  $("#itemDlg").close();
});

$("#itemDelete").addEventListener("click", async () => {
  const { sp, item } = itemCtx;
  const nom = item.f ? item.f.titre : item.l.titre;
  if (!confirm(`Supprimer « ${nom} » ?` + (item.f ? " (elle part dans la corbeille du serveur)" : ""))) return;
  const r = await editSpace(sp, item.f ? { op: "supprimer", chemin: item.f.chemin }
    : item.kind === "attente" ? { op: "supprimer", attente: item.l.url }
    : { op: "supprimer", lien: { groupe: item.groupe, url: item.l.url } });
  if (r.erreur) { $("#itemError").textContent = r.erreur; return; }
  $("#itemDlg").close();
});

/* --- Fenêtre « ajouter » --- */
let addCtx = null;

function openAdd(sp, groupe) {
  addCtx = sp;
  const form = $("#addForm");
  form.reset();
  groupOptions(sp, form.elements.vers, groupe, false);
  if (!form.elements.vers.options.length) { alert("Crée d'abord un groupe."); return; }
  $("#addError").textContent = "";
  $("#addDlg").showModal();
  form.elements.url.focus();
}

$("#addForm").addEventListener("submit", async e => {
  e.preventDefault();
  const form = e.target;
  const url = U.normalizeUrl(form.elements.url.value);
  if (!url || url === "#") { $("#addError").textContent = "Adresse invalide."; return; }
  const mode = form.elements.mode.value;
  if (mode === "copie" && !/^https:\/\/claude\.ai\//.test(url)) {
    $("#addError").textContent = "Une copie demande un lien d'artefact claude.ai. Pour un autre site, choisis « Simple lien ».";
    return;
  }
  const r = await editSpace(addCtx, { op: "ajouter", url, mode, titre: form.elements.titre.value, vers: form.elements.vers.value });
  if (r.erreur) { $("#addError").textContent = r.erreur; return; }
  $("#addDlg").close();
});

/* --- Fenêtre « groupe » : créer, renommer (groupe ou catégorie) --- */
let grpCtx = null;

function openGroup(sp, g) {
  grpCtx = { sp, g };
  const form = $("#grpForm"), sel = form.elements.categorie;
  form.reset();
  $("#grpTitle").textContent = g ? (g.seule ? "Renommer la catégorie" : "Renommer le groupe") : "Nouveau groupe";
  form.elements.nom.value = g ? g.nom : "";
  $("#grpCatLabel").hidden = !!g;
  $("#grpNewLabel").hidden = true;
  sel.textContent = "";
  sp.tree.semestres.forEach(sem => sel.append(new Option(sem.nom, sem.id)));
  sel.append(new Option("+ Nouvelle catégorie…", "__nouvelle"));
  $("#grpError").textContent = "";
  $("#grpDlg").showModal();
  form.elements.nom.focus();
}

$("#grpForm").elements.categorie.addEventListener("change", e => {
  $("#grpNewLabel").hidden = e.target.value !== "__nouvelle";
});

$("#grpForm").addEventListener("submit", async e => {
  e.preventDefault();
  const { sp, g } = grpCtx, form = e.target, nom = form.elements.nom.value.trim();
  let r;
  if (g?.seule) r = await editSpace(sp, { op: "renommer-categorie", categorie: g.categorie, nom });
  else if (g) r = await editSpace(sp, { op: "renommer-groupe", categorie: g.categorie, groupe: g.groupe, nom });
  else {
    let categorie = form.elements.categorie.value;
    if (categorie === "__nouvelle") {
      const c = await editSpace(sp, { op: "nouvelle-categorie", nom: form.elements.nouvelle.value.trim() || "Divers" });
      if (c.erreur) { $("#grpError").textContent = c.erreur; return; }
      categorie = c.categorie;
    }
    r = await editSpace(sp, { op: "nouveau-groupe", categorie, nom });
  }
  if (r.erreur) { $("#grpError").textContent = r.erreur; return; }
  $("#grpDlg").close();
});
