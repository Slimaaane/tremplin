"""Vie d'une candidature : statuts, journal, relances."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import notifs, reglages
from .analyse import titre_propre
from .config import FUSEAU, iso, lire_date, maintenant
from .modeles import Candidature, Cible, Entretien, Evenement, Offre

STATUTS = {
    "a_preparer": "À préparer", "envoyee": "Envoyée", "relancee": "Relancée", "entretien": "Entretien", "proposition": "Proposition",
    "acceptee": "Acceptée", "refusee": "Refusée", "sans_reponse": "Sans réponse", "retiree": "Retirée",
}
EN_ATTENTE = ("envoyee", "relancee")
CLOS = ("acceptee", "refusee", "sans_reponse", "retiree")
REPONSES = ("entretien", "proposition", "acceptee", "refusee")


def noter(s: Session, c: Candidature, type_: str, titre: str, detail: str = "", quand: datetime | None = None, **meta: Any) -> Evenement:
    e = Evenement(candidature_id=c.id, type=type_, titre=titre, detail=detail, quand=quand or maintenant(), meta=meta)
    s.add(e)
    c.maj_le = maintenant()
    s.flush()
    return e


def creer(s: Session, offre: Offre | None = None, **champs: Any) -> tuple[Candidature, bool]:
    """Ouvre une candidature (une seule par offre)."""
    if offre is not None:
        existante = s.scalar(select(Candidature).where(Candidature.offre_id == offre.id))
        if existante:
            return existante, False
        champs = {"entreprise": offre.entreprise, "poste": titre_propre(offre.titre), "lieu": offre.ville or offre.lieu, "url": offre.url_postuler or offre.url,
                  "email_contact": offre.email_contact, **champs}
        if offre.etat == "nouvelle":
            offre.etat = "vue"
    c = Candidature(offre_id=offre.id if offre else None, **champs)
    s.add(c)
    s.flush()
    noter(s, c, "creation", "Candidature ouverte")
    return c, True


_DATES = ("envoyee_le", "premiere_reponse_le", "relance_le", "close_le")


def changer_statut(s: Session, c: Candidature, statut: str, detail: str = "", quand: datetime | None = None, **meta: Any) -> None:
    """Change le statut et tient à jour les dates qui en dépendent."""
    if statut not in STATUTS:
        raise ValueError(f"Statut inconnu : {statut}")
    if statut == c.statut:
        return
    quand = quand or maintenant()
    avant = {d: iso(getattr(c, d)) for d in _DATES}
    ancien, c.statut = c.statut, statut
    suivi = reglages.lire(s, "suivi")
    if statut == "envoyee" and not c.envoyee_le:
        c.envoyee_le = quand
        c.relance_le = quand + timedelta(days=suivi["relance_jours"])
    if statut in REPONSES:
        c.envoyee_le = c.envoyee_le or c.creee_le
        c.premiere_reponse_le = c.premiere_reponse_le or quand
        c.relance_le = None
    if statut in CLOS:
        c.close_le, c.relance_le = quand, None
    else:
        c.close_le = None
    noter(s, c, "statut", STATUTS[statut], detail, quand, de=ancien, vers=statut, avant=avant, **meta)


def annuler_statut(s: Session, c: Candidature) -> bool:
    """Revient au statut précédent et à ses dates, après une carte déplacée par erreur."""
    dernier = s.scalar(select(Evenement).where(Evenement.candidature_id == c.id, Evenement.type == "statut").order_by(Evenement.id.desc()).limit(1))
    if dernier is None or dernier.meta.get("vers") != c.statut or "avant" not in dernier.meta:
        return False
    c.statut = dernier.meta["de"]
    for d in _DATES:
        setattr(c, d, lire_date(dernier.meta["avant"].get(d)))
    s.delete(dernier)
    s.flush()
    return True


def marquer_relancee(s: Session, c: Candidature, titre: str = "Relance envoyée", detail: str = "") -> None:
    c.nb_relances += 1
    suivi = reglages.lire(s, "suivi")
    c.relance_le = maintenant() + timedelta(days=suivi["relance2_jours"]) if c.nb_relances < 2 else None
    if c.statut == "envoyee":
        c.statut = "relancee"
    noter(s, c, "relance", titre, detail)


def a_lire(c: Candidature) -> bool:
    """Une réponse est arrivée et attend ta lecture : ce n'est pas le moment de relancer."""
    return any(m.sens == "recu" and not m.traite for m in c.courriels)


def a_relancer(c: Candidature, avant: datetime | None = None) -> bool:
    return c.statut in EN_ATTENTE and c.relance_le is not None and c.relance_le <= (avant or maintenant()) and not a_lire(c)


