"""Profil, réglages, entreprises suivies et accès."""

from __future__ import annotations

import re
import threading
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import analyse, coffre, collecte, ia, notifs, profil, questionnaire, reglages, systeme, taches
from ..competences import REFERENTIEL
from ..config import iso, maintenant
from ..cv import latex
from ..profil import Profil
from ..sources import ats
from ..sources.base import ErreurSource, client
from .commun import S, Seule

routeur = APIRouter(tags=["reglages"])


# ------------------------------------------------------------------ profil


def _profil(s) -> dict[str, Any]:
    p = profil.lire(s)
    return {"profil": p.model_dump(), "manques": p.manques(), "niveaux": p.niveaux(), "exemple": profil.est_exemple(p)}


@routeur.get("/profil")
def lire_profil(s: S) -> dict[str, Any]:
    return _profil(s) | {"referentiel": [{"nom": c.nom, "categorie": c.categorie} for c in REFERENTIEL], "libelles_niveaux": profil.NIVEAUX}


@routeur.put("/profil")
def ecrire_profil(s: Seule, p: Profil) -> dict[str, Any]:
    if not p.identite.nom.strip():
        raise HTTPException(422, "Le nom est obligatoire.")
    profil.ecrire(s, p)
    collecte.renoter(s)
    return _profil(s)


class Ajout(BaseModel):
    nom: str = Field(min_length=1, max_length=80)
    niveau: int = Field(2, ge=1, le=3)


@routeur.post("/profil/competences", status_code=201)
def ajouter_competence(s: Seule, a: Ajout) -> dict[str, Any]:
    """« Je maîtrise » depuis une offre : ajoute la compétence et renote les offres."""
    p = profil.lire(s)
    questionnaire.ajouter_competence(p, a.nom, a.niveau)
    profil.ecrire(s, p)
    collecte.renoter(s)
    return _profil(s)


@routeur.post("/profil/reinitialiser")
def reinitialiser(s: Seule) -> dict[str, Any]:
    profil.ecrire(s, profil.par_defaut())
    collecte.renoter(s)
    return _profil(s)


@routeur.post("/profil/vierge")
def vider(s: Seule) -> dict[str, Any]:
    """Pour qui installe Tremplin : partir de zéro au lieu d'effacer la personne fictive ligne par ligne."""
    if not profil.est_exemple(profil.lire(s)):
        raise HTTPException(409, "Ton profil est déjà le tien : je ne le vide pas.")
    profil.ecrire(s, profil.vierge())
    collecte.renoter(s)
    return _profil(s)


# ---------------------------------------------------------------- réglages


@routeur.get("/reglages")
def lire(s: S) -> dict[str, Any]:
    regl = reglages.tout(s)
    return {
        "reglages": regl, "secrets": coffre.etat(), "noms_secrets": coffre.NOMS, "ia": ia.etat(s), "latex": bool(latex.moteur()), "taches": taches.prochaines(), "systeme": systeme.TEXTES,
        "familles": [{"cle": k, "nom": v} for k, v in analyse.FAMILLES.items()], "contrats": ["CDI", "CDD", "Freelance", "Alternance", "Stage"],
        "regions": [{"cle": k, "nom": v} for k, v in sorted(analyse._communes()[1].items(), key=lambda x: x[1])],
    }


@routeur.patch("/reglages/{section}")
def modifier(s: Seule, section: str, changements: dict[str, Any]) -> dict[str, Any]:
    if section not in reglages.DEFAUTS:
        raise HTTPException(404, "Section inconnue.")
    _controler(section, changements)
    nouveau = reglages.modifier(s, section, changements)
    if section == "recherche":
        collecte.renoter(s)
    if section == "courriel" and {"adresse", "imap_hote", "dossier"} & changements.keys():
        reglages.ecrire(s, "imap_etat", {})  # nouvelle boîte : on repart de l'historique
    s.commit()
    if section in ("collecte", "courriel", "notifications"):
        threading.Thread(target=taches.programmer, daemon=True).start()
    return nouveau


def _controler(section: str, c: dict[str, Any]) -> None:
    """Refuse les valeurs qui casseraient une tâche de fond."""
    connus = reglages.DEFAUTS[section]
    for cle, valeur in c.items():
        if cle not in connus:
            continue
        attendu = connus[cle]
        if isinstance(attendu, bool) != isinstance(valeur, bool) or (isinstance(attendu, (int, float)) and not isinstance(valeur, (int, float))) \
                or (isinstance(attendu, str) and not isinstance(valeur, str)) or (isinstance(attendu, list) and not isinstance(valeur, list)):
            raise HTTPException(422, f"Valeur invalide pour « {cle} ».")
        if isinstance(attendu, (int, float)) and not isinstance(attendu, bool) and not 0 <= valeur <= 100_000:
            raise HTTPException(422, f"Valeur hors limites pour « {cle} ».")
    if section == "notifications" and "heure_resume" in c and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", c["heure_resume"]):
        raise HTTPException(422, "Heure attendue au format 08:30.")
    if section == "recherche" and c.get("domicile") and not analyse.commune(c["domicile"]):
        raise HTTPException(422, "Je ne connais pas cette ville. Essaie la plus grande ville proche de chez toi.")
    if section == "cv" and c.get("langue") not in (None, "fr", "offre"):
        raise HTTPException(422, "Langue inconnue.")
    if section == "ia" and c.get("moteur") not in (None, "aucun", "claude_code", "api"):
        raise HTTPException(422, "Moteur inconnu.")


