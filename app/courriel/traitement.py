"""Passage de la boîte mail : filtre, classe, rattache et prévient."""

from __future__ import annotations

import logging
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ia, notifs, reglages, suivi
from ..analyse import de
from ..config import iso, maintenant
from ..db import ouvrir
from ..modeles import Candidature, Courriel
from . import alertes, boite
from . import classement as cl

log = logging.getLogger("tremplin.courriel")
_verrou = threading.Lock()


def _filtre(candidatures: list[Candidature], envoyes: dict[str, int], mon_adresse: str, lire_alertes: bool = True):
    """Décide sur les en-têtes seuls si un message peut concerner une candidature."""
    noms = [n for c in candidatures for n in cl._noms_entreprise(c.entreprise)]
    adresses = {c.email_contact.lower() for c in candidatures if c.email_contact} | {k.email.lower() for c in candidatures for k in c.contacts if k.email}

    def garder(m: boite.Message) -> bool:
        if m.de_adresse.lower() == mon_adresse.lower():
            return False
        m.site = alertes.site(m.de_adresse) if lire_alertes and m.quand > maintenant() - suivi.timedelta(days=alertes.FRAICHEUR) else None
        if cl.est_alerte(m.sujet):
            return bool(m.site)
        if m.de_adresse.lower() in adresses or any(r in envoyes for r in m.references) or cl.vient_d_un_ats(m.de_adresse):
            return True
        entete = f" {cl.cle(f'{m.de_nom} {m.sujet}')} "
        racine = cl.cle(cl.domaine(m.de_adresse).rsplit('.', 1)[0]).replace(" ", "")
        if any(f" {n} " in entete or n.replace(" ", "") in racine for n in noms):
            return True
        # Un message personnel peut avoir un objet neutre : on lit son contenu, sauf envoi en nombre.
        return cl.parle_emploi(m.sujet) or not m.masse or bool(m.site)

    return garder


def traiter(s: Session, m: boite.Message, candidatures: list[Candidature], envoyes: dict[str, int], regl: dict[str, Any]) -> Courriel | None:
    """Classe un message ; ne garde en base que ce qui concerne une candidature."""
    if s.scalar(select(Courriel.id).where(Courriel.message_id == m.message_id)):
        return None
    if cl.est_alerte(m.sujet, m.corps):
        return None
    lecture = cl.classer(m.sujet, m.corps)
    lien = cl.rapprocher(m.de_nom, m.de_adresse, m.sujet, m.corps, m.quand, m.references, candidatures, envoyes)
    concerne = lien.candidature_id is not None
    emploi = cl.vient_d_un_ats(m.de_adresse) or cl.parle_emploi(f"{m.sujet} {m.corps[:1500]}")
    if not concerne and (lecture.categorie == "autre" or not emploi or (m.masse and lecture.categorie not in ("refus", "accuse", "entretien", "test"))):
        return None
    if lecture.confiance < 60 and concerne and reglages.lire(s, "ia").get("courriels"):
        try:
            avis = ia.classer_courriel(s, m.sujet, m.corps)
            lecture = cl.Lecture(avis.categorie, 80, [avis.raison])
        except ia.IndisponibleIA as e:
            log.info("Classement par IA indisponible : %s", e)
    c = Courriel(
        message_id=m.message_id, sens="recu", de_nom=m.de_nom, de_adresse=m.de_adresse, a_adresse=m.a_adresse, sujet=m.sujet, corps=m.corps, quand=m.quand,
        categorie=lecture.categorie, confiance=lecture.confiance, indices=lecture.indices, candidature_id=lien.candidature_id,
        rattachement={"points": lien.points, "raisons": lien.raisons, "autres": lien.autres}, statut_propose=cl.STATUTS.get(lecture.categorie),
    )
    s.add(c)
    s.flush()
    if lien.candidature_id:
        rattacher(s, c, s.get(Candidature, lien.candidature_id), regl["maj_auto"] and lecture.confiance >= 85 and lien.points >= 60)
    elif lecture.categorie not in ("accuse", "autre"):
        _notifier(s, c, None)
    return c


def rattacher(s: Session, c: Courriel, candidature: Candidature, appliquer_statut: bool = False) -> None:
    c.candidature_id = candidature.id
    suivi.noter(s, candidature, "courriel_recu", cl.LIBELLES[c.categorie] if c.categorie != "autre" else "E-mail reçu", c.sujet, c.quand, courriel_id=c.id)
    if c.categorie not in ("accuse", "autre"):
        candidature.premiere_reponse_le = min(filter(None, (candidature.premiere_reponse_le, c.quand)))
    if c.statut_propose in (None, candidature.statut) or candidature.statut in ("acceptee", "retiree"):
        c.traite = True
    elif appliquer_statut:
        appliquer(s, c)
    _notifier(s, c, candidature)


