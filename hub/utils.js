/* =====================================================================
 * utils.js — FONCTIONS UTILITAIRES « PURES »
 * ---------------------------------------------------------------------
 * Ces fonctions ne touchent PAS à la page (pas de DOM) : elles prennent
 * des données et renvoient un résultat. C'est ce qui permet de les
 * tester automatiquement avec Node (voir tests/utils.test.js).
 *
 * Dans le navigateur, elles sont accessibles via `HubUtils.xxx`.
 * Dans Node, via `require("../hub/utils.js")`.
 * ===================================================================== */
(function (root) {
  "use strict";

  /** Couleurs de section autorisées (doivent exister dans style.css). */
  const COLORS = ["work", "stream", "proj", "mail", "school", "pro", "tools", "pink", "teal"];

  /** Nom de chaque couleur, lu par les lecteurs d'écran. */
  const COLOR_NAMES = { work: "Vert", stream: "Violet", proj: "Orange", mail: "Rouge", school: "Bleu",
                        pro: "Indigo", tools: "Gris", pink: "Rose", teal: "Turquoise" };

  /** Longueurs max, pour éviter qu'un fichier importé bizarre casse l'affichage. */
  const MAX = { title: 60, name: 60, sub: 80, url: 2000 };

  /**
   * Nettoie une adresse tapée par l'utilisateur.
   *  - "wikipedia.org"       -> "https://wikipedia.org"
   *  - "http://x.fr"         -> "http://x.fr"
   *  - "#"  ou ""            -> "#" (lien pas encore connu)
   *  - "javascript:alert(1)" -> null  (REFUSÉ : sécurité)
   * Seuls http et https sont acceptés.
   * @param {string} input
   * @returns {string|null} l'URL propre, ou null si elle est refusée
   */
  function normalizeUrl(input) {
    let u = String(input ?? "").trim();
    if (u === "" || u === "#") return "#";
    // Pas de protocole ("exemple.fr") -> on ajoute https://
    if (!/^[a-z][a-z0-9+.-]*:/i.test(u)) u = "https://" + u;
    let parsed;
    try { parsed = new URL(u); } catch (e) { return null; }
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
    if (!parsed.hostname.includes(".") && parsed.hostname !== "localhost") return null;
    return u.length > MAX.url ? null : u;
  }

  /** true si l'URL est une vraie adresse web (http/https). */
  function isWeb(url) {
    return /^https?:\/\//i.test(String(url || ""));
  }

  /** Renvoie le nom de domaine d'une URL ("https://a.b.fr/x" -> "a.b.fr"), ou "". */
  function hostOf(url) {
    try { return new URL(url).hostname; } catch (e) { return ""; }
  }

  /** Faux « domaines principaux » à ne pas essayer seuls (com.co, gouv.fr…). */
  const SLD = ["com", "co", "org", "net", "gouv", "gov", "ac", "edu"];

  /**
   * Domaines à essayer, dans l'ordre, pour trouver le logo d'un site.
   *  - site.icon (si précisé dans sites.js) en premier ;
   *  - puis le domaine exact ("app.todoist.com") ;
   *  - puis le domaine principal ("todoist.com"), car Google ne connaît
   *    souvent pas le logo des sous-domaines.
   * @returns {string[]}
   */
  function iconDomains(site) {
    const out = [];
    if (site.icon) out.push(site.icon);
    const host = hostOf(site.url).replace(/^www\./, "");
    if (host) {
      out.push(host);
      const parts = host.split(".");
      if (parts.length > 2 && !SLD.includes(parts[parts.length - 2])) out.push(parts.slice(-2).join("."));
    }
    return [...new Set(out)];
  }

  /** true si le site doit être signalé comme « à confirmer / à vérifier ». */
  function needsCheck(site) {
    return !isWeb(site.url) || /à (confirmer|vérifier)/i.test(site.sub || "");
  }

  /** true si le site correspond au texte recherché (nom, description ou section). */
  function matches(site, sectionTitle, query) {
    const q = String(query || "").trim().toLowerCase();
    if (!q) return true;
    return `${site.name} ${site.sub || ""} ${sectionTitle}`.toLowerCase().includes(q);
  }

  /**
   * Site modifié dans la fenêtre : garde le logo forcé (`icon`) de l'ancienne
   * version tant que le site reste sur le même domaine.
   */
  function keepIcon(old, item) {
    if (old && old.icon && hostOf(old.url) === hostOf(item.url)) item.icon = old.icon;
    return item;
  }

  /** Nom proposé pour une adresse : "https://fr.wikipedia.org/x" -> "Wikipedia". */
  function nameFromUrl(url) {
    const parts = hostOf(url).replace(/^www\./, "").split(".");
    let i = Math.max(parts.length - 2, 0);
    if (i > 0 && SLD.includes(parts[i])) i--;          // "bbc.co.uk" -> "bbc"
    const w = parts[i] || "";
    return w.charAt(0).toUpperCase() + w.slice(1);
  }

  /** Remplace les quelques codes HTML courants ("&amp;" -> "&"). */
  function decodeEntities(s) {
    return s.replace(/&(amp|lt|gt|quot|#39|nbsp);/g, (m, c) =>
      ({ amp: "&", lt: "<", gt: ">", quot: '"', "#39": "'", nbsp: " " })[c]);
  }

  /**
   * Lien glissé sur la page (depuis la barre d'adresse, une autre page, un favori).
   * Reçoit ce que donne le navigateur, format par format :
   *   moz  : "text/x-moz-url" (Firefox)  -> "adresse\ntitre"
   *   uri  : "text/uri-list"             -> une adresse par ligne, "#" = commentaire
   *   html : "text/html"                 -> souvent <a href="…">titre</a>
   *   text : "text/plain"                -> l'adresse seule
   * Renvoie { url, name } ou null si ce n'est pas une adresse web.
   * @param {{moz?: string, uri?: string, html?: string, text?: string}} d
   */
  function linkFromDrop(d) {
    const moz = String(d.moz || "").split(/\r?\n/).map(s => s.trim());
    const uri = String(d.uri || "").split(/\r?\n/).map(s => s.trim()).find(s => s && !s.startsWith("#"));
    const html = String(d.html || "");
    const raw = [moz[0], uri, html.match(/href\s*=\s*["']([^"']+)["']/i)?.[1], String(d.text || "").trim()]
      .find(u => isWeb(u));
    if (!raw) return null;                       // seuls http et https sont acceptés
    const url = normalizeUrl(decodeEntities(raw));
    if (!url || url === "#") return null;
    // Titre : celui de Firefox, sinon le texte du lien, sinon le nom du domaine.
    const fromHtml = decodeEntities((html.match(/<a\b[^>]*>([\s\S]*?)<\/a>/i)?.[1] || "").replace(/<[^>]*>/g, ""));
    let name = [moz[1], fromHtml].map(s => clip(String(s || "").replace(/\s+/g, " "), MAX.name))
      .find(s => s && !isWeb(s));
    return { url, name: name || nameFromUrl(url) };
  }

  /** Coupe une chaîne à `n` caractères (et la convertit en texte). */
  function clip(s, n) {
    return String(s ?? "").trim().slice(0, n);
  }

  /**
   * Vérifie et nettoie des données (venant du localStorage ou d'un fichier
   * importé). Tout ce qui est invalide est corrigé ou retiré :
   *  - URL dangereuse (javascript:, data:, …) -> le site est retiré
   *  - couleur inconnue -> "tools"
   *  - textes trop longs -> coupés
   * @param {any} data
   * @returns {Array} des sections propres
   * @throws {Error} si ce n'est pas du tout le bon format
   */
  function validateData(data) {
    if (!Array.isArray(data)) throw new Error("Le fichier doit contenir une liste de sections.");
    return data
      .filter(sec => sec && typeof sec === "object")
      .map(sec => ({
        title: clip(sec.title, MAX.title) || "Sans titre",
        color: COLORS.includes(sec.color) ? sec.color : "tools",
        items: (Array.isArray(sec.items) ? sec.items : [])
          .filter(s => s && typeof s === "object")
          .map(s => {
            const item = { name: clip(s.name, MAX.name), url: normalizeUrl(s.url), sub: clip(s.sub, MAX.sub) };
            // Domaine du logo (facultatif) : uniquement lettres, chiffres, points, tirets
            if (typeof s.icon === "string" && /^[a-z0-9.-]{3,100}$/i.test(s.icon)) item.icon = s.icon.toLowerCase();
            return item;
          })
          .filter(s => s.name && s.url !== null),
      }));
  }

  /* ---------- Onglet Révision ---------------------------------------- */

  /** Chemin d'une fiche : « semestre/fiche » ou « semestre/UE/fiche ». */
  const CHEMIN = /^[A-Za-z0-9][A-Za-z0-9_-]*(\/[A-Za-z0-9][A-Za-z0-9_-]*){1,2}$/;

  /**
   * Vérifie la réponse de /api/revision (même règle que validateData :
   * tout ce qui est chargé est nettoyé). Renvoie null si ce n'est pas le bon format.
   * Résultat : { base, semestres: [{ id, nom, fiches, ues: [{ id, nom, fiches, liens }] }] }
   * `base` = adresse du serveur des fiches, ou null si elle est invalide.
   */
  function validateRevision(d) {
    if (!d || typeof d !== "object" || !Array.isArray(d.semestres)) return null;
    const list = a => (Array.isArray(a) ? a : []).filter(x => x && typeof x === "object");
    const named = x => typeof x.id === "string" && x.id;
    const fiches = a => list(a).filter(f => typeof f.chemin === "string" && CHEMIN.test(f.chemin))
      .map(f => {
        const o = { chemin: f.chemin, titre: clip(f.titre, 120) || f.chemin, resume: clip(f.resume, 400) };
        // Copie d'un artefact : son original (https seulement) et sa date de mise à jour
        if (typeof f.source === "string" && /^https:\/\//i.test(f.source) && isWeb(f.source)) o.source = f.source.trim();
        if (typeof f.maj === "string" && /^\d{4}-\d{2}-\d{2}$/.test(f.maj)) o.maj = f.maj;
        return o;
      });
    const liens = a => list(a).map(l => ({ titre: clip(l.titre, 120), url: isWeb(l.url) ? normalizeUrl(l.url) : null }))
      .filter(l => l.url && l.url !== "#").map(l => ({ titre: l.titre || hostOf(l.url), url: l.url }));
    const base = isWeb(d.fiches) && normalizeUrl(d.fiches) ? String(d.fiches).trim().replace(/\/+$/, "") : null;
    return {
      base,
      semestres: list(d.semestres).filter(named).map(s => ({
        id: clip(s.id, 40), nom: clip(s.nom, 80) || clip(s.id, 40), fiches: fiches(s.fiches),
        ues: list(s.ues).filter(named).map(u => ({
          id: clip(u.id, 40), nom: clip(u.nom, 80) || clip(u.id, 40), fiches: fiches(u.fiches), liens: liens(u.liens),
          // Ajoutés avec le crayon, pas encore copiés : seulement des artefacts claude.ai
          attente: list(u.attente).filter(a => /^https:\/\/claude\.ai\//.test(String(a.url)))
            .map(a => ({ titre: clip(a.titre, 120) || "Artefact", url: String(a.url) })),
        })),
      })),
    };
  }

  /** Onglet voisin dans le sens du geste (+1 : vers la droite), sans dépasser les bords. */
  function nextTab(list, current, dir) {
    const i = list.indexOf(current);
    if (i < 0) return list[0];
    return list[Math.max(0, Math.min(list.length - 1, i + dir))];
  }

  /** « 2026-12-19 » -> « 19/12/2026 ». */
  function dateFr(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso));
    return m ? `${m[3]}/${m[2]}/${m[1]}` : "";
  }

  /** Adresse d'une fiche sur le serveur des fiches, ou null si le chemin est piégé. */
  function ficheUrl(base, chemin) {
    return base && CHEMIN.test(String(chemin)) ? `${base}/${chemin}.html` : null;
  }

  /** Texte où chercher une fiche (en minuscules) : titre, résumé, code et nom de l'UE. */
  function ficheText(f, ue) {
    return `${f.titre} ${f.resume || ""} ${ue ? `${ue.id} ${ue.nom}` : ""}`.toLowerCase();
  }

  /**
   * Permissions du cadre isolé d'une fiche (attribut sandbox).
   * Fiche servie par une AUTRE adresse que le Portail (serveur, 2e port) :
   * « allow-same-origin » lui laisse son propre stockage, sans accès au
   * Portail. Fiche servie par la MÊME adresse (démo sans serveur) : on le
   * retire, sinon son code pourrait sortir du cadre et toucher au Portail.
   */
  function sandboxFor(url, pageOrigin) {
    const base = "allow-scripts allow-popups allow-popups-to-escape-sandbox allow-forms allow-downloads";
    let origin = "";
    try { origin = new URL(url).origin; } catch (e) { /* adresse invalide : le plus strict */ }
    return origin && origin !== pageOrigin ? `${base} allow-same-origin` : base;
  }

  const api = { COLORS, COLOR_NAMES, MAX, normalizeUrl, isWeb, hostOf, iconDomains, needsCheck, matches, keepIcon, validateData, nameFromUrl, linkFromDrop,
                validateRevision, ficheUrl, ficheText, sandboxFor, nextTab, dateFr };

  // Export : Node (tests) ou navigateur (variable globale HubUtils)
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.HubUtils = api;
})(this);
