/* =====================================================================
 * sites.js — LISTE PAR DÉFAUT DES SITES
 * ---------------------------------------------------------------------
 * C'est le contenu affiché tant que tu n'as rien modifié avec le crayon.
 * Dès que tu modifies quelque chose dans la page, ta version est
 * enregistrée dans le navigateur (localStorage) et c'est ELLE qui est
 * affichée. Pour revenir à cette liste : bouton « Réinitialiser ».
 *
 * Format :
 *   { title: "Nom de la section", color: "<couleur>", items: [ sites… ] }
 *   un site = { name: "Nom", url: "https://…", sub: "petite description" }
 *   option : icon: "domaine.fr" -> prend le logo de ce domaine (si le
 *            logo du site lui-même n'est pas trouvé)
 *
 * Couleurs possibles (définies dans style.css) :
 *   work, stream, proj, mail, school, pro, tools, pink, teal
 *
 * Une url "#" = lien pas encore connu (affiché estompé).
 *
 * Cette liste est PUBLIQUE (vitrine sur Vercel) : rien de personnel, et
 * seulement des sites officiels (pas de streaming non autorisé).
 * ===================================================================== */

// `var` (et pas `const`) pour que les tests Node puissent lire la variable.
var HUB_DEFAULT = [
  { title: "Bosser", color: "work", items: [
    { name: "Todoist",       url: "https://app.todoist.com/app", sub: "Tâches" },
    { name: "Forest",        url: "https://www.forestapp.cc",    sub: "Focus" },
    { name: "Pomofocus",     url: "https://pomofocus.io",        sub: "Pomodoro" },
    { name: "LanguageTool",  url: "https://languagetool.org",    sub: "Correcteur" },
  ]},
  { title: "Contact", color: "mail", items: [
    { name: "Gmail",         url: "https://mail.google.com",     sub: "Mail" },
    { name: "Outlook",       url: "https://outlook.office.com/mail/", sub: "Mail" },
    { name: "WhatsApp",      url: "https://web.whatsapp.com",    sub: "Messages" },
  ]},
  { title: "Outils", color: "tools", items: [
    { name: "GitHub",        url: "https://github.com",          sub: "Code" },
    { name: "GitLab",        url: "https://gitlab.com",          sub: "Code" },
    { name: "Google Drive",  url: "https://drive.google.com",    sub: "Fichiers" },
    { name: "Google Docs",   url: "https://docs.google.com/document/", sub: "Textes" },
    { name: "Google Slides", url: "https://docs.google.com/presentation/", sub: "Présentations" },
    { name: "Google Sheets", url: "https://docs.google.com/spreadsheets/", sub: "Tableurs" },
    { name: "iCloud",        url: "https://www.icloud.com",      sub: "Apple" },
    { name: "Canva",         url: "https://www.canva.com",       sub: "Design" },
    { name: "Figma",         url: "https://www.figma.com/files", sub: "Design" },
    { name: "Smash",         url: "https://fromsmash.com",       sub: "Envoi de fichiers" },
    { name: "GeoGebra",      url: "https://www.geogebra.org/calculator", sub: "Maths" },
    { name: "Teams",         url: "https://teams.microsoft.com", sub: "Microsoft Teams" },
  ]},
  { title: "Loisirs", color: "stream", items: [
    { name: "Netflix",       url: "https://www.netflix.com",     sub: "Films & séries" },
    { name: "Spotify",       url: "https://open.spotify.com",    sub: "Musique" },
    { name: "Canal+",        url: "https://www.canalplus.com",   sub: "TV & films" },
  ]},
];
