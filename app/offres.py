"""Recherche et présentation des offres."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, defer

from . import calendrier, documents, profil, reglages
from .analyse import FAMILLES, titre_propre
from .competences import sans_accents
from .config import iso, maintenant
from .modeles import Candidature, Cible, Document, Offre

SANS_TEXTE = (defer(Offre.description), defer(Offre.description_html), defer(Offre.index_texte))


def conditions_criteres(recherche: dict[str, Any]) -> list[Any]:
    """« Mes critères » : métier cible, contrat voulu, région (ou télétravail total)."""
    conditions = [Offre.famille.in_(recherche["familles"]), or_(Offre.contrat.is_(None), Offre.contrat.in_(recherche["contrats"]))]
    if recherche["regions"]:
        sans_ville = and_(or_(Offre.pays.is_(None), Offre.pays == "FR"), Offre.region.is_(None))
        lieu = [Offre.region.in_(recherche["regions"]), sans_ville]
        if recherche["teletravail_ok"]:
            lieu.append(and_(Offre.teletravail == "total", or_(Offre.pays.is_(None), Offre.pays == "FR")))
        conditions.append(or_(*lieu))
    return conditions


def visibles() -> list[Any]:
    return [Offre.active.is_(True), Offre.doublon_de.is_(None), Offre.etat != "masquee"]


def nom_source(source: str) -> str:
    outil = source.split(":")[0]
    if outil == "alerte":
        from .courriel import alertes

        return f"Alerte {alertes.nom(source)}"
    return {"greenhouse": "Site carrières", "lever": "Site carrières", "ashby": "Site carrières", "smartrecruiters": "Site carrières", "recruitee": "Site carrières",
            "workable": "Site carrières", "teamtailor": "Site carrières", "arbeitnow": "Arbeitnow", "jobicy": "Jobicy", "adzuna": "Adzuna", "france_travail": "France Travail",
            "service_public": "Choisir le service public", "import": "Ajoutée par toi"}.get(outil, outil)


def disponibilite(s: Session) -> date | None:
    return calendrier.disponible_le(profil.lire(s).reponse("disponibilite"), date.today())


def debut_compatible(dispo: date) -> Any:
    """L'offre ne dit rien, ou commence au plus tôt deux mois avant toi."""
    borne = dispo.year * 12 + dispo.month - 1 - 2
    conditions = [Offre.debut.is_(None), and_(Offre.debut != calendrier.VITE, Offre.debut >= f"{borne // 12}-{borne % 12 + 1:02d}")]
    if calendrier.accord(calendrier.VITE, dispo, date.today())["etat"] == "ok":
        conditions.append(Offre.debut == calendrier.VITE)
    return or_(*conditions)


def resume(o: Offre, candidature: tuple[int, str] | None = None, dispo: date | None = None) -> dict[str, Any]:
    acquises = [c["nom"] for c in o.score_detail.get("competences", {}).get("trouvees", [])]
    manquantes = [c["nom"] for c in o.score_detail.get("competences", {}).get("manquantes", [])]
    return {
        "id": o.id, "titre": titre_propre(o.titre), "titre_original": o.titre, "entreprise": o.entreprise, "ville": o.ville, "lieu": o.lieu, "departement": o.departement,
        "distance_km": o.distance_km, "teletravail": o.teletravail, "contrat": o.contrat, "experience_min": o.experience_min, "niveau": o.niveau,
        "salaire_min": o.salaire_min, "salaire_max": o.salaire_max, "salaire_texte": o.salaire_texte, "langue": o.langue, "famille": o.famille, "famille_nom": FAMILLES.get(o.famille or ""),
        "debut": calendrier.accord(o.debut, dispo, date.today()), "jeunes": o.jeunes,
        "score": o.score, "acquises": acquises[:6], "manquantes": manquantes[:4], "nb_competences": [len(acquises), len(acquises) + len(manquantes)],
        "publiee_le": iso(o.publiee_le), "collectee_le": iso(o.collectee_le), "active": o.active, "etat": o.etat, "source": nom_source(o.source),
        "incomplete": o.resume_seul,
        "importee": o.manuelle, "supprimable": o.source == "import",  # les autres reviendraient à la collecte suivante
        "candidature": {"id": candidature[0], "statut": candidature[1]} if candidature else None,
    }


