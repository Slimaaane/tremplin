#!/bin/bash
# Fait tourner Tremplin en arrière-plan dès l'ouverture de ta session : offres, réponses et relances arrivent sans rien lancer.
# Usage : ./demarrage-auto.sh activer | desactiver | etat
set -euo pipefail
cd "$(dirname "$0")"

NOM="local.tremplin"
FICHIER="$HOME/Library/LaunchAgents/$NOM.plist"
SESSION="gui/$(id -u)"

# Arrête la copie en cours et attend sa fin : macOS refuse de relancer un programme qui se ferme encore.
arreter() {
  launchctl bootout "$SESSION/$NOM" 2>/dev/null || true
  for _ in {1..100}; do
    launchctl print "$SESSION/$NOM" >/dev/null 2>&1 || return 0
    sleep 0.2
  done
}

case "${1:-etat}" in
  activer)
    if [ ! -x .venv/bin/python ]; then
      echo "Tremplin n'est pas encore installé : lance d'abord ./installer.sh" >&2
      exit 1
    fi
    mkdir -p "$HOME/Library/LaunchAgents" donnees/journaux
    .venv/bin/python - "$FICHIER" "$PWD" "$NOM" <<'PYTHON'
import os
import plistlib
import sys

fichier, dossier, nom = sys.argv[1:]
with open(fichier, "wb") as f:
    plistlib.dump({
        "Label": nom,
        "ProgramArguments": [f"{dossier}/.venv/bin/python", "-m", "app", "--sans-navigateur"],
        "WorkingDirectory": dossier,
        "EnvironmentVariables": {"PATH": os.environ["PATH"]},
        "RunAtLoad": True,
        "KeepAlive": {"SuccessfulExit": False},
        "ThrottleInterval": 30,
        "StandardOutPath": f"{dossier}/donnees/journaux/demarrage.log",
        "StandardErrorPath": f"{dossier}/donnees/journaux/demarrage.log",
    }, f)
PYTHON
    arreter
    launchctl bootstrap "$SESSION" "$FICHIER"
    echo "Activé. Tremplin tourne sur http://localhost:8420 et démarrera avec ta session."
    echo "Si tu changes ce dossier de place, relance ./demarrage-auto.sh activer"
    ;;
  desactiver)
    arreter
    rm -f "$FICHIER"
    echo "Désactivé. Tes données ne bougent pas ; ouvre Tremplin avec Tremplin.command quand tu en as besoin."
    ;;
  etat)
    if launchctl print "$SESSION/$NOM" >/dev/null 2>&1; then
      echo "Le démarrage automatique est actif."
    else
      echo "Le démarrage automatique est inactif. Pour l'activer : ./demarrage-auto.sh activer"
    fi
    ;;
  *)
    echo "Usage : ./demarrage-auto.sh activer | desactiver | etat" >&2
    exit 2
    ;;
esac
