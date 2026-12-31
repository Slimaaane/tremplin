"""Tableau de bord, marché, notifications, révisions et exports."""

from __future__ import annotations

import asyncio
import json
import queue
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .. import entretien, export, notifs, sql_bac, stats
from .commun import S

routeur = APIRouter(tags=["pilotage"])


@routeur.get("/tableau")
def tableau(s: S) -> dict[str, Any]:
    return stats.tableau_de_bord(s)


@routeur.get("/marche")
def marche(s: S, familles: Annotated[list[str] | None, Query()] = None, region: bool = True) -> dict[str, Any]:
    return stats.marche(s, familles, region)


# ----------------------------------------------------------- notifications


@routeur.get("/notifications")
def lister(s: S) -> dict[str, Any]:
    return {"non_lues": notifs.non_lues(s), "notifications": notifs.lister(s)}


class Lues(BaseModel):
    ids: list[int] | None = None


@routeur.post("/notifications/lues")
def marquer(s: S, lues: Lues) -> dict[str, int]:
    notifs.marquer_lues(s, lues.ids)
    s.flush()
    return {"non_lues": notifs.non_lues(s)}


@routeur.get("/flux")
async def flux(requete: Request) -> StreamingResponse:
    """Événements en direct pour les onglets ouverts (Server-Sent Events)."""
    q = notifs.abonner()

    async def emettre():
        try:
            yield "retry: 5000\n\n"
            silence = 0
            while not await requete.is_disconnected():
                try:
                    evenement = q.get_nowait()
                    silence = 0
                    yield f"data: {json.dumps(evenement, ensure_ascii=False)}\n\n"
                except queue.Empty:
                    silence += 1
                    if silence % 20 == 0:
                        yield ": toujours là\n\n"
                    await asyncio.sleep(0.8)
        finally:
            notifs.desabonner(q)

    return StreamingResponse(emettre(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------- révisions


@routeur.get("/revision")
def cartes(s: S, theme: str | None = None) -> dict[str, Any]:
    return entretien.cartes(s, theme)


class Reponse(BaseModel):
    su: bool


@routeur.post("/revision/{question}")
def repondre(s: S, question: str, r: Reponse) -> dict[str, Any]:
    try:
        return entretien.repondre(s, question, r.su)
    except KeyError as e:
        raise HTTPException(404, "Question introuvable.") from e


@routeur.get("/dax")
def dax() -> dict[str, Any]:
    return entretien.dax()


@routeur.get("/sql")
def sql() -> dict[str, Any]:
    return {"exercices": sql_bac.exercices(), "tables": sql_bac.schema()}


class Requete(BaseModel):
    requete: str = Field(max_length=8000)
    exercice: str | None = None


@routeur.post("/sql")
def sql_executer(r: Requete) -> dict[str, Any]:
    """Avec un exercice : compare au résultat attendu. Sans exercice : exécute seulement."""
    if r.exercice is None:
        return {"resultat": sql_bac.executer(r.requete)}
    if r.exercice not in {e["id"] for e in sql_bac.EXERCICES}:
        raise HTTPException(404, "Exercice introuvable.")
    return sql_bac.corriger(r.exercice, r.requete)


@routeur.get("/sql/{exercice}/solution")
def sql_solution(exercice: str) -> dict[str, str]:
    if exercice not in {e["id"] for e in sql_bac.EXERCICES}:
        raise HTTPException(404, "Exercice introuvable.")
    return {"solution": sql_bac.solution(exercice)}


# ----------------------------------------------------------------- exports


def _fichier(contenu: bytes | str, nom: str, type_: str) -> Response:
    return Response(contenu, media_type=type_, headers={"Content-Disposition": f'attachment; filename="{nom}"', "Cache-Control": "no-store"})


@routeur.get("/export/powerbi.zip")
def powerbi(s: S) -> Response:
    return _fichier(export.powerbi(s), "tremplin_powerbi.zip", "application/zip")


@routeur.get("/export/candidatures.csv")
def candidatures_csv(s: S) -> Response:
    return _fichier(export.candidatures_csv(s), "candidatures.csv", "text/csv; charset=utf-8")


@routeur.get("/export/sauvegarde.zip")
def sauvegarde() -> Response:
    return _fichier(export.archive(), "tremplin_sauvegarde.zip", "application/zip")