def appliquer(s: Session, c: Courriel, statut: str | None = None) -> None:
    """Valide la proposition de statut d'un e-mail."""
    candidature = s.get(Candidature, c.candidature_id) if c.candidature_id else None
    cible = statut or c.statut_propose
    if candidature and cible:
        suivi.changer_statut(s, candidature, cible, f"D'après l'e-mail « {c.sujet} »", c.quand, courriel_id=c.id)
    c.traite = True


def _notifier(s: Session, c: Courriel, candidature: Candidature | None) -> None:
    if c.quand < maintenant() - suivi.timedelta(days=5) and c.categorie == "accuse":
        return
    qui = candidature.entreprise if candidature else (c.de_nom or c.de_adresse)
    titres = {"refus": f"Réponse négative {de(qui)}", "entretien": f"{qui} te propose un échange", "test": f"{qui} t'envoie un test",
              "proposition": f"{qui} te fait une proposition", "infos": f"{qui} attend une réponse de ta part", "accuse": f"{qui} a bien reçu ta candidature",
              "autre": f"Nouveau message {de(qui)}"}
    niveau = "succes" if c.categorie in ("entretien", "test", "proposition") else "alerte" if c.categorie == "infos" else "info"
    notifs.creer(s, "reponse", titres[c.categorie], c.sujet, f"/reponses?mail={c.id}", niveau, cle=f"mail:{c.id}")


def relever(manuel: bool = False) -> dict[str, Any]:
    """Un passage complet sur la boîte. Renvoie un bilan affichable."""
    if not _verrou.acquire(blocking=False):
        return {"ok": False, "message": "Un relevé est déjà en cours."}
    try:
        with ouvrir() as s:
            regl = reglages.lire(s, "courriel")
            if not regl["actif"] and not manuel:
                return {"ok": False, "message": "Le relevé automatique est désactivé."}
            if not regl["adresse"]:
                return {"ok": False, "message": "Renseigne ta boîte mail dans Réglages."}
            etat = reglages.lire(s, "imap_etat") or {}
            candidatures = list(s.scalars(select(Candidature).where(Candidature.statut != "a_preparer")))
            envoyes = dict(s.execute(select(Courriel.message_id, Courriel.candidature_id).where(Courriel.sens == "envoye", Courriel.candidature_id.is_not(None))).all())
            garder = _filtre(candidatures, envoyes, regl["adresse"], regl["alertes"])
        try:
            messages, nouvel_etat = boite.relever(regl, etat, garder)
        except boite.ErreurBoite as e:
            with ouvrir() as s:
                reglages.ecrire(s, "imap_bilan", {"quand": iso(maintenant()), "erreur": str(e)})
            return {"ok": False, "message": str(e)}
        ajoutes, neuves = 0, []
        with ouvrir() as s:
            candidatures = list(s.scalars(select(Candidature).where(Candidature.statut != "a_preparer")))
            for m in messages:
                suivi_candidature = alertes.parle_candidature(m.sujet) and not cl.est_alerte(m.sujet)
                sure = bool(m.site) and not suivi_candidature and (cl.est_alerte(m.sujet, m.corps) or alertes.est_probable(m.de_nom, m.de_adresse))
                if not sure and traiter(s, m, candidatures, envoyes, regl):
                    ajoutes += 1
                elif m.site and not suivi_candidature:
                    neuves += alertes.ranger(s, m, sure)
            alertes.prevenir(s, neuves)
            reglages.ecrire(s, "imap_etat", nouvel_etat)
            reglages.ecrire(s, "imap_bilan", {"quand": iso(maintenant()), "erreur": None, "lus": len(messages), "gardes": ajoutes, "offres": len(neuves)})
        if ajoutes:
            notifs.diffuser("courriels")
        if neuves:
            notifs.diffuser("offres")
        suite = f" {len(neuves)} offre{'s' if len(neuves) > 1 else ''} reçue{'s' if len(neuves) > 1 else ''} par tes alertes." if neuves else ""
        return {"ok": True, "lus": len(messages), "gardes": ajoutes, "offres": len(neuves),
                "message": f"{ajoutes} message{'s' if ajoutes > 1 else ''} de recrutement ajouté{'s' if ajoutes > 1 else ''}.{suite}"}
    finally:
        _verrou.release()