def chercher(s: Session, f: dict[str, Any]) -> dict[str, Any]:
    recherche = reglages.lire(s, "recherche")
    etat = f.get("etat") or "actives"
    conditions: list[Any] = [Offre.doublon_de.is_(None)]
    if etat == "masquees":
        conditions.append(Offre.etat == "masquee")
    else:
        conditions.append(Offre.etat != "masquee")
        if etat == "favorites":
            conditions.append(Offre.etat == "favorite")
        elif etat == "fermees":
            conditions.append(Offre.active.is_(False))
        elif etat == "importees":
            conditions.append(Offre.manuelle.is_(True))
        elif etat == "alertes":
            conditions += [Offre.source.like("alerte:%"), Offre.active.is_(True)]
        else:
            conditions.append(Offre.active.is_(True))
        if etat == "nouvelles":
            conditions.append(Offre.etat == "nouvelle")
    if f.get("criteres") and etat not in ("importees", "favorites"):  # choisies par toi : elles s'affichent toujours
        conditions += conditions_criteres(recherche)
    for champ, colonne in (("familles", Offre.famille), ("contrats", Offre.contrat), ("teletravail", Offre.teletravail), ("departements", Offre.departement)):
        if f.get(champ):
            conditions.append(colonne.in_(f[champ]))
    if f.get("score_min"):
        conditions.append(Offre.score >= f["score_min"])
    if f.get("experience_max") is not None:
        conditions.append(or_(Offre.experience_min.is_(None), Offre.experience_min <= f["experience_max"]))
    if f.get("distance_max"):
        conditions.append(Offre.distance_km <= f["distance_max"])
    if f.get("age_max"):
        conditions.append(func.coalesce(Offre.publiee_le, Offre.collectee_le) >= maintenant() - timedelta(days=f["age_max"]))
    if f.get("salaire"):
        conditions.append(Offre.salaire_min.is_not(None))
    dispo = disponibilite(s)
    if f.get("jeunes"):
        conditions.append(Offre.jeunes.is_not(None))
    if f.get("compatible") and dispo:
        conditions.append(debut_compatible(dispo))
    if f.get("sans_candidature"):
        conditions.append(~select(Candidature.id).where(Candidature.offre_id == Offre.id).exists())
    for mot in sans_accents(f.get("q") or "").lower().split()[:6]:
        motif = "%" + mot.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        conditions.append(Offre.index_texte.like(motif, escape="\\"))

    recence = func.coalesce(Offre.publiee_le, Offre.collectee_le)
    tris = {"score": [Offre.score.desc(), recence.desc()], "date": [recence.desc(), Offre.score.desc()],
            "distance": [Offre.distance_km.is_(None), Offre.distance_km, Offre.score.desc()], "ajout": [Offre.collectee_le.desc(), Offre.score.desc()]}
    total = s.scalar(select(func.count()).select_from(Offre).where(*conditions)) or 0
    par_page, page = min(int(f.get("par_page") or 40), 100), max(int(f.get("page") or 1), 1)
    lignes = list(s.scalars(select(Offre).options(*SANS_TEXTE).where(*conditions)
                            .order_by(*tris.get(f.get("tri") or "score", tris["score"]), Offre.id).limit(par_page).offset((page - 1) * par_page)))
    liens = {oid: (cid, statut) for oid, cid, statut in s.execute(select(Candidature.offre_id, Candidature.id, Candidature.statut).where(Candidature.offre_id.in_([o.id for o in lignes])))}
    return {"total": total, "page": page, "par_page": par_page, "offres": [resume(o, liens.get(o.id), dispo) for o in lignes]}


def complet(s: Session, o: Offre) -> dict[str, Any]:
    c = s.scalar(select(Candidature).where(Candidature.offre_id == o.id))
    jumelles = s.scalars(select(Offre).where(or_(Offre.doublon_de == o.id, Offre.id == o.doublon_de), Offre.id != o.id)).all()
    docs = s.scalars(select(Document).where(Document.offre_id == o.id).order_by(Document.cree_le.desc(), Document.id.desc())).all()
    dispo = disponibilite(s)
    return resume(o, (c.id, c.statut) if c else None, dispo) | {
        "disponible": calendrier.dire_mois(dispo) if dispo else None,
        "description_html": o.description_html, "url": o.url, "url_postuler": o.url_postuler or o.url, "email_contact": o.email_contact,
        "competences": o.competences, "score_detail": o.score_detail, "revue_le": iso(o.revue_le),
        "autres_sources": [{"id": j.id, "source": nom_source(j.source), "url": j.url} for j in jumelles],
        "documents": [documents.resume(d) for d in docs], "cible": s.scalar(select(Cible.id).where(Cible.cle == profil.cle_entreprise(o.entreprise))),
    }
