"""Chiffres du tableau de bord et lecture du marché."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import calendrier, cibles, notifs, plan, profil, questionnaire, reglages, score, suivi
from . import offres as offres_
from .analyse import FAMILLES, de, titre_propre
from .config import FUSEAU, iso, maintenant
from .modeles import Candidature, Collecte, Courriel, Entretien, Offre


def _local(d):
    return d.replace(tzinfo=ZoneInfo("UTC")).astimezone(FUSEAU)


def tableau_de_bord(s: Session) -> dict[str, Any]:
    maint, recherche = maintenant(), reglages.lire(s, "recherche")
    objectif = reglages.lire(s, "suivi")["objectif_semaine"]
    candidatures = list(s.scalars(select(Candidature)))
    envoyees = [c for c in candidatures if c.envoyee_le]
    reponses = [c for c in envoyees if c.premiere_reponse_le or c.statut in suivi.REPONSES]
    entretiens = [c for c in envoyees if c.entretiens or c.statut in ("entretien", "proposition", "acceptee") or any(e.type == "statut" and e.meta.get("vers") == "entretien" for e in c.evenements)]
    propositions = [c for c in envoyees if c.statut in ("proposition", "acceptee") or any(e.type == "statut" and e.meta.get("vers") == "proposition" for e in c.evenements)]
    delais = [(c.premiere_reponse_le - c.envoyee_le).days for c in reponses if c.premiere_reponse_le and c.premiere_reponse_le >= c.envoyee_le]

    aujourd_hui = _local(maint).date()
    lundi = aujourd_hui - timedelta(days=aujourd_hui.weekday())
    semaines = []
    for i in range(7, -1, -1):
        debut = lundi - timedelta(weeks=i)
        fin = debut + timedelta(days=7)
        semaines.append({
            "debut": debut.isoformat(),
            "envoyees": sum(debut <= _local(c.envoyee_le).date() < fin for c in envoyees),
            "reponses": sum(debut <= _local(c.premiere_reponse_le).date() < fin for c in reponses if c.premiere_reponse_le),
        })

    offres = list(s.scalars(select(Offre).options(*offres_.SANS_TEXTE).where(*offres_.visibles(), *offres_.conditions_criteres(recherche))))
    deja = {c.offre_id for c in candidatures}
    dispo = offres_.disponibilite(s)
    a_voir = sorted((o for o in offres if o.id not in deja), key=lambda o: (-_interet(o, maint, dispo), -(o.publiee_le or o.collectee_le).timestamp()))
    collecte = s.scalar(select(Collecte).where(Collecte.fin.is_not(None)).order_by(Collecte.id.desc()))

    return {
        "compteurs": {
            "offres_pertinentes": len(offres), "offres_nouvelles": sum(o.collectee_le > maint - timedelta(days=1) for o in offres),
            "envoyees": len(envoyees), "en_attente": sum(c.statut in suivi.EN_ATTENTE for c in candidatures), "en_cours": sum(c.statut not in suivi.CLOS for c in candidatures),
            "reponses": len(reponses), "entretiens": len(entretiens), "propositions": len(propositions), "refus": sum(c.statut == "refusee" for c in candidatures),
            "taux_reponse": round(100 * len(reponses) / len(envoyees)) if envoyees else None,
            "delai_median": median(delais) if delais else None,
        },
        "entonnoir": [
            {"etape": "Envoyées", "nb": len(envoyees)}, {"etape": "Avec réponse", "nb": len(reponses)},
            {"etape": "Entretien", "nb": len(entretiens)}, {"etape": "Proposition", "nb": len(propositions)},
        ],
        "semaines": semaines, "objectif": {"cible": objectif, "fait": semaines[-1]["envoyees"]},
        "a_faire": _a_faire(s, candidatures, a_voir),
        "meilleures": [{"id": o.id, "titre": titre_propre(o.titre), "entreprise": o.entreprise, "ville": o.ville or o.lieu, "score": o.score, "contrat": o.contrat, "publiee_le": iso(o.publiee_le)} for o in a_voir[:6]],
        "collecte": {"fin": iso(collecte.fin), "nouvelles": collecte.nouvelles, "retenues": collecte.retenues} if collecte else None,
        "plan": plan.resume(s), "manques_profil": profil.lire(s).manques(), "questionnaire": questionnaire.avancement(s),
        "courriel": {"actif": reglages.lire(s, "courriel")["actif"], "bilan": reglages.lire(s, "imap_bilan") or None},
        "non_lues": notifs.non_lues(s),
    }


def _interet(o: Offre, maint, dispo) -> int:
    """Score, moins quelques points quand l'annonce traîne (elle est souvent déjà pourvue) ou commence bien avant ta
    disponibilité, et un coup de pouce aux postes ouverts aux jeunes diplômés."""
    jours = (maint - (o.publiee_le or o.collectee_le)).days
    accord = calendrier.accord(o.debut, dispo, maint.date())
    trop_tot = 15 if accord and accord["etat"] == "tot" else 0
    return o.score - (0 if jours <= 30 else 5 if jours <= 90 else 10 if jours <= 180 else 15) - trop_tot + (3 if o.etat == "favorite" else 0) + (5 if o.jeunes else 0)


def _a_faire(s: Session, candidatures: list[Candidature], a_voir: list[Offre]) -> list[dict[str, Any]]:
    """La liste du jour, du plus urgent au moins urgent."""
    maint, liste, p = maintenant(), [], profil.lire(s)
    if profil.est_exemple(p) or not p.identite.nom.strip():
        liste.append({"type": "profil", "titre": "Remplir ton profil", "detail": "Tes CV et tes lettres partent de là", "quand": None, "lien": "/profil"})
    for e in s.scalars(select(Entretien).where(Entretien.debut > maint, Entretien.debut < maint + timedelta(days=4)).order_by(Entretien.debut)):
        liste.append({"type": "entretien", "titre": f"Préparer l'entretien {e.candidature.entreprise}", "detail": e.candidature.poste, "quand": iso(e.debut), "lien": f"/candidatures/{e.candidature_id}?onglet=entretien"})
    for m in s.scalars(select(Courriel).where(Courriel.sens == "recu", Courriel.traite.is_(False), Courriel.categorie.not_in(("autre", "accuse"))).order_by(Courriel.quand.desc()).limit(5)):
        qui = m.candidature.entreprise if m.candidature else (m.de_nom or m.de_adresse)
        liste.append({"type": "reponse", "titre": f"Lire la réponse {de(qui)}", "detail": m.sujet, "quand": iso(m.quand), "lien": f"/reponses?mail={m.id}"})
    for c in sorted((c for c in candidatures if suivi.a_relancer(c, maint)), key=lambda c: c.relance_le)[:5]:
        liste.append({"type": "relance", "titre": f"Relancer {c.entreprise}", "detail": c.poste, "quand": iso(c.relance_le), "lien": f"/candidatures/{c.id}?onglet=messages"})
    for e in cibles.a_reprendre(s)[:4]:
        liste.append({"type": "entreprise", "titre": f"Reprendre contact avec {e.nom}" if not e.action else e.nom, "detail": e.action or "Prochaine étape à prévoir", "quand": iso(e.relance_le), "lien": f"/entreprises/{e.id}"})
    for c in [c for c in candidatures if c.statut == "a_preparer"][:4]:
        liste.append({"type": "preparer", "titre": f"Finir la candidature {c.entreprise}", "detail": c.poste, "quand": None, "lien": f"/candidatures/{c.id}"})
    if len(liste) < 5:
        for o in a_voir[: 5 - len(liste)]:
            liste.append({"type": "offre", "titre": f"Regarder {titre_propre(o.titre)}", "detail": f"{o.entreprise}, score {o.score}", "quand": None, "lien": f"/offres/{o.id}"})
    return liste


def marche(s: Session, familles: list[str] | None = None, region: bool = True) -> dict[str, Any]:
    """Ce que demandent les offres actives, comparé au profil."""
    recherche = reglages.lire(s, "recherche")
    p = profil.lire(s)
    niveaux = p.niveaux()
    familles = familles or recherche["familles"]
    offres = [o for o in s.scalars(select(Offre).options(*offres_.SANS_TEXTE).where(Offre.active.is_(True), Offre.doublon_de.is_(None), Offre.famille.in_(familles)))
              if o.contrat not in ("Stage", "Alternance") and (not region or o.region in recherche["regions"] or o.teletravail == "total" or not recherche["regions"])]
    total = len(offres)
    presence: Counter[str] = Counter()
    categorie: dict[str, str] = {}
    for o in offres:
        for c in o.competences:
            presence[c["nom"]] += 1
            categorie[c["nom"]] = c["categorie"]
    competences = [{"nom": n, "nb": nb, "part": round(100 * nb / total), "force": niveaux.get(n, 0), "categorie": categorie[n]} for n, nb in presence.most_common(40)] if total else []

    a_apprendre = []
    for c in competences:
        if c["force"] or c["categorie"] in ("Méthode", "Outils métier") or c["nb"] < 2:
            continue
        essai = {**niveaux, c["nom"]: 0.8}
        gains = []
        for o in offres:
            if any(x["nom"] == c["nom"] for x in o.competences):
                gains.append(score.noter(o, essai, recherche)[0] - o.score)
        a_apprendre.append({"nom": c["nom"], "nb": c["nb"], "part": c["part"], "gain": round(sum(gains) / len(gains), 1) if gains else 0})
    a_apprendre.sort(key=lambda x: -(x["gain"] * x["nb"]))

    salaires = [(o.salaire_min + (o.salaire_max or o.salaire_min)) // 2 for o in offres if o.salaire_min]
    par_famille = defaultdict(list)
    actives = (Offre.active.is_(True), Offre.doublon_de.is_(None))
    for famille, contrat, bas, haut in s.execute(select(Offre.famille, Offre.contrat, Offre.salaire_min, Offre.salaire_max).where(*actives, Offre.salaire_min.is_not(None))):
        if contrat not in ("Stage", "Alternance") and famille:
            par_famille[famille].append((bas + (haut or bas)) // 2)
    xp = Counter("Non précisée" if o.experience_min is None else "0 à 2 ans" if o.experience_min <= 2 else "3 à 4 ans" if o.experience_min < 5 else "5 ans et plus" for o in offres)
    teletravail = Counter({"total": "Total", "hybride": "Partiel", "sur_site": "Sur site"}.get(o.teletravail or "", "Non précisé") for o in offres)
    return {
        "total": total, "competences": competences, "a_apprendre": a_apprendre[:8],
        "entreprises": [{"nom": n, "nb": nb} for n, nb in Counter(o.entreprise for o in offres if o.entreprise).most_common(10)],
        "villes": [{"nom": n, "nb": nb} for n, nb in Counter(o.ville or "Non précisée" for o in offres).most_common(8)],
        "experience": [{"nom": n, "nb": xp.get(n, 0)} for n in ("0 à 2 ans", "3 à 4 ans", "5 ans et plus", "Non précisée")],
        "teletravail": [{"nom": n, "nb": teletravail.get(n, 0)} for n in ("Total", "Partiel", "Sur site", "Non précisé")],
        "salaires": {"nb": len(salaires), "median": int(median(salaires)) if len(salaires) >= 3 else None,  # deux offres ne font pas une médiane
                     "familles": [{"nom": FAMILLES[f], "nb": len(v), "median": int(median(v))} for f, v in sorted(par_famille.items(), key=lambda x: -median(x[1])) if len(v) >= 3 and f in FAMILLES]},
        "familles": [{"cle": f, "nom": FAMILLES[f], "nb": nb} for f, nb in s.execute(select(Offre.famille, func.count()).where(*actives, Offre.famille.is_not(None)).group_by(Offre.famille).order_by(func.count().desc())) if f in FAMILLES],
    }
