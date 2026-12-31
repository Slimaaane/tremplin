"""Le plan mois par mois."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import plan
from .commun import S, Seule

routeur = APIRouter(prefix="/plan", tags=["plan"])


@routeur.get("")
def lire(s: S) -> dict[str, Any]:
    plan.commencer(s)
    return plan.construire(s)


class Etat(BaseModel):
    etat: Literal["fait", "ecartee", ""]


@routeur.put("/taches/{ident}")
def marquer(s: Seule, ident: str, e: Etat) -> dict[str, Any]:
    try:
        plan.marquer(s, ident, e.etat)
    except KeyError as x:
        raise HTTPException(404, "Cette étape n'existe plus.") from x
    return plan.construire(s)


class Nouvelle(BaseModel):
    phase: Literal["bases", "reseau", "vague", "signer"]
    titre: str = Field(min_length=1, max_length=200)


@routeur.post("/taches", status_code=201)
def ajouter(s: Seule, n: Nouvelle) -> dict[str, Any]:
    if not n.titre.strip():
        raise HTTPException(422, "Écris ce que tu veux faire.")
    plan.ajouter(s, n.phase, n.titre)
    return plan.construire(s)


@routeur.delete("/taches/{ident}")
def retirer(s: Seule, ident: str) -> dict[str, Any]:
    try:
        plan.retirer(s, ident)
    except KeyError as x:
        raise HTTPException(404, "Seules les étapes ajoutées par toi se suppriment.") from x
    return plan.construire(s)
