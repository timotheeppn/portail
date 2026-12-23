#!/usr/bin/env bash
# =====================================================================
# hub-launch.sh — OUVRE LE PORTAIL DANS LE BON NAVIGATEUR
# ---------------------------------------------------------------------
# Utilisé par l'icône Portail du dock (~/.local/share/applications/hub.desktop).
#
#   hub-launch.sh                 -> ouvre avec le navigateur par défaut
#   hub-launch.sh brave           -> ouvre avec Brave (fenêtre « app »)
#   hub-launch.sh firefox         -> ouvre avec Firefox (nouvelle fenêtre)
#   hub-launch.sh set brave|firefox -> change le navigateur par défaut
#   hub-launch.sh serveur         -> démarre seulement le serveur local
#
# Deux façons d'utiliser le Portail :
#  - sur ce PC seulement : le serveur local (127.0.0.1:47321) suffit ;
#  - sur un serveur (ex. un vieux PC avec Tailscale) : mets son adresse
#    dans ~/.config/hub/adresse (une ligne, ex. https://mon-pc.mon-reseau.ts.net:8446/),
#    ou lance « scripts/installer.sh <adresse> ». Si ce serveur ne répond
#    pas (éteint, pas de réseau), on ouvre la copie locale en secours :
#    ses changements restent alors sur ce PC.
#
# Le navigateur par défaut est mémorisé dans ~/.config/hub/navigateur
# =====================================================================
set -euo pipefail

# Dossier du Hub = dossier parent de ce script
HUB_DIR="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
PORT="${HUB_PORT:-47321}"
URL="http://127.0.0.1:$PORT/"
CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/hub"
CONF="$CONF_DIR/navigateur"
LOG="$CONF_DIR/serveur.log"

# Adresse du serveur distant (facultative). « index.html » est ajouté à la
# fin : Brave nomme la fenêtre « app » d'après l'adresse SANS le port ; sans
# ce chemin, elle pourrait avoir le même nom qu'une autre app du même
# serveur, et le dock les mélangerait (voir scripts/installer.sh).
REMOTE="${HUB_REMOTE:-$(head -n1 "$CONF_DIR/adresse" 2>/dev/null || true)}"
[[ -n "$REMOTE" ]] && REMOTE="${REMOTE%/}/index.html"

# true si le serveur distant est réglé et répond (2 s au plus).
remote_ok() {
  [[ -n "$REMOTE" ]] && curl -fs --max-time 2 "${REMOTE%index.html}api/ping" >/dev/null 2>&1
}

# Démarre le serveur local (server/hub_server.py) s'il ne tourne pas déjà.
# Il continue de tourner en arrière-plan jusqu'à l'extinction du PC.
# Si Python manque ou si le serveur ne démarre pas, on ouvre le fichier
# directement : le Hub marche, mais sans partage Brave/Firefox.
start_server() {
  curl -fs --max-time 1 "${URL}api/ping" >/dev/null 2>&1 && return 0
  mkdir -p "$CONF_DIR"
  nohup python3 "$HUB_DIR/server/hub_server.py" >>"$LOG" 2>&1 &
  for _ in $(seq 1 30); do
    curl -fs --max-time 1 "${URL}api/ping" >/dev/null 2>&1 && return 0
    sleep 0.1
  done
  return 1
}


# Navigateur par défaut : celui choisi (clic droit sur l'icône), sinon Brave
# s'il est installé (fenêtre « app » sans barre d'adresse), sinon Firefox.
default_browser() {
  if [[ -f "$CONF" ]]; then cat "$CONF"
  elif command -v brave-browser >/dev/null 2>&1; then echo "brave"
  else echo "firefox"; fi
}

open_with() {
  local PAGE
  if remote_ok; then PAGE="$REMOTE"                      # le serveur distant
  elif start_server; then PAGE="$URL"                    # serveur local (ou secours)
  else PAGE="file://$HUB_DIR/hub/index.html"; fi         # dernier recours : le fichier
  case "$1" in
    brave)
      # --app : fenêtre sans barre d'adresse. Le dock la range sous l'icône
      # Portail grâce à StartupWMClass (voir scripts/portail.desktop).
      exec brave-browser --app="$PAGE" ;;
    firefox)
      # Firefox n'a pas de mode « app » : on ouvre une nouvelle fenêtre.
      exec firefox --new-window "$PAGE" ;;
    *)
      echo "Navigateur inconnu : $1 (brave ou firefox)" >&2; exit 1 ;;
  esac
}

case "${1:-}" in
  "")       open_with "$(default_browser)" ;;
  brave|firefox) open_with "$1" ;;
  serveur)  start_server ;;   # serveur local seul (secours, tests)
  set)
    [[ "${2:-}" == "brave" || "${2:-}" == "firefox" ]] || { echo "Usage : $0 set brave|firefox" >&2; exit 1; }
    mkdir -p "$CONF_DIR"
    echo "$2" > "$CONF"
    notify-send -i "$HUB_DIR/hub/icon.svg" "Hub" "Le Hub s'ouvrira maintenant avec ${2^}." 2>/dev/null || true
    ;;
  *) echo "Usage : $0 [brave|firefox|serveur|set brave|set firefox]" >&2; exit 1 ;;
esac
