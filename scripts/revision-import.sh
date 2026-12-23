#!/usr/bin/env bash
# =====================================================================
# revision-import.sh — RANGE UNE FICHE DE RÉVISION DANS LE HUB
# ---------------------------------------------------------------------
# La fiche est un artefact Claude déjà téléchargé en HTML (demande à
# Claude : « télécharge l'artefact <lien> », il le lit avec l'outil
# Artifact et te donne le fichier).
#
#   revision-import.sh <fichier.html> <UE> <nom> [semestre]
#   ex. revision-import.sh ~/Téléchargements/ai03.html AI03 test-logiciel
#
# Résultat : data/revision/<semestre>/<UE>/<nom>.html (semestre S1 par
# défaut). Une fiche du même nom est remplacée, l'ancienne est gardée en
# <nom>.html.bak. La progression enregistrée n'est pas touchée.
# =====================================================================
set -euo pipefail

HUB_DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
[ $# -ge 3 ] || { sed -n '6,13p' "$0"; exit 1; }
SRC="$1"; UE="$2"; NOM="$3"; SEM="${4:-S1}"

# Noms simples seulement : ils deviennent des dossiers et des adresses.
for v in "$UE" "$NOM" "$SEM"; do
  [[ "$v" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]] || { echo "Nom refusé : « $v » (lettres, chiffres, - et _)"; exit 1; }
done
[ -f "$SRC" ] || { echo "Fichier introuvable : $SRC"; exit 1; }
grep -qi '<html' "$SRC" || { echo "Ce n'est pas une page HTML : $SRC"; exit 1; }

# Les artefacts « Docs » et « Slides » ne contiennent que le lecteur de
# claude.ai, pas le contenu : on les met en lien dans ue.json à la place.
if grep -q 'artifact-type/' "$SRC"; then
  echo "Artefact Docs ou Slides : ajoute-le plutôt en lien dans ue.json (\"liens\")."; exit 1
fi

DEST="$HUB_DIR/data/revision/$SEM/$UE"
mkdir -p "$DEST"
[ -f "$DEST/$NOM.html" ] && cp "$DEST/$NOM.html" "$DEST/$NOM.html.bak"
cp "$SRC" "$DEST/$NOM.html"
echo "Rangée : data/revision/$SEM/$UE/$NOM.html"
echo "Titre : $(grep -o '<title>[^<]*' "$SRC" | head -1 | sed 's/<title>//')"

# Ce qui compte pour la suite (synchro de la progression, hors claude.ai)
CLES=$(grep -o "localStorage\.setItem([\"'][^\"']*" "$SRC" | sed "s/.*(.//" | sort -u | tr '\n' ' ')
echo "Enregistre dans le navigateur : ${CLES:-rien}"
if grep -q 'window\.claude' "$SRC"; then
  echo "⚠ Utilise des fonctions de claude.ai (window.claude) : vérifie qu'elle marche aussi sans."
fi
[ -f "$DEST/ue.json" ] || echo "Pense à créer $DEST/ue.json : { \"nom\": \"Nom complet de l'UE\" }"
