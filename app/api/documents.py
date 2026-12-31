"""CV et lettres."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import documents, systeme
from ..cv import latex
from ..modeles import Candidature, Document, Offre
from .commun import S, trouver

routeur = APIRouter(prefix="/documents", tags=["documents"])


class Creation(BaseModel):
    offre_id: int | None = None
    gabarit: str | None = None
    couleur: str | None = None
    langue: str | None = None
    ordre: str | None = None
    titre: str = ""
    accroche: str = ""
    disponibilite: bool = True
    projets_imposes: list[str] = []
    projets_exclus: list[str] = []
    ia: bool = False


@routeur.get("")
def lister(s: S, type: str | None = None, offre_id: int | None = None) -> list[dict[str, Any]]:
    requete = select(Document).order_by(Document.maj_le.desc(), Document.id.desc()).limit(200)
    if type:
        requete = requete.where(Document.type == type)
    if offre_id is not None:
        requete = requete.where(Document.offre_id == offre_id)
    return [documents.resume(d) for d in s.scalars(requete)]


@routeur.get("/gabarits")
def gabarits() -> dict[str, Any]:
    return {"gabarits": [{"cle": k, "nom": v} for k, v in latex.GABARITS.items()], "moteur": bool(latex.moteur()), "lanceur": systeme.TEXTES["lanceur"]}


def _contexte(s: Session, c: Creation) -> tuple[Offre | None, Candidature | None]:
    if c.offre_id is None:
        return None, None
    offre = trouver(s, Offre, c.offre_id, "Offre")
    return offre, s.scalar(select(Candidature).where(Candidature.offre_id == offre.id))


@routeur.post("/cv", status_code=201)
def creer_cv(s: S, c: Creation) -> dict[str, Any]:
    offre, candidature = _contexte(s, c)
    return documents.complet(documents.creer_cv(s, offre, c.model_dump(), candidature))


@routeur.post("/lettre", status_code=201)
def creer_lettre(s: S, c: Creation) -> dict[str, Any]:
    offre, candidature = _contexte(s, c)
    return documents.complet(documents.creer_lettre(s, offre, c.model_dump(), candidature))


@routeur.get("/{ident}")
def detail(s: S, ident: int) -> dict[str, Any]:
    d = trouver(s, Document, ident, "Document")
    offre = s.get(Offre, d.offre_id) if d.offre_id else None
    return documents.complet(d) | {"offre": {"id": offre.id, "titre": offre.titre, "entreprise": offre.entreprise, "langue": offre.langue} if offre else None}


class Modification(BaseModel):
    nom: str | None = Field(None, max_length=200)
    contenu: dict[str, Any] | None = None
    gabarit: str | None = None
    couleur: str | None = None
    latex: str | None = Field(None, max_length=200_000)


@routeur.patch("/{ident}")
def modifier(s: S, ident: int, m: Modification) -> dict[str, Any]:
    return documents.complet(documents.modifier(s, trouver(s, Document, ident, "Document"), m.model_dump(exclude_none=True)))


@routeur.delete("/{ident}")
def supprimer(s: S, ident: int) -> dict[str, bool]:
    documents.supprimer(s, trouver(s, Document, ident, "Document"))
    return {"ok": True}


@routeur.get("/{ident}/apercu.png")
def apercu(s: S, ident: int, requete: Request, page: int = 0, largeur: int = 1000) -> Response:
    d = trouver(s, Document, ident, "Document")
    fichier = documents.chemin(d)
    if fichier is None:
        raise HTTPException(404, "Le PDF n'existe plus. Régénère le document.")
    marque = f'"{fichier.stat().st_mtime_ns}-{page}-{largeur}"'
    if requete.headers.get("if-none-match") == marque:
        return Response(status_code=304)
    image = latex.apercu(fichier.read_bytes(), page, min(max(largeur, 200), 1800))
    return Response(image, media_type="image/png", headers={"ETag": marque, "Cache-Control": "no-cache"})


@routeur.get("/{ident}/fichier.pdf")
def pdf(s: S, ident: int, telecharger: bool = False) -> FileResponse:
    fichier = documents.chemin(trouver(s, Document, ident, "Document"))
    if fichier is None:
        raise HTTPException(404, "Le PDF n'existe plus. Régénère le document.")
    return FileResponse(fichier, media_type="application/pdf", filename=fichier.name, content_disposition_type="attachment" if telecharger else "inline")


@routeur.get("/{ident}/source.tex")
def source(s: S, ident: int) -> Response:
    d = trouver(s, Document, ident, "Document")
    nom = (d.fichier or f"{d.id}/document.pdf").split("/")[-1].removesuffix(".pdf")
    return Response(d.latex, media_type="application/x-tex", headers={"Content-Disposition": f'attachment; filename="{nom}.tex"'})
