"""Candidatures, contacts, entretiens et fiches de préparation."""

from __future__ import annotations

import threading
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .. import candidatures, entretien, export, suivi
from ..config import iso, lire_date, maintenant
from ..modeles import Candidature, Cible, Contact, Courriel, Document, Entretien, Offre
from .commun import S, trouver

routeur = APIRouter(prefix="/candidatures", tags=["candidatures"])
TypeMessage = Literal["candidature", "relance", "remerciement", "invitation", "recruteur", "equipe", "cooptation", "debut", "confirmation", "creneaux", "delai", "negociation",
                      "acceptation", "decliner", "retour", "retrait"]
Statut = Literal["a_preparer", "envoyee", "relancee", "entretien", "proposition", "acceptee", "refusee", "sans_reponse", "retiree"]


def _date(texte: str | None, defaut=None):
    d = lire_date(texte)
    if texte and d is None:
        raise HTTPException(422, "Date illisible.")
    return d or defaut


@routeur.get("")
def lister(s: S) -> list[dict[str, Any]]:
    chargees = select(Candidature).options(selectinload(Candidature.courriels).load_only(Courriel.sens, Courriel.traite, Courriel.quand), selectinload(Candidature.entretiens))
    return [suivi.resume(c) for c in s.scalars(chargees.order_by(Candidature.maj_le.desc(), Candidature.id.desc()))]


class Nouvelle(BaseModel):
    offre_id: int | None = None
    entreprise: str = Field("", max_length=200)
    poste: str = Field("", max_length=300)
    lieu: str = Field("", max_length=200)
    url: str = Field("", max_length=2000)
    canal: str | None = None
    statut: Statut = "a_preparer"
    quand: str | None = None


@routeur.post("", status_code=201)
def creer(s: S, n: Nouvelle) -> dict[str, Any]:
    if n.offre_id is not None:
        offre = trouver(s, Offre, n.offre_id, "Offre")
        c, _ = suivi.creer(s, offre)
        for type_, champ in (("cv", "cv_id"), ("lettre", "lettre_id")):  # reprend les documents déjà faits pour cette offre
            if getattr(c, champ) is None:
                setattr(c, champ, s.scalar(select(Document.id).where(Document.offre_id == offre.id, Document.type == type_).order_by(Document.id.desc())))
    else:
        if not n.entreprise.strip() or not n.poste.strip():
            raise HTTPException(422, "Indique au moins l'entreprise et le poste.")
        c, _ = suivi.creer(s, None, entreprise=n.entreprise.strip(), poste=n.poste.strip(), lieu=n.lieu.strip(), url=n.url.strip())
    if n.canal:
        c.canal = n.canal
    if n.statut != c.statut and n.statut != "a_preparer":
        quand = _date(n.quand, maintenant())
        if n.statut != "envoyee":
            c.envoyee_le = quand
        suivi.changer_statut(s, c, n.statut, quand=quand)
    s.flush()
    return candidatures.complet(s, c)


@routeur.get("/lot")
def etat_lot(s: S) -> dict[str, Any]:
    """Favorites sans dossier, et avancement de leur préparation."""
    possibles, resumes = candidatures.favorites_sans_dossier(s)
    return {**candidatures.lot, "possibles": min(len(possibles), candidatures.MAX_LOT), "resumes": resumes}


@routeur.post("/lot", status_code=202)
def preparer_lot(s: S) -> dict[str, Any]:
    ids = candidatures.reserver_lot(s)
    if ids:
        threading.Thread(target=candidatures.preparer_lot, args=(ids,), daemon=True).start()
    return etat_lot(s)


@routeur.get("/{ident}")
def detail(s: S, ident: int) -> dict[str, Any]:
    return candidatures.complet(s, trouver(s, Candidature, ident, "Candidature"))


class Changement(BaseModel):
    entreprise: str | None = Field(None, min_length=1, max_length=200)
    poste: str | None = Field(None, min_length=1, max_length=300)
    lieu: str | None = None
    url: str | None = None
    email_contact: str | None = None
    canal: str | None = None
    notes: str | None = Field(None, max_length=20_000)
    cv_id: int | None = None
    lettre_id: int | None = None
    message: dict[str, str] | None = None
    relance_le: str | None = None
    envoyee_le: str | None = None


