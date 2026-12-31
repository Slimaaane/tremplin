"""Candidature complète : dossier, messages, envoi."""

from __future__ import annotations

import logging
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import calendrier, documents, notifs, offres, profil, reglages, suivi
from .config import iso, maintenant
from .courriel import boite
from .courriel.classement import LIBELLES, rendez_vous
from .cv import lettre, messages
from .db import ouvrir
from .modeles import Candidature, Cible, Courriel, Document, Entretien, Offre

log = logging.getLogger("tremplin.candidatures")


def _langue(s: Session, c: Candidature) -> str:
    """Celle du dossier déjà prêt, pour que CV, lettre et messages aillent ensemble ; sinon celle de tes réglages."""
    piece = s.get(Document, c.cv_id or 0) or s.get(Document, c.lettre_id or 0)
    return piece.langue if piece else documents.langue_voulue(s, c.offre)


def _pieces() -> tuple:
    return ("cv", documents.creer_cv), ("lettre", documents.creer_lettre)


def _les_siens(c: Candidature):
    """Documents faits pour cette candidature, ou pour la même offre depuis « CV et lettres »."""
    return (Document.candidature_id == c.id) | ((Document.offre_id == c.offre_id) & (Document.offre_id.is_not(None)))


def message(s: Session, c: Candidature, type_: str, langue: str | None = None) -> dict[str, Any]:
    """Brouillon à relire : candidature, relance, remerciement, ou l'un des modèles de messages."""
    p, langue = profil.lire(s), langue or _langue(s, c)
    if type_ in messages.GENRES:
        prochain = next((e for e in c.entretiens if e.debut > maintenant()), None)
        return messages.rediger(p, type_, messages.Sujet(
            c.entreprise, c.poste, c.envoyee_le, c.offre.debut if c.offre else None, (prochain.debut, prochain.type) if prochain else None,
            reglages.lire(s, "recherche")["salaire_cible"]), langue)
    if type_ == "relance":
        return lettre.message_relance(p, c, langue, c.nb_relances + 1)
    if type_ == "remerciement":
        return lettre.message_remerciement(p, c, langue)
    return lettre.message_candidature(p, c.offre, c.poste, c.entreprise, langue, c.lettre_id is not None, bool(c.spontanee))


def preparer(s: Session, c: Candidature, options: dict[str, Any]) -> None:
    """Dossier en un clic : CV adapté, lettre et brouillon d'e-mail. Refaire une pièce garde le style de la précédente."""
    demandes, langue = {k: v for k, v in options.items() if v is not None}, _langue(s, c)
    for type_, creer in _pieces():
        if demandes.get(type_, True):
            precedent = s.get(Document, getattr(c, f"{type_}_id") or 0)
            creer(s, c.offre, {"langue": langue} | (documents.choix(precedent) if precedent else {}) | demandes, c)
    c.message = message(s, c, "candidature")
    suivi.noter(s, c, "dossier", "Dossier préparé", "CV" + (" et lettre" if options.get("lettre", True) else ""))


def changer_langue(s: Session, c: Candidature, langue: str) -> None:
    """Passe CV, lettre et message en français ou en anglais.

    Une version déjà faite dans cette langue est reprise telle quelle, avec tes retouches. L'autre reste dans la liste des versions."""
    automatique, change = message(s, c, "candidature"), False
    for type_, creer in _pieces():
        actuelle = s.get(Document, getattr(c, f"{type_}_id") or 0)
        if actuelle is None or actuelle.langue == langue:
            continue
        deja = s.scalar(select(Document).where(_les_siens(c), Document.type == type_, Document.langue == langue).order_by(Document.maj_le.desc(), Document.id.desc()).limit(1))
        if deja:
            setattr(c, f"{type_}_id", deja.id)
        else:
            creer(s, c.offre, documents.choix(actuelle) | {"langue": langue}, c)
        change = True
    if not change:
        return
    ancien = dict(c.message or {})
    c.message = message(s, c, "candidature", langue)
    garde = f"Message précédent, gardé ici :\n{ancien['corps']}" if ancien.get("corps") and ancien["corps"] != automatique["corps"] else ""
    suivi.noter(s, c, "dossier", f"Dossier passé en {'anglais' if langue == 'en' else 'français'}", garde)


