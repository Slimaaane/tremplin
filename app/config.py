"""Chemins et constantes de l'application."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

RACINE = Path(__file__).resolve().parent.parent
DONNEES = Path(os.getenv("TREMPLIN_DONNEES", RACINE / "donnees"))
SEED = RACINE / "seed"
DOCUMENTS = DONNEES / "documents"
SAUVEGARDES = DONNEES / "sauvegardes"
JOURNAUX = DONNEES / "journaux"
FRONT = Path(os.getenv("TREMPLIN_INTERFACE", RACINE / "frontend" / "dist"))
OUTILS = RACINE / "outils"

HOTE = "127.0.0.1"
PORT = int(os.getenv("TREMPLIN_PORT", "8420"))
FUSEAU = ZoneInfo("Europe/Paris")
AGENT_HTTP = "Tremplin/1.0 (outil personnel de suivi de candidatures)"


def maintenant() -> datetime:
    """Heure UTC sans fuseau : c'est le format stocké partout en base."""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def iso(d: datetime | None) -> str | None:
    """Date UTC de la base -> texte ISO lisible par le navigateur."""
    return d.isoformat() + "Z" if d else None


def lire_date(texte: str | None) -> datetime | None:
    """Texte ISO (avec ou sans fuseau) -> date UTC sans fuseau."""
    if not texte:
        return None
    try:
        d = datetime.fromisoformat(str(texte).strip().replace("Z", "+00:00").replace(" UTC", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo:
        d = d.astimezone(UTC).replace(tzinfo=None)
    return d.replace(microsecond=0)


def preparer_dossiers() -> None:
    for d in (DONNEES, DOCUMENTS, SAUVEGARDES, JOURNAUX):
        d.mkdir(parents=True, exist_ok=True)