class Secret(BaseModel):
    valeur: str = Field(min_length=1, max_length=2000)


@routeur.put("/secrets/{nom}")
def ecrire_secret(nom: str, v: Secret) -> dict[str, bool]:
    if nom not in coffre.NOMS:
        raise HTTPException(404, "Accès inconnu.")
    valeur = v.valeur.strip()
    if nom == "courriel_mdp" and re.fullmatch(r"(?:[a-z]{4}\s){3}[a-z]{4}", valeur):
        valeur = valeur.replace(" ", "")  # Google affiche le mot de passe d'application en quatre blocs
    coffre.ecrire(nom, valeur)
    return coffre.etat()


@routeur.delete("/secrets/{nom}")
def effacer_secret(nom: str) -> dict[str, bool]:
    if nom not in coffre.NOMS:
        raise HTTPException(404, "Accès inconnu.")
    coffre.effacer(nom)
    return coffre.etat()


class Canal(BaseModel):
    canal: str


@routeur.post("/notifications/tester")
def tester(s: S, c: Canal) -> dict[str, Any]:
    n = {"titre": "Notification de test", "texte": "Tout fonctionne.", "niveau": "succes"}
    if c.canal == "macos":
        notifs.sur_ordinateur(n["titre"], n["texte"])
        return {"ok": True}
    if c.canal == "discord":
        erreur = notifs.sur_discord(n)
        if erreur:
            raise HTTPException(409, erreur)
        return {"ok": True}
    if c.canal == "resume":
        taches.envoyer_resume(s)
        return {"ok": True}
    raise HTTPException(404, "Canal inconnu.")


# ------------------------------------------------------ entreprises suivies


@routeur.get("/entreprises")
def entreprises(s: S) -> list[dict[str, Any]]:
    return sorted(reglages.lire(s, "entreprises"), key=lambda e: e["nom"].lower())


class PageCarrieres(BaseModel):
    url: str = Field(max_length=500)
    nom: str = Field("", max_length=120)


@routeur.post("/entreprises", status_code=201)
def suivre(s: S, p: PageCarrieres) -> dict[str, Any]:
    """Ajoute une page carrières après avoir vérifié qu'elle répond."""
    trouve = ats.reconnaitre_adresse(p.url)
    if not trouve:
        raise ErreurSource("Je reconnais les pages Greenhouse, Lever, Ashby, SmartRecruiters, Recruitee, Workable et Teamtailor. Celle-ci n'en est pas une : importe plutôt ses offres par lien.")
    type_, slug = trouve
    liste = reglages.lire(s, "entreprises")
    if any(e["type"] == type_ and e["slug"].lower() == slug.lower() for e in liste):
        raise HTTPException(409, "Cette entreprise est déjà suivie.")
    fiche = {"nom": p.nom.strip() or slug.replace("-", " ").title(), "type": type_, "slug": slug, "actif": True}
    recherche = reglages.lire(s, "recherche")
    with client() as c:
        lues, brutes = ats.lire(c, fiche, set(), recherche)
    niveaux, ajoutees = profil.lire(s).niveaux(), 0
    for b in brutes:
        offre, neuve = collecte.enregistrer(s, b, recherche, niveaux)
        ajoutees += bool(offre and neuve)
    reglages.ecrire(s, "entreprises", [*liste, fiche])
    return {"entreprise": fiche, "lues": lues, "ajoutees": ajoutees}


class Suivi(BaseModel):
    actif: bool


@routeur.patch("/entreprises/{type_}/{slug}")
def activer(s: Seule, type_: str, slug: str, v: Suivi) -> dict[str, bool]:
    liste = reglages.lire(s, "entreprises")
    for e in liste:
        if e["type"] == type_ and e["slug"] == slug:
            e["actif"] = v.actif
    reglages.ecrire(s, "entreprises", liste)
    return {"ok": True}


@routeur.delete("/entreprises/{type_}/{slug}")
def retirer(s: Seule, type_: str, slug: str) -> dict[str, bool]:
    reglages.ecrire(s, "entreprises", [e for e in reglages.lire(s, "entreprises") if not (e["type"] == type_ and e["slug"] == slug)])
    return {"ok": True}


@routeur.get("/etat")
def etat() -> dict[str, Any]:
    return {"application": "tremplin", "heure": iso(maintenant())}