@routeur.patch("/{ident}")
def modifier(s: S, ident: int, m: Changement) -> dict[str, Any]:
    c, donnees = trouver(s, Candidature, ident, "Candidature"), m.model_dump(exclude_unset=True)
    for champ in ("relance_le", "envoyee_le"):
        if champ in donnees:
            setattr(c, champ, _date(donnees.pop(champ)))
    for champ, valeur in donnees.items():
        setattr(c, champ, valeur if valeur is not None or champ in ("cv_id", "lettre_id", "email_contact", "canal") else "")
    s.flush()
    return candidatures.complet(s, c)


class NouveauStatut(BaseModel):
    statut: Statut
    detail: str = Field("", max_length=2000)
    quand: str | None = None
    canal: str | None = None


@routeur.post("/{ident}/statut")
def changer_statut(s: S, ident: int, n: NouveauStatut) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    if n.canal:
        c.canal = n.canal
    suivi.changer_statut(s, c, n.statut, n.detail, _date(n.quand))
    s.flush()
    return candidatures.complet(s, c)


@routeur.post("/{ident}/annuler")
def annuler(s: S, ident: int) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    if not suivi.annuler_statut(s, c):
        raise HTTPException(409, "Il n'y a pas de changement de statut à annuler.")
    s.refresh(c)
    return candidatures.complet(s, c)


@routeur.delete("/{ident}")
def supprimer(s: S, ident: int) -> dict[str, bool]:
    s.delete(trouver(s, Candidature, ident, "Candidature"))
    return {"ok": True}


class Dossier(BaseModel):
    cv: bool = True
    lettre: bool = True
    ia: bool = False
    gabarit: str | None = None
    langue: str | None = None


@routeur.post("/{ident}/preparer")
def preparer(s: S, ident: int, d: Dossier) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    candidatures.preparer(s, c, d.model_dump())
    return candidatures.complet(s, c)


class Langue(BaseModel):
    langue: Literal["fr", "en"]


@routeur.post("/{ident}/langue")
def changer_langue(s: S, ident: int, choix: Langue) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    candidatures.changer_langue(s, c, choix.langue)
    return candidatures.complet(s, c)


@routeur.get("/{ident}/message")
def message(s: S, ident: int, type: TypeMessage = "candidature", langue: str | None = None) -> dict[str, Any]:
    return candidatures.message(s, trouver(s, Candidature, ident, "Candidature"), type, langue)


class Envoi(BaseModel):
    type: TypeMessage = "candidature"
    a: str = Field(max_length=300)
    sujet: str = Field(min_length=1, max_length=300)
    corps: str = Field(min_length=1, max_length=20_000)
    pieces: list[int] = Field([], max_length=5)


@routeur.post("/{ident}/envoyer")
def envoyer(s: S, ident: int, e: Envoi) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    candidatures.envoyer(s, c, e.type, e.a, e.sujet, e.corps, e.pieces)
    s.commit()  # l'e-mail est parti : le suivi doit être enregistré quoi qu'il arrive ensuite
    s.refresh(c)
    return candidatures.complet(s, c)


class Relance(BaseModel):
    detail: str = ""


@routeur.post("/{ident}/relancee")
def relancee(s: S, ident: int, r: Relance) -> dict[str, Any]:
    """Relance faite ailleurs (LinkedIn, téléphone, autre messagerie)."""
    c = trouver(s, Candidature, ident, "Candidature")
    suivi.marquer_relancee(s, c, "Relance faite", r.detail)
    return candidatures.complet(s, c)


class Ligne(BaseModel):
    titre: str = Field(min_length=1, max_length=200)
    detail: str = Field("", max_length=2000)


@routeur.post("/{ident}/journal", status_code=201)
def noter(s: S, ident: int, n: Ligne) -> dict[str, Any]:
    """Ce que tu as fait en dehors de Tremplin : message LinkedIn, appel, rencontre."""
    c = trouver(s, Candidature, ident, "Candidature")
    suivi.noter(s, c, "note", n.titre.strip(), n.detail.strip())
    s.refresh(c, ["evenements"])
    return candidatures.complet(s, c)


class Fiche(BaseModel):
    ia: bool = False


@routeur.post("/{ident}/fiche")
def fiche(s: S, ident: int, f: Fiche) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    c.fiche = entretien.fiche(s, c, f.ia)
    return c.fiche


