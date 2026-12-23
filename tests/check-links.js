/* =====================================================================
 * tests/check-links.js — VÉRIFIE QUE LES SITES PAR DÉFAUT RÉPONDENT
 * ---------------------------------------------------------------------
 * Lancer depuis le dossier Hub :   node tests/check-links.js
 * Nécessite Internet. Pour chaque site : code HTTP et adresse finale.
 *  ✅ répond   ↪️ redirige ailleurs (normal pour les pages de connexion)
 *  ⚠️ répond avec une erreur (403 = le site bloque les robots, souvent OK)
 *  ❌ injoignable (domaine mort ou changé -> à corriger)
 * ===================================================================== */
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const ctx = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, "../hub/sites.js"), "utf8"), ctx);
const sites = ctx.HUB_DEFAULT.flatMap(s => s.items).filter(i => /^https?:/.test(i.url));

async function check(site) {
  try {
    const res = await fetch(site.url, {
      redirect: "follow",
      signal: AbortSignal.timeout(10000),
      headers: { "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) hub-link-check" },
    });
    const finalHost = new URL(res.url).hostname;
    const moved = finalHost !== new URL(site.url).hostname;
    const icon = res.status >= 400 ? "⚠️ " : moved ? "↪️ " : "✅";
    return `${icon} ${String(res.status).padEnd(4)} ${site.name.padEnd(16)} ${site.url}${moved ? "  ->  " + finalHost : ""}`;
  } catch (e) {
    return `❌ ---  ${site.name.padEnd(16)} ${site.url}  (${e.cause?.code || e.name})`;
  }
}

(async () => {
  const lines = await Promise.all(sites.map(check));
  console.log(lines.join("\n"));
  const dead = lines.filter(l => l.startsWith("❌")).length;
  console.log(`\n${sites.length} sites testés, ${dead} injoignable(s).`);
  process.exitCode = dead ? 1 : 0;
})();
