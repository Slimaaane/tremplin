"""Offres : recherche, détail, import et collecte."""

from __future__ import annotations

import threading
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import analyse, collecte, notifs, offres, profil, reglages, score
from ..config import iso
from ..courriel import alertes
from ..modeles import Candidature, Collecte, Offre
from ..sources import importeur
from ..sources.base import ErreurSource, OffreBrute
from .commun import S, trouver

routeur = APIRouter(prefix="/offres", tags=["offres"])


class Filtres(BaseModel):
    q: str = Field("", max_length=200)
    etat: Literal["actives", "nouvelles", "favorites", "masquees", "fermees", "importees", "alertes"] = "actives"
    criteres: bool = False
    familles: list[str] = []
    contrats: list[str] = []
    teletravail: list[str] = []
    score_min: int | None = None
    experience_max: float | None = None
    distance_max: int | None = None
    age_max: int | None = Field(None, ge=1, le=3650)
    salaire: bool = False
    jeunes: bool = False  # ouvertes aux jeunes diplômés
    compatible: bool = False  # début en accord avec ta disponibilité
    sans_candidature: bool = False
    tri: Literal["score", "date", "distance", "ajout"] = "score"
    page: int = Field(1, ge=1)
    par_page: int = Field(40, ge=1, le=100)


@routeur.get("")
def lister(s: S, f: Annotated[Filtres, Query()]) -> dict[str, Any]:
    return offres.chercher(s, f.model_dump())


@routeur.get("/collecte")
def etat_collecte(s: S) -> dict[str, Any]:
    passages = s.scalars(select(Collecte).where(Collecte.fin.is_not(None)).order_by(Collecte.id.desc()).limit(8)).all()
    return {**collecte.avancement, "passages": [
        {"id": p.id, "debut": iso(p.debut), "fin": iso(p.fin), "lues": p.lues, "retenues": p.retenues, "nouvelles": p.nouvelles, "detail": p.detail if i == 0 else None}
        for i, p in enumerate(passages)]}


def _collecter() -> None:
    try:
        collecte.lancer()
    finally:
        notifs.diffuser("offres")


@routeur.post("/collecte", status_code=202)
def collecter() -> dict[str, bool]:
    if not collecte.avancement["en_cours"]:
        threading.Thread(target=_collecter, daemon=True).start()
    return {"ok": True}


class Import(BaseModel):
    url: str = Field("", max_length=2000)
    texte: str = Field("", max_length=80_000)
    titre: str = Field("", max_length=300)
    entreprise: str = Field("", max_length=200)
    lieu: str = Field("", max_length=200)


def _garder_connu(o: Offre, b: OffreBrute) -> None:
    """Ce que l'alerte disait et que le texte de l'annonce ne répète pas toujours."""
    b.salaire_texte, b.contrat, b.teletravail = b.salaire_texte or o.salaire_texte, b.contrat or o.contrat or "", b.teletravail or o.teletravail
    b.publiee_le = b.publiee_le or o.publiee_le


@routeur.post("/import", status_code=201)
def importer(s: S, i: Import) -> dict[str, Any]:
    """Par lien (la page est lue une fois) ou par texte collé."""
    if len(i.texte.strip()) >= 80:
        brute = importeur.depuis_texte(i.texte, i.titre, i.entreprise, i.lieu, i.url)
    elif i.url:
        brute = importeur.depuis_lien(i.url, reglages.lire(s, "entreprises"))
        brute.titre, brute.entreprise = i.titre or brute.titre, i.entreprise or brute.entreprise
        brute.lieux = [i.lieu] if i.lieu else brute.lieux
    else:
        raise ErreurSource("Colle le lien de l'offre ou son texte complet.")
    if not brute.titre:
        raise ErreurSource("Je n'ai pas trouvé l'intitulé du poste. Ajoute-le.")
    recue = alertes.retrouver(s, i.url or brute.url)
    if recue:  # déjà arrivée par une alerte mail : on la complète
        brute.source, brute.ref, brute.url = recue.source, recue.ref_externe, recue.url
        _garder_connu(recue, brute)
        recue.manuelle = True
    offre, neuve = collecte.enregistrer(s, brute, reglages.lire(s, "recherche"), profil.lire(s).niveaux(), filtrer=False)
    offre.manuelle, offre.doublon_de = True, None  # une offre ajoutée à la main doit toujours s'afficher
    if offre.etat == "masquee":
        offre.etat = "nouvelle"
    return {"id": offre.id, "nouvelle": neuve, "titre": offre.titre, "entreprise": offre.entreprise, "lieu": offre.lieu, "score": offre.score}


@routeur.get("/{ident}")
def detail(s: S, ident: int) -> dict[str, Any]:
    return offres.complet(s, trouver(s, Offre, ident, "Offre"))


class Changement(BaseModel):
    etat: Literal["nouvelle", "vue", "favorite", "masquee"] | None = None
    titre: str | None = Field(None, min_length=2, max_length=300)
    entreprise: str | None = Field(None, max_length=200)
    lieu: str | None = Field(None, max_length=200)
    contrat: str | None = None
    active: bool | None = None
    texte: str | None = Field(None, min_length=80, max_length=80_000)  # l'annonce entière, collée depuis le site


@routeur.patch("/{ident}")
def modifier(s: S, ident: int, c: Changement) -> dict[str, Any]:
    o, recherche = trouver(s, Offre, ident, "Offre"), reglages.lire(s, "recherche")
    if c.etat:
        o.etat = c.etat
    if c.active is not None:
        o.active = c.active
    if c.texte:
        brute = importeur.depuis_texte(c.texte, o.titre, o.entreprise, o.lieu, o.url)
        _garder_connu(o, brute)
        collecte.remplir(o, brute, recherche)
        o.manuelle = True
        score.appliquer(o, profil.lire(s).niveaux(), recherche)
    if any(x is not None for x in (c.titre, c.entreprise, c.lieu, c.contrat)):
        if c.titre:
            o.titre = c.titre.strip()
            o.famille = analyse.famille(o.titre, o.competences) or o.famille
        if c.entreprise is not None:
            o.entreprise = c.entreprise.strip()
        if c.contrat is not None:
            o.contrat = c.contrat or None
        if c.lieu is not None:
            z = analyse.lieu(c.lieu)
            o.lieu, o.ville, o.departement, o.region, o.pays = c.lieu.strip(), z["ville"], z["departement"], z["region"], z["pays"]
            o.lat, o.lon = z["lat"], z["lon"]
            o.distance_km = analyse.distance_km(o.lat, o.lon, recherche["domicile"])
        score.appliquer(o, profil.lire(s).niveaux(), recherche)
        for candidature in o.candidatures:
            candidature.poste, candidature.entreprise = o.titre, o.entreprise
    s.flush()
    return offres.complet(s, o)


@routeur.delete("/{ident}")
def supprimer(s: S, ident: int) -> dict[str, bool]:
    """Seulement pour une offre ajoutée à la main et sans candidature ; les autres se masquent."""
    o = trouver(s, Offre, ident, "Offre")
    if o.source != "import" or s.scalar(select(Candidature.id).where(Candidature.offre_id == ident)):
        raise HTTPException(409, "Cette offre ne peut pas être supprimée. Masque-la plutôt.")
    s.delete(o)
    return {"ok": True}
