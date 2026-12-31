"""Tremplin tourne sur Mac et sur Windows : ce qui change d'un système à l'autre."""

from __future__ import annotations

import codecs
import mimetypes
import re

from app import config, main, notifs, systeme  # noqa: F401
from app.cv import latex

RACINE = config.RACINE


def test_les_deux_installations_prennent_le_meme_moteur():
    mac = re.search(r'VERSION="([\d.]+)"', (RACINE / "installer.sh").read_text(encoding="utf-8"))
    windows = re.search(r"\$Version = '([\d.]+)'", (RACINE / "windows" / "tremplin.ps1").read_text(encoding="utf-8-sig"))
    assert mac and windows and mac.group(1) == windows.group(1)


def test_windows_sait_lire_ses_scripts():
    assert (RACINE / "Tremplin.bat").read_bytes().isascii()  # l'invite de commandes ne lit pas l'UTF-8
    assert (RACINE / "windows" / "tremplin.ps1").read_bytes().startswith(codecs.BOM_UTF8)  # sans cette marque, PowerShell abîme les accents


def test_chaque_fichier_dit_son_encodage():
    """Sous Windows, un texte lu sans encodage perd ses accents."""
    fautes = [f"{f.name}:{n}" for f in (RACINE / "app").rglob("*.py") for n, ligne in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
              if re.search(r"\.(?:read|write)_text\(|text=True", ligne) and "encoding" not in ligne]
    assert fautes == []


def test_l_interface_garde_ses_types():
    assert mimetypes.guess_type("index.js")[0] == "text/javascript" and mimetypes.guess_type("index.css")[0] == "text/css"


def test_une_notification_n_est_jamais_lue_comme_du_script(monkeypatch):
    piege = "Offre'; Remove-Item C:\\ -Recurse; '\" & calc"
    for mac, windows in ((True, False), (False, True)):
        monkeypatch.setattr(systeme, "MAC", mac)
        monkeypatch.setattr(systeme, "WINDOWS", windows)
        commande, env = notifs._commande(piege, piege)
        script = commande[2] if mac else commande[-1]
        assert piege not in script and "Remove-Item" not in script
        assert piege in (commande[3] if mac else env["TREMPLIN_TITRE"]) and piege in (commande[4] if mac else env["TREMPLIN_TEXTE"])
    assert '"' not in notifs._WINDOWS  # des guillemets seraient coupés par la ligne de commande
    monkeypatch.setattr(systeme, "WINDOWS", False)
    assert notifs._commande("a", "b") is None


def test_le_moteur_latex_ne_recoit_aucune_cle(monkeypatch):
    recu = {}

    def lancer(commande, **options):
        recu.update(options["env"])
        raise latex.subprocess.TimeoutExpired(commande, 1)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    monkeypatch.setattr(latex.subprocess, "run", lancer)
    try:
        latex.compiler("x")
    except latex.ErreurLatex:
        pass
    assert "PATH" in recu and "ANTHROPIC_API_KEY" not in recu and recu["TECTONIC_UNTRUSTED_MODE"] == "1"


def test_les_textes_suivent_le_systeme():
    assert set(systeme.TEXTES) == {"coffre", "lanceur", "demarrage", "notifications"}
    assert (RACINE / systeme.TEXTES["lanceur"]).exists()
