#!/usr/bin/env bash
# =====================================================================
# installer.sh — ICÔNE « PORTAIL » DANS LE DOCK (Ubuntu / GNOME)
# ---------------------------------------------------------------------
#   scripts/installer.sh            -> Portail sur ce PC seulement : le
#                                      serveur local démarre à l'ouverture
#                                      de session (http://127.0.0.1:47321)
#   scripts/installer.sh <adresse>  -> Portail sur un serveur, ex.
#                                      https://mon-pc.mon-reseau.ts.net:8446/
#                                      (le serveur local reste un secours)
#
# Remplit les modèles scripts/*.desktop avec le dossier du Portail et le
# nom de fenêtre que Brave utilise, puis les installe. Relançable sans risque.
# =====================================================================
set -euo pipefail

HUB_DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/hub"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$CONF_DIR" "$AUTOSTART" "$APPS"

fill() { sed -e "s#@HUB_DIR@#$HUB_DIR#g" -e "s#@WMCLASS@#$WMCLASS#g" "$1"; }

if [[ $# -ge 1 ]]; then
  ADRESSE="${1%/}/"
  [[ "$ADRESSE" =~ ^https?://[A-Za-z0-9.-]+(:[0-9]+)?/$ ]] || {
    echo "Adresse invalide : $1 (ex. https://mon-pc.mon-reseau.ts.net:8446/)" >&2; exit 1; }
  echo "$ADRESSE" > "$CONF_DIR/adresse"
  HOTE="$(sed -E 's#^https?://([^/:]+).*#\1#' <<<"$ADRESSE")"
  # Brave : « brave-<hôte>__<chemin>-Default », sans le port ; le lanceur
  # ouvre <adresse>index.html, d'où « __index.html ».
  WMCLASS="brave-${HOTE}__index.html-Default"
  rm -f "$AUTOSTART/portail-serveur.desktop"   # le serveur local n'est plus qu'un secours
  MODE="sur le serveur $ADRESSE"
else
  rm -f "$CONF_DIR/adresse"
  WMCLASS="brave-127.0.0.1__-Default"
  fill "$HUB_DIR/scripts/portail-serveur.desktop" > "$AUTOSTART/portail-serveur.desktop"
  MODE="sur ce PC (serveur local au démarrage de session)"
fi

fill "$HUB_DIR/scripts/portail.desktop" > "$APPS/hub.desktop"
chmod +x "$HUB_DIR/scripts/hub-launch.sh"
update-desktop-database "$APPS" 2>/dev/null || true
echo "Icône Portail installée : $MODE."
echo "Clic droit sur l'icône du dock pour choisir Brave ou Firefox."