# ------------------------------------------- dossiers de toutes les favorites


MAX_LOT = 20
_un_lot = threading.Lock()
lot: dict[str, Any] = {"en_cours": False, "fait": 0, "total": 0, "nom": "", "echecs": []}


def favorites_sans_dossier(s: Session) -> tuple[list[Offre], int]:
    """Favorites ouvertes et sans candidature, les meilleures d'abord ; à part, celles dont seul le résumé est connu."""
    prises = select(Candidature.offre_id).where(Candidature.offre_id.is_not(None))
    libres = s.scalars(select(Offre).where(Offre.etat == "favorite", Offre.active.is_(True), Offre.doublon_de.is_(None), Offre.id.not_in(prises)).order_by(Offre.score.desc(), Offre.id)).all()
    return [o for o in libres if not o.resume_seul], sum(o.resume_seul for o in libres)


def reserver_lot(s: Session) -> list[int]:
    """Les offres à préparer maintenant ; vide si un lot tourne déjà."""
    ids = [o.id for o in favorites_sans_dossier(s)[0]][:MAX_LOT]
    with _un_lot:
        if lot["en_cours"] or not ids:
            return []
        lot.update(en_cours=True, fait=0, total=len(ids), nom="", echecs=[])
    return ids


def preparer_lot(ids: list[int]) -> None:
    """CV, lettre et message pour chaque offre, l'une après l'autre. Rien n'est envoyé, et une erreur n'arrête pas les suivantes."""
    prets: list[str] = []
    try:
        for ident in ids:
            try:
                with ouvrir() as s:
                    offre = s.get(Offre, ident)
                    lot["nom"] = offre.entreprise or offre.titre
                    c, neuve = suivi.creer(s, offre)
                    if neuve:
                        preparer(s, c, {})
                prets.append(lot["nom"])
            except Exception:
                log.exception("Dossier impossible pour l'offre %s", ident)
                lot["echecs"].append(lot["nom"])
            lot["fait"] += 1
            notifs.diffuser("candidatures")
        if prets:
            with ouvrir() as s:
                notifs.creer(s, "dossier", f"{len(prets)} dossiers prêts à relire" if len(prets) > 1 else f"Dossier prêt à relire : {prets[0]}",
                             (", ".join(prets[:6]) + ("…" if len(prets) > 6 else "") + ". " if len(prets) > 1 else "") + "Rien n'est envoyé.", "/candidatures")
    finally:
        lot["en_cours"] = False
        notifs.diffuser("candidatures")


def envoyer(s: Session, c: Candidature, type_: str, a: str, sujet: str, corps: str, pieces: list[int]) -> Courriel:
    """Envoie l'e-mail depuis ta boîte puis met le suivi à jour."""
    regl = reglages.lire(s, "courriel")
    if not regl["adresse"]:
        raise boite.ErreurBoite("Renseigne ta boîte mail dans Réglages.")
    fichiers = []
    for ident in pieces:
        d = s.get(Document, ident)
        f = documents.chemin(d) if d else None
        if f is None:
            raise boite.ErreurBoite("Une pièce jointe est introuvable. Régénère le document.")
        fichiers.append((f.name, f.read_bytes()))
    precedent = next((m.message_id for m in c.courriels if not m.message_id.endswith("@sans-id>")), None) if type_ != "candidature" else None
    regl = {**regl, "nom": regl["nom"] or profil.lire(s).nom_complet()}
    ident = boite.envoyer(regl, a, sujet, corps, fichiers, precedent)
    m = Courriel(message_id=ident, sens="envoye", de_nom=regl["nom"], de_adresse=regl["adresse"], a_adresse=a, sujet=sujet, corps=corps, categorie="autre", candidature_id=c.id, traite=True)
    s.add(m)
    s.flush()
    if type_ == "relance":
        suivi.marquer_relancee(s, c, "Relance envoyée par e-mail", sujet)
    elif type_ == "candidature":
        c.canal, c.email_contact = "email", a
        if c.statut == "a_preparer":
            suivi.changer_statut(s, c, "envoyee", f"Par e-mail à {a}")
    else:
        suivi.noter(s, c, "courriel_envoye", "E-mail envoyé", sujet)
    return m


