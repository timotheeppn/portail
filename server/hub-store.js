/* =====================================================================
   hub-store.js — LA PROGRESSION D'UNE FICHE, PARTAGÉE ENTRE APPAREILS
   ---------------------------------------------------------------------
   Le serveur ajoute ce script en haut de chaque fiche, juste après
   window.__HUB_PROG (la progression déjà enregistrée sur le serveur).

   1. Avant que la fiche démarre, on recopie cette progression dans le
      localStorage du navigateur : la fiche la retrouve comme d'habitude.
   2. Chaque fois que la fiche écrit ou efface dans le localStorage, on
      envoie aussi le changement au serveur (regroupé toutes les 0,5 s).
   La fiche elle-même n'est pas modifiée.
   ===================================================================== */
(() => {
  const chemin = location.pathname.replace(/^\//, "").replace(/\.html$/, "");
  const S = Storage.prototype, setItem = S.setItem, removeItem = S.removeItem;

  // 1. Progression du serveur → navigateur (null = clé effacée ailleurs)
  const prog = window.__HUB_PROG || {};
  for (const k of Object.keys(prog)) {
    try {
      if (prog[k] === null) removeItem.call(localStorage, k);
      else setItem.call(localStorage, k, prog[k]);
    } catch (e) { /* stockage bloqué : la fiche marche quand même */ }
  }

  // 2. Navigateur → serveur
  let pending = {}, timer = null;
  const flush = () => {
    timer = null;
    const body = JSON.stringify(pending);
    pending = {};
    fetch("/api/progression/" + chemin, {
      method: "PUT", body, keepalive: true,
      headers: { "X-Hub": "1", "Content-Type": "application/json" },
    }).catch(() => { /* hors ligne : reste gardé dans ce navigateur */ });
  };
  const queue = (k, v) => {
    pending[String(k)] = v;
    if (!timer) timer = setTimeout(flush, 500);
  };
  S.setItem = function (k, v) {
    setItem.call(this, k, v);
    if (this === localStorage) queue(k, String(v));
  };
  S.removeItem = function (k) {
    removeItem.call(this, k);
    if (this === localStorage) queue(k, null);
  };
  // Fiche fermée avant l'envoi : on envoie tout de suite.
  addEventListener("pagehide", () => { if (timer) { clearTimeout(timer); flush(); } });
})();
