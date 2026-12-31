"""Réponses reçues : lecture, rattachement et validation du statut."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from .. import candidatures, reglages
from ..config import maintenant
from ..courriel import alertes, boite, classement, traitement
from ..modeles import Candidature, Courriel, Offre
from .commun import S, trouver

routeur = APIRouter(prefix="/courriels", tags=["courriels"])


@routeur.get("")
def lister(s: S) -> dict[str, Any]:
    recus = s.scalars(select(Courriel).where(Courriel.sens == "recu").order_by(Courriel.quand.desc()).limit(400)).all()
    regl = reglages.lire(s, "courriel")
    return {"courriels": [candidatures.courriel_en_dict(m) for m in recus], "actif": regl["actif"], "configure": bool(regl["adresse"]), "bilan": reglages.lire(s, "imap_bilan") or None}


@routeur.post("/relever")
def relever() -> dict[str, Any]:
    r = traitement.relever(manuel=True)
    if not r["ok"]:
        raise HTTPException(409, r["message"])
    return r


@routeur.get("/alertes")
def lire_alertes(s: S) -> dict[str, Any]:
    """Ce que les alertes ont apporté, et où en créer d'autres."""
    recues: dict[str, int] = {}
    for source, n in s.execute(select(Offre.source, func.count()).where(Offre.source.like("alerte:%")).group_by(Offre.source)):
        recues[alertes.nom(source)] = n
    regl = reglages.lire(s, "courriel")
    familles = reglages.lire(s, "recherche")["familles"]
    mots = [m for cle, m in (("data_analyst", "data analyst"), ("bi", "power bi"), ("analytics_engineer", "analytics engineer"), ("data_engineer", "data engineer"), ("business_analyst", "business analyst")) if cle in familles][:2]
    return {"actif": regl["alertes"], "boite": regl["actif"], "recues": recues, "total": sum(recues.values()), "recherches": alertes.recherches(mots or ["data analyst"])}


class Colle(BaseModel):
    de: str = Field("", max_length=300)
    sujet: str = Field("", max_length=300)
    corps: str = Field(min_length=10, max_length=30_000)
    candidature_id: int | None = None


@routeur.post("/coller", status_code=201)
def coller(s: S, c: Colle) -> dict[str, Any]:
    """Réponse copiée à la main : même analyse, sans connecter de boîte mail."""
    lecture = classement.classer(c.sujet, c.corps)
    adresse = c.de.strip().strip("<>")
    m = Courriel(message_id=f"<colle-{maintenant().timestamp():.0f}-{abs(hash(c.corps)) % 10**8}@sans-id>", sens="recu", de_adresse=adresse, sujet=c.sujet or "(sans objet)", corps=c.corps,
                 categorie=lecture.categorie, confiance=lecture.confiance, indices=lecture.indices, statut_propose=classement.STATUTS.get(lecture.categorie))
    s.add(m)
    s.flush()
    cible = c.candidature_id
    if cible is None:
        ouvertes = list(s.scalars(select(Candidature).where(Candidature.statut != "a_preparer")))
        lien = classement.rapprocher("", adresse, c.sujet, c.corps, m.quand, [], ouvertes, {})
        cible, m.rattachement = lien.candidature_id, {"points": lien.points, "raisons": lien.raisons, "autres": lien.autres}
    if cible is not None:
        traitement.rattacher(s, m, trouver(s, Candidature, cible, "Candidature"))
    s.flush()
    return candidatures.courriel_en_dict(m, True)


@routeur.get("/{ident}")
def detail(s: S, ident: int) -> dict[str, Any]:
    m = trouver(s, Courriel, ident, "Message")
    sortie = candidatures.courriel_en_dict(m, True)
    autres = [s.get(Candidature, i) for i in (m.rattachement or {}).get("autres", [])]
    return sortie | {"suggestions": [{"id": c.id, "entreprise": c.entreprise, "poste": c.poste} for c in autres if c]}


class Rattachement(BaseModel):
    candidature_id: int


@routeur.post("/{ident}/rattacher")
def rattacher(s: S, ident: int, r: Rattachement) -> dict[str, Any]:
    m, c = trouver(s, Courriel, ident, "Message"), trouver(s, Candidature, r.candidature_id, "Candidature")
    if m.candidature_id != c.id:
        m.traite = False
        traitement.rattacher(s, m, c)
    s.flush()
    return candidatures.courriel_en_dict(m, True)


class Decision(BaseModel):
    statut: Literal["entretien", "proposition", "acceptee", "refusee"] | None = None
    ignorer: bool = False


@routeur.post("/{ident}/decision")
def decider(s: S, ident: int, d: Decision) -> dict[str, Any]:
    """Valide ou écarte le statut proposé d'après le message."""
    m = trouver(s, Courriel, ident, "Message")
    if d.ignorer:
        m.traite = True
    else:
        traitement.appliquer(s, m, d.statut)
    s.flush()
    return candidatures.courriel_en_dict(m, True)


class Categorie(BaseModel):
    categorie: Literal["accuse", "refus", "entretien", "test", "proposition", "infos", "autre"]


@routeur.patch("/{ident}")
def corriger(s: S, ident: int, c: Categorie) -> dict[str, Any]:
    m = trouver(s, Courriel, ident, "Message")
    m.categorie, m.confiance, m.statut_propose = c.categorie, 100, classement.STATUTS.get(c.categorie)
    m.indices = ["Classé par toi"]
    m.traite = m.statut_propose is None or (m.candidature is not None and m.candidature.statut == m.statut_propose)
    s.flush()
    return candidatures.courriel_en_dict(m, True)


@routeur.delete("/{ident}")
def supprimer(s: S, ident: int) -> dict[str, bool]:
    """Retire le message de Tremplin. Il reste dans ta boîte mail."""
    m = trouver(s, Courriel, ident, "Message")
    m.categorie, m.candidature_id, m.corps, m.traite, m.sens = "autre", None, "", True, "ecarte"  # gardé vide pour ne pas revenir au prochain relevé
    return {"ok": True}


@routeur.post("/tester")
def tester(s: S) -> dict[str, Any]:
    regl = reglages.lire(s, "courriel")
    if not regl["adresse"]:
        raise boite.ErreurBoite("Renseigne ton adresse e-mail d'abord.")
    r = boite.tester(regl)
    return {"ok": not any(r.values()), **r}