def courriel_en_dict(m: Courriel, complet: bool = False) -> dict[str, Any]:
    c = m.candidature
    sortie = {
        "id": m.id, "sens": m.sens, "de_nom": m.de_nom, "de_adresse": m.de_adresse, "a_adresse": m.a_adresse, "sujet": m.sujet, "quand": iso(m.quand),
        "categorie": m.categorie, "categorie_nom": LIBELLES.get(m.categorie, "Autre"), "confiance": m.confiance, "traite": m.traite, "statut_propose": m.statut_propose,
        "extrait": " ".join(m.corps.split())[:180], "candidature": {"id": c.id, "entreprise": c.entreprise, "poste": c.poste, "statut": c.statut} if c else None,
    }
    if not complet:
        return sortie
    rdv = rendez_vous(m.sujet, m.corps, m.quand) if m.sens == "recu" and m.categorie in ("entretien", "test") else None
    if rdv:
        rdv["note"] = any(abs((e.debut - rdv["debut"]).total_seconds()) < 3600 for e in c.entretiens) if c else False
        rdv["debut"] = iso(rdv["debut"])
        rdv["type"] = "test" if m.categorie == "test" else rdv["type"]
    return sortie | {"corps": m.corps, "indices": m.indices, "rattachement": m.rattachement, "rendez_vous": rdv}


def entretien_en_dict(e: Entretien) -> dict[str, Any]:
    return {"id": e.id, "candidature_id": e.candidature_id, "entreprise": e.candidature.entreprise, "poste": e.candidature.poste, "type": e.type, "debut": iso(e.debut),
            "duree_min": e.duree_min, "lieu": e.lieu, "notes": e.notes, "bilan": e.bilan, "passe": e.debut < maintenant()}


def complet(s: Session, c: Candidature) -> dict[str, Any]:
    docs = s.scalars(select(Document).where(_les_siens(c)).order_by(Document.cree_le.desc(), Document.id.desc())).all()
    dispo = offres.disponibilite(s)
    return suivi.resume(c) | {
        "notes": c.notes, "message": c.message, "fiche": c.fiche, "langue": _langue(s, c),
        "offre": offres.resume(c.offre, dispo=dispo) | {"disponible": calendrier.dire_mois(dispo) if dispo else None, "url_postuler": c.offre.url_postuler or c.offre.url, "url": c.offre.url} if c.offre else None,
        "evenements": [{"id": e.id, "type": e.type, "quand": iso(e.quand), "titre": e.titre, "detail": e.detail, "meta": e.meta} for e in c.evenements],
        "contacts": [{"id": k.id, "nom": k.nom, "role": k.role, "email": k.email, "telephone": k.telephone, "lien": k.lien} for k in c.contacts],
        "entretiens": [entretien_en_dict(e) for e in c.entretiens],
        "courriels": [courriel_en_dict(m, True) for m in c.courriels],
        "documents": [documents.resume(d) for d in docs],
        "reponses": [r.model_dump() for r in profil.lire(s).reponses], "modeles": [m for m in messages.pour_statut(c.statut) if not (c.spontanee and m["genre"] == "debut")],
        "cible": s.scalar(select(Cible.id).where(Cible.cle == profil.cle_entreprise(c.entreprise))),
    }