def _prevenir(s: Session, silences: list[Candidature], relances: list[Candidature]) -> None:
    """Jusqu'à deux rappels séparés, au-delà un seul message pour tous."""
    if len(silences) > 2:
        notifs.creer(s, "relance", f"{len(silences)} candidatures sans réponse", ", ".join(c.entreprise for c in silences[:6]) + ". Classées automatiquement, tu peux les rouvrir.", "/reponses?vue=attente")
    for c in silences if len(silences) <= 2 else []:
        notifs.creer(s, "relance", f"Sans réponse : {c.entreprise}", f"{c.poste}. Classée automatiquement, tu peux la rouvrir.", f"/candidatures/{c.id}")
    if len(relances) > 2:
        notifs.creer(s, "relance", f"{len(relances)} relances à faire", ", ".join(c.entreprise for c in relances[:6]) + ".", "/agenda", "alerte")
    for c in relances if len(relances) <= 2 else []:
        jours = (maintenant() - (c.envoyee_le or c.creee_le)).days
        notifs.creer(s, "relance", f"Relance à faire : {c.entreprise}", f"{c.poste}, envoyée il y a {jours} jours.", f"/candidatures/{c.id}?onglet=messages", "alerte")


def verifier_echeances(s: Session) -> dict[str, int]:
    """Relances à faire, candidatures restées sans réponse, entretiens proches."""
    suivi, maint = reglages.lire(s, "suivi"), maintenant()
    bilan = {"relances": 0, "sans_reponse": 0, "entretiens": 0, "entreprises": 0}
    deja = set(reglages.lire(s, "rappels_faits") or [])  # une relance n'est rappelée qu'une fois
    silences, relances, rappels = [], [], set()
    for c in s.scalars(select(Candidature).where(Candidature.statut.in_(EN_ATTENTE))):
        dernier = max(d for d in (c.envoyee_le, c.creee_le) if d)
        dernier = max([dernier, *(e.quand for e in c.evenements if e.type == "relance")])
        if maint - dernier > timedelta(days=suivi["sans_reponse_jours"]) and not a_lire(c):
            changer_statut(s, c, "sans_reponse", f"Aucune nouvelle depuis {suivi['sans_reponse_jours']} jours")
            bilan["sans_reponse"] += 1
            silences.append(c)
        elif a_relancer(c, maint):
            bilan["relances"] += 1
            marque = f"{c.id}:{c.nb_relances}"
            rappels.add(marque)
            if marque not in deja:
                relances.append(c)
    _prevenir(s, silences, relances)
    if rappels != deja:
        reglages.ecrire(s, "rappels_faits", sorted(rappels))
    for e in s.scalars(select(Cible).where(Cible.relance_le.is_not(None), Cible.relance_le <= maint, Cible.etat != "ecartee")):
        bilan["entreprises"] += 1
        notifs.creer(s, "relance", f"Entreprise à reprendre : {e.nom}", e.action or "Reprendre contact.", f"/entreprises/{e.id}", "alerte", cle=f"cible:{e.id}:{e.relance_le:%Y-%m-%d}")
    for e in s.scalars(select(Entretien).where(Entretien.debut > maint, Entretien.debut < maint + timedelta(hours=24), Entretien.rappel_envoye.is_(False))):
        e.rappel_envoye = True
        bilan["entretiens"] += 1
        heure = e.debut.replace(tzinfo=UTC).astimezone(FUSEAU)
        notifs.creer(s, "entretien", f"Entretien {e.candidature.entreprise} le {heure:%d/%m à %H:%M}", f"{e.candidature.poste}. Relis ta fiche de préparation.",
                     f"/candidatures/{e.candidature_id}?onglet=entretien", "alerte", cle=f"entretien:{e.id}")
    return bilan


def resume(c: Candidature) -> dict[str, Any]:
    o = c.offre
    return {
        "id": c.id, "offre_id": c.offre_id, "entreprise": c.entreprise, "poste": c.poste, "lieu": c.lieu, "url": c.url, "email_contact": c.email_contact,
        "statut": c.statut, "canal": c.canal, "envoyee_le": iso(c.envoyee_le), "premiere_reponse_le": iso(c.premiere_reponse_le), "relance_le": iso(c.relance_le),
        "nb_relances": c.nb_relances, "close_le": iso(c.close_le), "cv_id": c.cv_id, "lettre_id": c.lettre_id, "creee_le": iso(c.creee_le), "maj_le": iso(c.maj_le),
        "score": o.score if o else None, "contrat": o.contrat if o else None, "offre_active": o.active if o else None, "langue": o.langue if o else "fr", "spontanee": bool(c.spontanee),
        "prochain_entretien": iso(next((e.debut for e in c.entretiens if e.debut > maintenant()), None)), "nb_entretiens": len(c.entretiens), "a_lire": a_lire(c),
    }
