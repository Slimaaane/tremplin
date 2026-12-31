"""Lancement : uv run python -m app"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from . import config


def _deja_lance(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/etat", timeout=2) as r:
            return json.load(r).get("application") == "tremplin"
    except (OSError, ValueError):
        return False


def _ouvrir_quand_pret(adresse: str, port: int) -> None:
    for _ in range(100):
        with socket.socket() as s:
            s.settimeout(0.3)
            if s.connect_ex((config.HOTE, port)) == 0:
                webbrowser.open(adresse)
                return
        time.sleep(0.2)


def _preparer_latex() -> None:
    """Compile chaque modèle une fois : Tectonic télécharge ce qui lui manque, ensuite tout marche hors ligne."""
    from . import profil
    from .cv import latex, lettre
    from .cv.adaptation import Options, Plan, ajuster

    p = profil.par_defaut()
    for gabarit, nom in latex.GABARITS.items():
        print(f"     modèle {nom}", flush=True)
        for langue in ("fr", "en"):
            ajuster(Plan(p, None, Options(gabarit=gabarit, langue=langue)))
    lettre.lettre_latex(lettre.lettre(p, None, Options()), p, Options())


def principal() -> None:
    if sys.stdout is None or sys.stderr is None:  # démarrage automatique sous Windows : il n'y a pas de fenêtre où écrire
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    options = argparse.ArgumentParser(prog="tremplin", description="Ton poste de pilotage pour la recherche d'emploi.")
    options.add_argument("--sans-navigateur", action="store_true", help="ne pas ouvrir le navigateur")
    options.add_argument("--preparer-latex", action="store_true", help="télécharger ce dont les modèles LaTeX ont besoin, puis quitter")
    choix = options.parse_args()
    if choix.preparer_latex:
        _preparer_latex()
        return
    adresse = f"http://localhost:{config.PORT}"

    if _deja_lance(config.PORT):
        print(f"Tremplin tourne déjà : {adresse}")
        if not choix.sans_navigateur:
            webbrowser.open(adresse)
        return
    if not choix.sans_navigateur:
        threading.Thread(target=_ouvrir_quand_pret, args=(adresse, config.PORT), daemon=True).start()
    print(f"Tremplin démarre sur {adresse}\nPour l'arrêter : ferme cette fenêtre, ou Ctrl + C.")
    uvicorn.run("app.main:app", host=config.HOTE, port=config.PORT, log_level="warning", timeout_graceful_shutdown=2, server_header=False)


if __name__ == "__main__":
    principal()
