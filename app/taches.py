"""Tâches de fond : collecte, boîte mail, relances, résumé du matin, sauvegarde."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select

from . import collecte, export, notifs, plan, reglages, stats, suivi
from .config import FUSEAU, iso, maintenant
from .courriel import boite, traitement
from .db import ouvrir
from .modeles import Collecte

log = logging.getLogger("tremplin.taches")
_planif: BackgroundScheduler | None = None


def _sans_risque(fonction):
    """Une tâche en erreur s'écrit au journal et n'arrête pas les autres."""

    def enveloppe() -> None:
        try:
            fonction()
        except Exception:
            log.exception("Tâche %s", fonction.__name__)

    enveloppe.__name__ = fonction.__name__
    return enveloppe


@_sans_risque
def collecter() -> None:
    collecte.lancer()
    notifs.diffuser("offres")


@_sans_risque
def relever() -> None:
    traitement.relever()


@_sans_risque
def echeances() -> None:
    with ouvrir() as s:
        suivi.verifier_echeances(s)
        plan.prevenir(s)


@_sans_risque
def entretien_quotidien() -> None:
    export.sauvegarder()
    with ouvrir() as s:
        notifs.nettoyer(s)


@_sans_risque
def resume_du_matin() -> None:
    with ouvrir() as s:
        if reglages.lire(s, "notifications")["resume_mail"]:
            envoyer_resume(s)


def texte_resume(tableau: dict) -> tuple[str, str]:
    c = tableau["compteurs"]
    lignes = ["Bonjour,", ""]
    if tableau["a_faire"]:
        lignes += ["À faire aujourd'hui :", *[f"- {x['titre']} ({x['detail']})" for x in tableau["a_faire"][:6]], ""]
    if tableau["meilleures"]:
        lignes += ["Offres à regarder :", *[f"- {o['titre']}, {o['entreprise']}, {o['ville'] or 'lieu non précisé'} : score {o['score']}" for o in tableau["meilleures"][:5]], ""]
    lignes += [f"Cette semaine : {tableau['objectif']['fait']} candidature{'s' if tableau['objectif']['fait'] > 1 else ''} sur {tableau['objectif']['cible']} visées.",
               f"En attente de réponse : {c['en_attente']}.", "", "Tremplin, http://localhost:8420"]
    nb = c["offres_nouvelles"]
    return f"Tremplin : {nb} nouvelle{'s' if nb > 1 else ''} offre{'s' if nb > 1 else ''}, {len(tableau['a_faire'])} action{'s' if len(tableau['a_faire']) > 1 else ''}", "\n".join(lignes)


def envoyer_resume(s) -> None:
    """Résumé envoyé à ta propre adresse."""
    regl = reglages.lire(s, "courriel")
    if not regl["adresse"]:
        raise boite.ErreurBoite("Renseigne ta boîte mail dans Réglages.")
    sujet, corps = texte_resume(stats.tableau_de_bord(s))
    boite.envoyer(regl, regl["adresse"], sujet, corps)


# ----------------------------------------------------------- planification


def programmer() -> None:
    """(Re)pose les tâches d'après les réglages."""
    if _planif is None:
        return
    _planif.remove_all_jobs()
    maint = datetime.now(FUSEAU)
    with ouvrir() as s:
        coll, mail, notif = (reglages.lire(s, k) for k in ("collecte", "courriel", "notifications"))
        derniere = s.scalar(select(Collecte.fin).where(Collecte.fin.is_not(None)).order_by(Collecte.id.desc()))
    if coll["auto"]:
        pas = timedelta(hours=max(1, int(coll["intervalle_h"])))
        attente = max(timedelta(seconds=20), (derniere + pas - maintenant()) if derniere else timedelta(seconds=5))
        _planif.add_job(collecter, "interval", hours=pas.total_seconds() / 3600, next_run_time=maint + attente, id="collecte")
    if mail["actif"]:
        _planif.add_job(relever, "interval", minutes=max(3, int(mail["intervalle_min"])), next_run_time=maint + timedelta(seconds=15), id="courriel")
    _planif.add_job(echeances, "interval", minutes=30, next_run_time=maint + timedelta(seconds=8), id="echeances")
    _planif.add_job(entretien_quotidien, "interval", hours=24, next_run_time=maint + timedelta(minutes=3), id="quotidien")
    if notif["resume_mail"]:
        h, m = (int(x) for x in (notif["heure_resume"] or "08:30").split(":"))
        _planif.add_job(resume_du_matin, "cron", hour=h, minute=m, id="resume")


def demarrer() -> None:
    global _planif
    if os.getenv("TREMPLIN_SANS_TACHES") or _planif is not None:
        return
    # Après une mise en veille, une tâche manquée repart une seule fois.
    _planif = BackgroundScheduler(timezone=FUSEAU, job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": None})
    _planif.start()
    programmer()


def arreter() -> None:
    global _planif
    if _planif is not None:
        _planif.shutdown(wait=False)
        _planif = None


def prochaines() -> dict[str, str | None]:
    """Heure de la prochaine exécution de chaque tâche."""
    jobs = _planif.get_jobs() if _planif else []
    return {j.id: iso(j.next_run_time.astimezone(UTC).replace(tzinfo=None, microsecond=0)) if j.next_run_time else None for j in jobs}
