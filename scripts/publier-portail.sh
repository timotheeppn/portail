#!/usr/bin/env bash
# =====================================================================
# publier-portail.sh — REPORTE LE CODE VERS LE DÉPÔT PUBLIC
# ---------------------------------------------------------------------
# Le code vit dans le dépôt privé (celui-ci). Le dépôt public en reçoit
# une copie nettoyée : sans plans, audit, checklist ni données perso.
#
#   scripts/publier-portail.sh                 -> RÉPÉTITION : prépare, vérifie,
#                                                 montre ce qui changerait. Rien n'est poussé.
#   scripts/publier-portail.sh --publier "msg" -> pareil, puis commit + push public
#
# Étapes : export du dernier commit (git archive) -> retrait des fichiers
# privés -> copie dans un clone du dépôt public (README et LICENSE publics
# gardés) -> recherche d'infos perso -> tests -> résumé (-> commit, push).
#
# Réglages (facultatifs) :
#   HUB_PUBLIC_REPO   dépôt public (défaut : timotheeppn/portail)
#   HUB_PUBLIC_DIR    clone de travail (défaut : ~/.cache/hub/portail)
#   ~/.config/hub/motifs-perso   motifs à NE JAMAIS publier, un par ligne
#                     (expressions régulières : nom, mail, nom de machine…).
#                     Ce fichier reste sur ta machine : il n'est jamais publié.
# =====================================================================
set -euo pipefail

HUB_DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
REPO="${HUB_PUBLIC_REPO:-timotheeppn/portail}"
CLONE="${HUB_PUBLIC_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/hub/portail}"
MOTIFS="${XDG_CONFIG_HOME:-$HOME/.config}/hub/motifs-perso"
AUTEUR_NOM="timotheeppn"
AUTEUR_MAIL="291772530+timotheeppn@users.noreply.github.com"

# Fichiers du dépôt privé qui ne partent jamais (README et LICENSE : ceux du public).
PRIVES=(AUDIT.md TESTS.md README.md "docs/PLAN-*.md")   # motifs, développés dans la copie

# Toujours interdits : chemin perso, nom de tailnet Tailscale, adresses mail.
GENERIQUES='/home/[a-z]|tail[0-9a-f]{6}\.ts\.net|@gmail\.com|@outlook\.|@hotmail\.'

PUBLIER=0; MESSAGE=""
if [[ "${1:-}" == "--publier" ]]; then
  PUBLIER=1; MESSAGE="${2:-}"
  [[ -n "$MESSAGE" ]] || { echo "Donne un message : $0 --publier \"Ce qui change\"" >&2; exit 1; }
fi

stop() { echo "✗ $*" >&2; exit 1; }

# 1. Le dépôt privé doit être propre : on publie un commit, pas un brouillon.
cd "$HUB_DIR"
[[ -z "$(git status --porcelain -- hub server scripts tests docs)" ]] \
  || stop "Des changements ne sont pas commités dans hub/, server/, scripts/, tests/ ou docs/ : commite d'abord."
SOURCE="$(git rev-parse --short HEAD)"

# 2. Clone du dépôt public, à jour.
if [[ -d "$CLONE/.git" ]]; then
  git -C "$CLONE" pull -q --ff-only || stop "Le clone public ($CLONE) a divergé : règle-le à la main."
else
  mkdir -p "$(dirname "$CLONE")"
  gh repo clone "$REPO" "$CLONE" -- -q || stop "Impossible de cloner $REPO."
fi

# 3. Export du dernier commit, sans les fichiers privés.
EXPORT="$(mktemp -d)"; trap 'rm -rf "$EXPORT"' EXIT
git archive HEAD | tar -x -C "$EXPORT"
for f in "${PRIVES[@]}"; do rm -f "$EXPORT"/$f; done   # $f sans guillemets : le motif est développé

# 4. Copie dans le clone. --delete retire ce qui a disparu du privé ; .git,
#    README.md et LICENSE du dépôt public ne sont jamais touchés.
rsync -a --delete --exclude .git --exclude README.md --exclude LICENSE "$EXPORT/" "$CLONE/"

# 5. Recherche d'infos perso dans tout ce qui partirait.
cd "$CLONE"
MOTIF="$GENERIQUES"
if [[ -f "$MOTIFS" ]]; then
  while IFS= read -r m; do [[ -n "$m" && "$m" != \#* ]] && MOTIF+="|$m"; done < "$MOTIFS"
else
  echo "⚠ Pas de $MOTIFS : seuls les motifs génériques sont cherchés."
fi
# Le test anti-infos perso contient les motifs génériques eux-mêmes : on l'ignore.
TROUVES="$(git ls-files -co --exclude-standard | grep -v '^tests/utils.test.js$' \
  | xargs -d '\n' grep -nIiE "$MOTIF" 2>/dev/null || true)"
if [[ -n "$TROUVES" ]]; then
  echo "$TROUVES" | cut -c1-160 >&2
  git -C "$CLONE" checkout -q -- . && git -C "$CLONE" clean -qfd
  stop "Infos perso trouvées (ci-dessus) : rien n'est publié, le clone est remis comme avant."
fi
echo "✓ Aucune info perso trouvée."

# 6. Tests dans la copie publique.
node --test >/dev/null 2>&1 || stop "Tests Node en échec dans la copie publique (cd $CLONE && node --test)."
python3 -m unittest discover tests >/dev/null 2>&1 || stop "Tests Python en échec dans la copie publique."
echo "✓ Tests verts."

# 7. Résumé, puis publication si demandée.
git add -A
if git diff --cached --quiet; then
  echo "Rien à publier : le dépôt public est déjà à jour (privé : $SOURCE)."; exit 0
fi
echo "Changements pour $REPO (depuis le privé $SOURCE) :"
git diff --cached --stat | sed 's/^/  /'
if [[ $PUBLIER -eq 0 ]]; then
  git reset -q && git checkout -q -- . && git clean -qfd
  echo "Répétition : rien n'est poussé. Pour publier : $0 --publier \"Ce qui change\""
  exit 0
fi
git -c user.name="$AUTEUR_NOM" -c user.email="$AUTEUR_MAIL" commit -q -m "$MESSAGE"
git push -q origin HEAD
echo "✓ Publié sur https://github.com/$REPO ($(git rev-parse --short HEAD)). La vitrine se met à jour toute seule."
