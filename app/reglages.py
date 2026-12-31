"""Réglages de l'application, avec leurs valeurs par défaut."""

from __future__ import annotations

import copy
import json
from typing import Any

from sqlalchemy.orm import Session

from . import config, profil
from .modeles import Reglage

DEFAUTS: dict[str, Any] = {
    "recherche": {
        "familles": ["data_analyst", "bi", "analytics_engineer"],
        "contrats": ["CDI", "CDD"],
        "regions": ["11"],
        "teletravail_ok": True,
        "domicile": "",  # vide : la ville de ton profil
        "experience_ans": 2,
        "mots_cles": ["data analyst", "power bi", "business intelligence", "analyste de données"],
        "mots_exclus": [],
        "entreprises_exclues": [],
        "seuil_alerte": 75,
        "salaire_min": 0,  # 0 : non précisé
        "salaire_cible": 0,
    },
    "sources": {
        "entreprises": True,
        "arbeitnow": True,
        "jobicy": True,
        "service_public": False,
        "adzuna": True,
        "france_travail": True,
    },
    "collecte": {"auto": True, "intervalle_h": 6},
    "courriel": {
        "actif": False,
        "adresse": "",
        "nom": "",
        "imap_hote": "imap.gmail.com",
        "imap_port": 993,
        "smtp_hote": "smtp.gmail.com",
        "smtp_port": 465,
        "securite": "ssl",
        "dossier": "INBOX",
        "intervalle_min": 10,
        "historique_jours": 30,
        "maj_auto": False,
        "alertes": True,  # ajouter aux offres celles des alertes emploi
    },
    "suivi": {
        "relance_jours": 7,
        "relance2_jours": 10,
        "sans_reponse_jours": 30,
        "objectif_semaine": 10,
    },
    "notifications": {"macos": True, "discord": False, "resume_mail": False, "heure_resume": "08:30"},
    "ia": {"moteur": "aucun", "modele": "claude-opus-5-6", "courriels": False},
    "cv": {"gabarit": "classique", "couleur": "#1F3A5F", "langue": "fr"},  # langue : « fr » partout, ou « offre » pour suivre celle de l'annonce
}


def _entreprises_par_defaut() -> list[dict[str, Any]]:
    fichier = config.SEED / "entreprises.json"
    return json.loads(fichier.read_text(encoding="utf-8")) if fichier.exists() else []


def _enregistre(s: Session, cle: str) -> Any:
    ligne = s.get(Reglage, cle)
    if cle == "entreprises":
        return ligne.valeur if ligne else _entreprises_par_defaut()
    base = copy.deepcopy(DEFAUTS.get(cle, {}))
    if ligne is None:
        return base
    if isinstance(base, dict) and isinstance(ligne.valeur, dict):
        base.update(ligne.valeur)
        return base
    return ligne.valeur


def lire(s: Session, cle: str) -> Any:
    valeur = _enregistre(s, cle)
    if cle == "recherche" and not valeur["domicile"]:
        valeur["domicile"] = profil.lire(s).identite.ville.split("(")[0].strip()
    return valeur


def ecrire(s: Session, cle: str, valeur: Any) -> Any:
    ligne = s.get(Reglage, cle)
    if ligne is None:
        s.add(Reglage(cle=cle, valeur=valeur))
    else:
        ligne.valeur = copy.deepcopy(valeur)
    s.flush()
    return lire(s, cle)


def modifier(s: Session, cle: str, changements: dict[str, Any]) -> Any:
    """Met à jour seulement les champs connus de la section."""
    connus = DEFAUTS[cle]
    actuel = _enregistre(s, cle)
    actuel.update({k: v for k, v in changements.items() if k in connus})
    return ecrire(s, cle, actuel)


def tout(s: Session) -> dict[str, Any]:
    return {cle: lire(s, cle) for cle in DEFAUTS} | {"entreprises": lire(s, "entreprises")}
