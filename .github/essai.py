"""Essai complet sur une machine neuve de GitHub : le vrai lanceur, un premier CV, le coffre, le démarrage automatique.

À ne lancer nulle part ailleurs : il écrit dans `donnees/` et dans le coffre du système."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("Cet essai est réservé aux machines de GitHub.")

RACINE = Path(__file__).resolve().parent.parent
WINDOWS = sys.platform == "win32"
ADRESSE = f"http://127.0.0.1:{os.environ.get('TREMPLIN_PORT', '8420')}"


def dire(texte: str) -> None:
    print(f"== {texte}", flush=True)


def appeler(chemin: str, methode: str = "GET", corps: dict | None = None) -> tuple[str, bytes]:
    r = urllib.request.Request(ADRESSE + chemin, method=methode, data=None if corps is None else json.dumps(corps).encode(),
                               headers={"X-Tremplin": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=240) as reponse:
        return reponse.headers.get_content_type(), reponse.read()


def repond() -> bool:
    try:
        return json.loads(appeler("/api/etat")[1])["application"] == "tremplin"
    except (OSError, ValueError, KeyError):
        return False


def attendre(etat: bool, secondes: int = 90) -> None:
    fin = time.monotonic() + secondes
    while repond() is not etat:
        if time.monotonic() > fin:
            sys.exit(f"Tremplin {'ne répond pas' if etat else 'répond encore'} après {secondes} s.")
        time.sleep(1)


def verifier_l_application() -> None:
    type_, page = appeler("/")
    script = re.search(rb'src="(/assets/[^"]+\.js)"', page)
    assert type_ == "text/html" and script, "la page d'accueil n'est pas l'interface"
    assert appeler(script.group(1).decode())[0] == "text/javascript", "le navigateur refuserait l'interface"
    assert json.loads(appeler("/api/tableau")[1])["a_faire"][0]["titre"] == "Remplir ton profil"
    dire("L'interface répond")
    for piece in ("cv", "lettre"):
        d = json.loads(appeler(f"/api/documents/{piece}", "POST", {})[1])
        pdf = appeler(f"/api/documents/{d['id']}/fichier.pdf")[1]
        assert d["pages"] == 1 and pdf.startswith(b"%PDF"), (piece, d["pages"])
        dire(f"{d['fichier']} : une page, {len(pdf) // 1000} Ko")
    assert json.loads(appeler("/api/secrets/adzuna_id", "PUT", {"valeur": "essai"})[1])["adzuna_id"] is True
    assert json.loads(appeler("/api/secrets/adzuna_id", "DELETE")[1])["adzuna_id"] is False
    dire("Le coffre du système garde et efface un secret")
    appeler("/api/notifications/tester", "POST", {"canal": "macos"})
    journal = (RACINE / "donnees" / "journaux" / "tremplin.log").read_text(encoding="utf-8")
    dire("Notification : " + ("; ".join(x for x in journal.splitlines() if "Notification" in x) or "acceptée par le système"))


def verifier_le_moteur() -> None:
    """Un Windows neuf n'a pas les bibliothèques de Visual C++ : le moteur LaTeX doit s'en passer."""
    programme = (RACINE / "outils" / "tectonic.exe").read_bytes().upper()
    besoins = [b.decode() for b in (b"VCRUNTIME140.DLL", b"MSVCP140.DLL") if b in programme]
    assert not besoins, f"tectonic.exe a besoin de {', '.join(besoins)}"
    dire("Le moteur LaTeX se suffit à lui-même")


def actif(commande: list[str]) -> bool:
    sortie = subprocess.run([*commande, "etat"], cwd=RACINE, check=True, capture_output=True).stdout
    return b"automatique est actif" in sortie


def rouvrir_la_session() -> None:
    """Arrête la copie sans fenêtre, puis ouvre le raccourci comme Windows le fait à l'ouverture d'une session."""
    raccourci = Path(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "Tremplin.lnk")
    subprocess.run(["taskkill", "/F", "/IM", "pythonw.exe"], check=True, capture_output=True)
    attendre(False)
    os.startfile(raccourci)
    attendre(True)
    dire("Le raccourci relance Tremplin à l'ouverture de la session")


def principal() -> None:
    if WINDOWS:
        verifier_le_moteur()
    dire("Lanceur")
    p = subprocess.Popen(["cmd", "/c", "Tremplin.bat"] if WINDOWS else ["./Tremplin.command"], cwd=RACINE, start_new_session=not WINDOWS)
    try:
        attendre(True)
        verifier_l_application()
    finally:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            os.killpg(p.pid, signal.SIGTERM)
    attendre(False)

    dire("Démarrage automatique")
    if not WINDOWS:  # launchd ne transmet pas les variables de cette fenêtre
        subprocess.run(["launchctl", "setenv", "TREMPLIN_SANS_TACHES", "1"], check=True)
    commande = ["cmd", "/c", "Tremplin.bat"] if WINDOWS else ["./demarrage-auto.sh"]
    for _ in range(2):  # la seconde fois, « activer » remplace la copie déjà lancée
        subprocess.run([*commande, "activer"], cwd=RACINE, check=True)
        attendre(True)
    assert actif(commande)
    if WINDOWS:
        rouvrir_la_session()
    subprocess.run([*commande, "desactiver"], cwd=RACINE, check=True)
    attendre(False)
    assert not actif(commande)
    dire("Tout fonctionne")


if __name__ == "__main__":
    try:
        principal()
    except (Exception, SystemExit) as e:
        print(f"::error title=Essai::{type(e).__name__} : {e}".replace("\n", " "), flush=True)  # en haut de la page de l'essai
        raise
