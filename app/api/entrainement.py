"""Simulation d'entretien et histoires à raconter."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import entretien, histoires
from ..modeles import Candidature, Histoire
from .commun import S, trouver

routeur = APIRouter(tags=["entraînement"])

Genre = Literal["complet", "rh", "technique", "cas"]


@routeur.get("/simulation")
def simulation(s: S, genre: Genre = "complet", candidature: int | None = None) -> dict[str, Any]:
    c = trouver(s, Candidature, candidature, "Candidature") if candidature else None
    return entretien.simulation(s, genre, c)


@routeur.get("/simulations")
def passees(s: S) -> list[dict[str, Any]]:
    return entretien.simulations(s)


class Bilan(BaseModel):
    genre: Genre
    duree_s: int = Field(0, ge=0, le=36_000)
    notes: dict[str, Literal[0, 1, 2]] = Field(min_length=1, max_length=30)
    pour: str = Field("", max_length=300)


@routeur.post("/simulations", status_code=201)
def noter(s: S, b: Bilan) -> list[dict[str, Any]]:
    connues = {q["id"] for q in entretien.questions()}
    if inconnues := set(b.notes) - connues:
        raise HTTPException(422, f"Question inconnue : {', '.join(sorted(inconnues))}.")
    return entretien.noter_simulation(s, b.genre, b.duree_s, dict(b.notes), b.pour)


# ------------------------------------------------------------- histoires


@routeur.get("/histoires")
def lister(s: S) -> dict[str, Any]:
    return histoires.tout(s)


class Presentation(BaseModel):
    texte: str = Field(max_length=6000)


@routeur.put("/histoires/presentation")
def presentation(s: S, p: Presentation) -> dict[str, Any]:
    histoires.ecrire_presentation(s, p.texte)
    return histoires.tout(s)


class Recit(BaseModel):
    titre: str = Field(min_length=1, max_length=200)
    source: str = Field("", max_length=120)
    situation: str = Field("", max_length=4000)
    tache: str = Field("", max_length=4000)
    action: str = Field("", max_length=4000)
    resultat: str = Field("", max_length=4000)
    themes: list[str] = Field([], max_length=len(histoires.THEMES))


def _remplir(h: Histoire, r: Recit) -> None:
    if not r.titre.strip():
        raise HTTPException(422, "Donne un titre à cette histoire.")
    h.titre, h.source = r.titre.strip(), r.source
    for partie in histoires.PARTIES:
        setattr(h, partie, getattr(r, partie).strip())
    h.themes = [t for t in histoires.THEMES if t in r.themes]


@routeur.post("/histoires", status_code=201)
def ajouter(s: S, r: Recit) -> dict[str, Any]:
    h = Histoire()
    _remplir(h, r)
    s.add(h)
    s.flush()
    return histoires.tout(s) | {"id": h.id}


@routeur.put("/histoires/{ident}")
def modifier(s: S, ident: int, r: Recit) -> dict[str, Any]:
    h = trouver(s, Histoire, ident, "Histoire")
    _remplir(h, r)
    s.flush()
    return histoires.tout(s) | {"id": h.id}


@routeur.delete("/histoires/{ident}")
def supprimer(s: S, ident: int) -> dict[str, Any]:
    s.delete(trouver(s, Histoire, ident, "Histoire"))
    s.flush()
    return histoires.tout(s)
