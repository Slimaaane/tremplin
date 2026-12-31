"""Entreprises suivies, programmes jeunes diplômés et candidatures spontanées."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import candidatures, cibles, registre
from ..config import lire_date
from ..modeles import Cible
from .commun import S, trouver

routeur = APIRouter(prefix="/cibles", tags=["entreprises suivies"])


@routeur.get("")
def lister(s: S) -> dict[str, Any]:
    return cibles.lister(s)


class Nouvelle(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    site: str = Field("", max_length=500)


@routeur.post("", status_code=201)
def suivre(s: S, n: Nouvelle) -> dict[str, Any]:
    if not n.nom.strip():
        raise HTTPException(422, "Indique le nom de l'entreprise.")
    return cibles.complet(s, cibles.creer(s, n.nom, _adresse(n.site)))


def _adresse(url: str) -> str:
    url = url.strip()
    if url and not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    return url


@routeur.post("/programmes/{ident}", status_code=201)
def suivre_programme(s: S, ident: str) -> dict[str, Any]:
    e = cibles.suivre_programme(s, ident)
    if e is None:
        raise HTTPException(404, "Programme introuvable.")
    return cibles.complet(s, e)


@routeur.get("/{ident}")
def detail(s: S, ident: int) -> dict[str, Any]:
    return cibles.complet(s, trouver(s, Cible, ident, "Entreprise"))


class Personne(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    role: str = Field("", max_length=200)
    email: str = Field("", max_length=200)
    lien: str = Field("", max_length=500)
    note: str = Field("", max_length=1000)


class Changement(BaseModel):
    nom: str | None = Field(None, min_length=1, max_length=200)
    etat: Literal["a_contacter", "contactee", "echange", "ecartee"] | None = None
    site: str | None = Field(None, max_length=500)
    action: str | None = Field(None, max_length=300)
    relance_le: str | None = None
    notes: str | None = Field(None, max_length=20_000)
    contacts: list[Personne] | None = Field(None, max_length=50)


@routeur.patch("/{ident}")
def modifier(s: S, ident: int, m: Changement) -> dict[str, Any]:
    e, donnees = trouver(s, Cible, ident, "Entreprise"), m.model_dump(exclude_unset=True)
    if "relance_le" in donnees:
        texte = donnees.pop("relance_le")
        if texte and lire_date(texte) is None:
            raise HTTPException(422, "Date illisible.")
        e.relance_le = lire_date(texte)
    if etat := donnees.pop("etat", None):
        cibles.changer_etat(e, etat)
    if (nom := donnees.pop("nom", None)) and nom.strip() != e.nom:
        autre = cibles.trouver(s, nom)
        if autre and autre.id != e.id:
            raise HTTPException(409, f"Tu suis déjà {autre.nom}.")
        e.nom, e.cle = nom.strip(), cibles.cle_entreprise(nom)
    if donnees.get("site"):
        donnees["site"] = _adresse(donnees["site"])
    for champ, valeur in donnees.items():
        setattr(e, champ, valeur if valeur is not None else [] if champ == "contacts" else "")
    s.flush()
    return cibles.complet(s, e)


@routeur.delete("/{ident}")
def oublier(s: S, ident: int) -> dict[str, bool]:
    s.delete(trouver(s, Cible, ident, "Entreprise"))
    return {"ok": True}


class Note(BaseModel):
    texte: str = Field(min_length=1, max_length=2000)


@routeur.post("/{ident}/journal", status_code=201)
def noter(s: S, ident: int, n: Note) -> dict[str, Any]:
    e = trouver(s, Cible, ident, "Entreprise")
    cibles.noter(e, n.texte.strip())
    s.flush()
    return cibles.complet(s, e)


@routeur.get("/{ident}/registre")
def chercher_registre(s: S, ident: int, q: str = "") -> list[dict[str, Any]]:
    """Le nom part vers recherche-entreprises.api.gouv.fr, un service public, et rien d'autre."""
    e = trouver(s, Cible, ident, "Entreprise")
    return registre.chercher(q.strip() or e.nom)


class Rattachement(BaseModel):
    siren: str = Field(pattern=r"^\d{9}$")


@routeur.put("/{ident}/registre")
def rattacher(s: S, ident: int, r: Rattachement) -> dict[str, Any]:
    e = trouver(s, Cible, ident, "Entreprise")
    cibles.rattacher(e, r.siren)
    s.flush()
    return cibles.complet(s, e)


@routeur.get("/{ident}/message")
def message(s: S, ident: int, genre: Literal["invitation", "recruteur", "equipe", "cooptation"], langue: Literal["fr", "en"] = "fr") -> dict[str, Any]:
    return cibles.message(s, trouver(s, Cible, ident, "Entreprise"), genre, langue)


class Spontanee(BaseModel):
    poste: str = Field(min_length=2, max_length=200)


@routeur.post("/{ident}/spontanee", status_code=201)
def spontanee(s: S, ident: int, p: Spontanee) -> dict[str, Any]:
    """Prépare la candidature dans Tremplin. Rien n'est envoyé."""
    c, _ = cibles.spontanee(s, trouver(s, Cible, ident, "Entreprise"), p.poste)
    s.flush()
    return candidatures.complet(s, c)
