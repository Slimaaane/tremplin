"""LinkedIn et portfolio : textes à copier, page à mettre en ligne soi-même."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse

from .. import profil
from ..vitrine import adresse, cible, linkedin, portfolio
from .commun import S, Seule

routeur = APIRouter(prefix="/vitrine", tags=["vitrine"])


@routeur.get("/linkedin")
def textes_linkedin(s: S, langue: Literal["fr", "en"] = "fr", email: bool = False) -> dict[str, Any]:
    return linkedin.textes(s, profil.lire(s), langue, email)


def _portfolio(s: S) -> dict[str, Any]:
    p = profil.lire(s)
    r = portfolio.lire(s, p)
    accroche = cible(s, p)
    return {
        "reglages": r.model_dump(), "intro_profil": accroche.texte.dans(r.langue) if accroche else "", "conseils": portfolio.conseils(p, r), "depot": portfolio.depot(p), "site": adresse(p.identite.site),
        "github": adresse(p.identite.github), "email": bool(p.identite.email), "couleurs": {k: v[0] for k, v in portfolio.COULEURS.items()},
        "projets": [{"id": x.id, "nom": x.nom.fr, "outils": x.stack, "lien": adresse(x.lien), "image": portfolio.chemin_image(x.id).exists()} for x in p.projets if x.actif and x.points],
    }


@routeur.get("/portfolio")
def lire_portfolio(s: S) -> dict[str, Any]:
    return _portfolio(s)


@routeur.put("/portfolio")
def regler_portfolio(s: Seule, r: portfolio.Reglages) -> dict[str, Any]:
    portfolio.ecrire(s, r)
    return _portfolio(s)


@routeur.get("/portfolio/page", response_class=HTMLResponse)
def voir_portfolio(s: S) -> HTMLResponse:
    return HTMLResponse(portfolio.page(s, apercu=True), headers={"Cache-Control": "no-store"})


@routeur.get("/portfolio/images/{nom}.webp")
def voir_image(nom: str) -> FileResponse:
    try:
        image = portfolio.chemin_image(nom)
    except portfolio.ErreurImage as e:
        raise HTTPException(404, str(e)) from e
    if not image.exists():
        raise HTTPException(404, "Aucune image pour ce projet.")
    return FileResponse(image, media_type="image/webp", headers={"Cache-Control": "no-store"})


@routeur.put("/portfolio/images/{nom}")
async def ajouter_image(s: S, nom: str, requete: Request) -> dict[str, bool]:
    if nom not in {x.id for x in profil.lire(s).projets}:
        raise HTTPException(404, "Projet introuvable.")
    octets = b""
    async for morceau in requete.stream():
        octets += morceau
        if len(octets) > portfolio.MAX_IMAGE:
            raise HTTPException(413, "Image trop lourde : 15 Mo au maximum.")
    try:
        portfolio.poser_image(nom, octets)
    except portfolio.ErreurImage as e:
        raise HTTPException(422, str(e)) from e
    return {"ok": True}


@routeur.delete("/portfolio/images/{nom}")
def retirer_image(nom: str) -> dict[str, bool]:
    try:
        portfolio.retirer_image(nom)
    except portfolio.ErreurImage as e:
        raise HTTPException(404, str(e)) from e
    return {"ok": True}


@routeur.get("/portfolio/site.zip")
def telecharger(s: S) -> Response:
    return Response(portfolio.archive(s), media_type="application/zip", headers={"Content-Disposition": 'attachment; filename="portfolio.zip"', "Cache-Control": "no-store"})
