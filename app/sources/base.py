"""Format commun à toutes les sources d'offres."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx

from .. import analyse, config


@dataclass
class OffreBrute:
    source: str
    ref: str
    titre: str
    entreprise: str
    url: str
    description: str = ""  # HTML ou texte, nettoyé plus tard
    url_postuler: str = ""
    lieux: list[str] = field(default_factory=list)
    gps: tuple[float, float] | None = None
    pays: str | None = None
    contrat: str = ""  # indice donné par la source, pas toujours fiable
    teletravail: str | None = None
    salaire_min: int | None = None
    salaire_max: int | None = None
    salaire_texte: str | None = None
    publiee_le: datetime | None = None
    experience: str = ""
    email: str | None = None


class ErreurSource(Exception):
    """Problème expliqué en clair à l'utilisateur."""


def client() -> httpx.Client:
    return httpx.Client(
        headers={"User-Agent": config.AGENT_HTTP, "Accept": "application/json"},
        timeout=httpx.Timeout(25, connect=8),
        follow_redirects=True,
        limits=httpx.Limits(max_connections=8),
    )


def json_de(c: httpx.Client, url: str, **params) -> dict | list:
    """GET JSON avec des erreurs lisibles."""
    try:
        r = c.get(url, params=params or None)
    except httpx.TimeoutException as e:
        raise ErreurSource("Pas de réponse à temps.") from e
    except httpx.HTTPError as e:
        raise ErreurSource("Connexion impossible.") from e
    if r.status_code == 404:
        raise ErreurSource("Page introuvable (404) : l'entreprise a peut-être changé d'outil de recrutement.")
    if r.status_code == 429:
        raise ErreurSource("Trop de demandes (429), nouvel essai à la prochaine collecte.")
    if r.status_code >= 400:
        raise ErreurSource(f"Refus du serveur ({r.status_code}).")
    try:
        return r.json()
    except ValueError as e:
        raise ErreurSource("Réponse illisible.") from e


def date_ms(ms: int | float | None) -> datetime | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, UTC).replace(tzinfo=None, microsecond=0)


def date_s(s: int | float | None) -> datetime | None:
    return date_ms(s * 1000) if s else None


def choisir_lieu(lieux: list[str], pays: str | None, regions: list[str] | None = None) -> tuple[str, dict]:
    """Parmi plusieurs lieux possibles, garde celui qui arrange : ta région, puis la France, puis le reste."""

    def rang(item: tuple[str, dict]) -> int:
        d = item[1]
        if d["region"] and d["region"] in (regions or []):
            return 0
        if d["ville"]:
            return 1
        return 2 if d["pays"] == "FR" else 3 if d["pays"] is None else 4

    candidats = [(x.strip(), analyse.lieu(x, pays)) for x in lieux if x and x.strip()]
    if not candidats:
        return "", analyse.lieu("", pays)
    return min(candidats, key=rang)
