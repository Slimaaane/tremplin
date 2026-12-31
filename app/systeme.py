"""Ce qui change entre macOS et Windows : les noms affichés et le lancement des programmes."""

from __future__ import annotations

import subprocess
import sys

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"

# Sous Windows, chaque programme lancé en arrière-plan ouvrirait sinon une fenêtre noire.
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)

TEXTES = {
    "coffre": "Gestionnaire d'identification de Windows",
    "lanceur": "Tremplin.bat",
    "demarrage": {"activer": r".\Tremplin.bat activer", "arreter": r".\Tremplin.bat desactiver"},
    "notifications": "autorise « Windows PowerShell » dans Paramètres, Système, Notifications",
} if WINDOWS else {
    "coffre": "Trousseau du Mac",
    "lanceur": "Tremplin.command",
    "demarrage": {"activer": "./demarrage-auto.sh activer", "arreter": "./demarrage-auto.sh desactiver"},
    "notifications": "autorise « Éditeur de script » dans Réglages Système, Notifications",
}
