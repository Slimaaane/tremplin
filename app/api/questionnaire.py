"""Questionnaire guidé : chaque réponse est enregistrée tout de suite et renvoie l'état complet."""

from __future__ import annotations

import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import analyse, collecte, questionnaire
from ..competences import sans_accents
from ..profil import Certification, Texte
from ..sources.base import ErreurSource, client, json_de
from .commun import S, Seule

routeur = APIRouter(prefix="/questionnaire", tags=["questionnaire"])


def _apres(s, renoter: bool = True) -> dict[str, Any]:
    if renoter:
        collecte.renoter(s)
    return questionnaire.lire(s)


@routeur.get("")
def lire(s: S) -> dict[str, Any]:
    return questionnaire.lire(s)


class Mobilite(BaseModel):
    vehicule: bool = False
    demenager: bool = False


class Recherche(BaseModel):
    salaire_min: int | None = Field(None, ge=0, le=100_000)
    salaire_cible: int | None = Field(None, ge=0, le=100_000)
    teletravail: Literal["indifferent", "partiel", "frequent", "sur_site", "total"] | None = None
    mobilite: Mobilite | None = None
    regions: list[str] | None = None
    familles: list[str] | None = Field(None, min_length=1)
    contrats: list[Literal["CDI", "CDD", "Freelance", "Alternance", "Stage"]] | None = Field(None, min_length=1)
    entreprises_exclues: list[str] | None = Field(None, max_length=60)


@routeur.put("/recherche")
def recherche(s: Seule, r: Recherche) -> dict[str, Any]:
    if r.familles and set(r.familles) - analyse.FAMILLES.keys():
        raise HTTPException(422, "Métier inconnu.")
    if r.regions and set(r.regions) - analyse._communes()[1].keys():
        raise HTTPException(422, "Région inconnue.")
    questionnaire.repondre_recherche(s, r.model_dump(exclude_none=True))
    return _apres(s)


class Reponse(BaseModel):
    valeur: str = Field("", max_length=30)
    precision: Literal["", "environ", "plus"] = ""
    unite: Literal["", "minute", "heure", "jour", "semaine"] = ""
    apres: str = Field("", max_length=30)
    unite_apres: Literal["", "minute", "heure", "jour", "semaine"] = ""


class Chiffres(BaseModel):
    reponses: dict[str, Reponse] = {}
    texte: Texte | None = None
    action: Literal["enregistrer", "passer", "annuler"] = "enregistrer"


@routeur.post("/chiffres/{ident}/phrase")
def phrase(s: S, ident: str, c: Chiffres) -> Texte:
    """La réalisation avec tes chiffres, sans rien enregistrer."""
    t = questionnaire.proposer(s, ident, {k: v.model_dump() for k, v in c.reponses.items()})
    if t is None:
        raise HTTPException(404, "Cette réalisation n'existe plus.")
    return t


@routeur.put("/chiffres/{ident}")
def chiffres(s: Seule, ident: str, c: Chiffres) -> dict[str, Any]:
    if not questionnaire.repondre_chiffres(s, ident, {k: v.model_dump() for k, v in c.reponses.items()}, c.texte, c.action):
        raise HTTPException(404, "Cette réalisation n'existe plus.")
    return _apres(s, renoter=False)


class Activites(BaseModel):
    cles: list[str]
    textes: dict[Literal["relation", "donnees", "plateforme"], Texte] = {}


@routeur.put("/activites")
def activites(s: Seule, a: Activites) -> dict[str, Any]:
    questionnaire.repondre_activites(s, a.cles, dict(a.textes))
    return _apres(s)


class Outil(BaseModel):
    nom: str = Field(max_length=80)
    niveau: int | None = Field(None, ge=0, le=3)


@routeur.put("/outils")
def outil(s: Seule, o: Outil) -> dict[str, Any]:
    if not questionnaire.repondre_outil(s, o.nom, o.niveau):
        raise HTTPException(404, "Outil inconnu.")
    return _apres(s)