# ---------------------------------------------------------------- contacts


class Personne(BaseModel):
    nom: str = Field(min_length=1, max_length=200)
    role: str = Field("", max_length=200)
    email: str = Field("", max_length=200)
    telephone: str = Field("", max_length=60)
    lien: str = Field("", max_length=500)


@routeur.post("/{ident}/contacts", status_code=201)
def ajouter_contact(s: S, ident: int, p: Personne) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    c.contacts.append(Contact(**p.model_dump()))
    if p.email and not c.email_contact:
        c.email_contact = p.email
    s.flush()
    return candidatures.complet(s, c)


@routeur.delete("/{ident}/contacts/{contact}")
def retirer_contact(s: S, ident: int, contact: int) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    c.contacts[:] = [k for k in c.contacts if k.id != contact]
    s.flush()
    return candidatures.complet(s, c)


# -------------------------------------------------------------- entretiens


class RendezVous(BaseModel):
    type: Literal["telephone", "visio", "sur_place", "test"] = "visio"
    debut: str
    duree_min: int = Field(45, ge=5, le=600)
    lieu: str = Field("", max_length=500)
    notes: str = Field("", max_length=10_000)
    bilan: str = Field("", max_length=10_000)


@routeur.post("/{ident}/entretiens", status_code=201)
def ajouter_entretien(s: S, ident: int, r: RendezVous) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    debut = _date(r.debut)
    if debut is None:
        raise HTTPException(422, "Indique la date et l'heure.")
    c.entretiens.append(Entretien(**r.model_dump(exclude={"debut"}), debut=debut))
    suivi.noter(s, c, "entretien", "Entretien planifié", r.lieu, prevu=r.debut)
    if c.statut in ("a_preparer", "envoyee", "relancee", "sans_reponse"):
        suivi.changer_statut(s, c, "entretien")
    for m in c.courriels:  # la date est notée : le message qui la proposait est traité
        m.traite = m.traite or m.statut_propose == "entretien"
    s.flush()
    return candidatures.complet(s, c)


@routeur.put("/{ident}/entretiens/{rdv}")
def modifier_entretien(s: S, ident: int, rdv: int, r: RendezVous) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    e = next((e for e in c.entretiens if e.id == rdv), None)
    if e is None:
        raise HTTPException(404, "Entretien introuvable.")
    debut = _date(r.debut, e.debut)
    if debut != e.debut:
        e.debut, e.rappel_envoye = debut, False
    for champ, valeur in r.model_dump(exclude={"debut"}).items():
        setattr(e, champ, valeur)
    s.flush()
    return candidatures.complet(s, c)


@routeur.delete("/{ident}/entretiens/{rdv}")
def retirer_entretien(s: S, ident: int, rdv: int) -> dict[str, Any]:
    c = trouver(s, Candidature, ident, "Candidature")
    c.entretiens[:] = [e for e in c.entretiens if e.id != rdv]
    s.flush()
    return candidatures.complet(s, c)


agenda = APIRouter(prefix="/agenda", tags=["agenda"])


@agenda.get("")
def lire_agenda(s: S) -> dict[str, Any]:
    entretiens = [candidatures.entretien_en_dict(e) for e in s.scalars(select(Entretien).order_by(Entretien.debut))]
    relances = [suivi.resume(c) for c in s.scalars(select(Candidature).where(Candidature.relance_le.is_not(None), Candidature.statut.in_(suivi.EN_ATTENTE)).order_by(Candidature.relance_le)) if not suivi.a_lire(c)]
    entreprises = [{"id": e.id, "nom": e.nom, "action": e.action, "relance_le": iso(e.relance_le)}
                   for e in s.scalars(select(Cible).where(Cible.relance_le.is_not(None), Cible.etat != "ecartee").order_by(Cible.relance_le))]
    return {"entretiens": entretiens, "relances": relances, "entreprises": entreprises}


@agenda.get("/tremplin.ics")
def ics(s: S, entretien_id: int | None = None) -> Response:
    requete = select(Entretien).order_by(Entretien.debut)
    if entretien_id is not None:
        requete = requete.where(Entretien.id == entretien_id)
    return Response(export.calendrier(list(s.scalars(requete))), media_type="text/calendar; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="entretiens.ics"'})