@routeur.post("/outils/reste")
def reste(s: Seule) -> dict[str, Any]:
    questionnaire.refuser_le_reste(s)
    return questionnaire.lire(s)


class Certifications(BaseModel):
    liste: list[Certification] = Field(max_length=20)


@routeur.put("/certifications")
def certifications(s: Seule, c: Certifications) -> dict[str, Any]:
    questionnaire.repondre_certifications(s, c.liste)
    return _apres(s)


class Anglais(BaseModel):
    niveau: str = Field(max_length=60)
    test: str = Field("", max_length=30)
    points: str = Field("", max_length=20)


@routeur.put("/anglais")
def anglais(s: Seule, a: Anglais) -> dict[str, Any]:
    questionnaire.repondre_anglais(s, a.niveau, a.test, a.points)
    return _apres(s)


class Liens(BaseModel):
    projets: dict[str, str] = {}
    site: str | None = Field(None, max_length=200)
    github: str | None = Field(None, max_length=200)
    motivation: Texte | None = None


@routeur.put("/liens")
def liens(s: Seule, v: Liens) -> dict[str, Any]:
    fautifs = [x for x in (*v.projets.values(), v.site or "", v.github or "") if x.strip() and not questionnaire.adresse(x)]
    if fautifs:
        raise HTTPException(422, f"« {fautifs[0][:60]} » n'est pas une adresse web.")
    questionnaire.repondre_liens(s, v.projets, v.site, v.github, v.motivation)
    return _apres(s, renoter=False)


@routeur.get("/depots")
def depots(s: S) -> dict[str, Any]:
    """Tes dépôts publics GitHub, demandés seulement quand tu cliques, et rapprochés de tes projets."""
    etat = questionnaire.lire(s)["liens"]
    compte = etat["github"].removeprefix("https://").removeprefix("www.").removeprefix("github.com/").strip("/").split("/")[0]
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", compte):
        raise HTTPException(409, "Ajoute d'abord l'adresse de ton GitHub.")
    with client() as c:
        try:
            lus = json_de(c, f"https://api.github.com/users/{compte}/repos", per_page=100, sort="updated")
        except ErreurSource as e:
            raise HTTPException(409, "GitHub n'a pas répondu pour ce compte. Vérifie l'adresse, ou colle tes liens à la main.") from e
    trouves = [{"nom": d["name"], "url": d["html_url"].removeprefix("https://"), "texte": d.get("description") or "", "langage": d.get("language") or "", "maj": d.get("pushed_at")}
               for d in lus if isinstance(d, dict) and not d.get("fork")]
    return {"depots": trouves, "propositions": {p["id"]: d for p in etat["projets"] if not p["lien"] and (d := _rapprocher(p["nom"], trouves))}}


def _rapprocher(projet: str, depots_: list[dict[str, str]]) -> str:
    """Le dépôt dont le nom partage le plus de mots avec le projet."""
    def mots(t: str) -> set[str]:
        return {m for m in "".join(x if x.isalnum() else " " for x in sans_accents(t).lower()).split() if len(m) > 3 and m not in ("projet", "project", "donnees", "data", "temps", "reel")}

    voulus = mots(projet)
    note, meilleur = max(((len(voulus & mots(f"{d['nom']} {d['texte']}")) + len(voulus & mots(d["nom"])), d["url"]) for d in depots_), default=(0, ""))
    return meilleur if note >= 2 else ""


class Etape(BaseModel):
    faite: bool = True


@routeur.put("/etapes/{cle}")
def etape(s: Seule, cle: str, v: Etape) -> dict[str, Any]:
    if cle not in dict(questionnaire.ETAPES):
        raise HTTPException(404, "Étape inconnue.")
    questionnaire.marquer(s, cle, v.faite)
    return questionnaire.lire(s)
