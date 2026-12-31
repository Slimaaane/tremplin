"""Score d'adéquation offre / profil, sur 100, avec son explication ligne par ligne."""

from __future__ import annotations

from typing import Any

from .analyse import FAMILLES
from .modeles import Offre
from .profil import Profil

MAX = {"competences": 45, "metier": 20, "experience": 15, "lieu": 10, "contrat": 10}

# Métiers voisins de la cible : intéressants, sans être le cœur de la recherche.
VOISINS = {"data_analyst": 15, "bi": 15, "analytics_engineer": 14, "business_analyst": 9, "data_engineer": 9,
           "projet_data": 9, "gouvernance": 7, "data_scientist": 6, "autre_data": 9}


def _competences(offre: Offre, niveaux: dict[str, float], cible: bool) -> dict[str, Any]:
    demandees = offre.competences or []
    trouvees, manquantes, acquis, total = [], [], 0.0, 0.0
    for c in demandees:
        force = niveaux.get(c["nom"], 0)
        total += c["poids"]
        acquis += c["poids"] * force
        (trouvees if force else manquantes).append({"nom": c["nom"], "force": force, "poids": c["poids"], "souhaite": c.get("souhaite", False)})
    # Lissage : une offre qui cite deux outils ne doit pas donner 0 ou 100 %.
    # Sans information, on suppose 60 % pour un métier cible et 25 % pour un autre.
    lissage = 4.0
    part = (acquis + lissage * (0.6 if cible else 0.25)) / (total + lissage)
    if not demandees:
        texte = "L'offre ne cite aucun outil précis."
    else:
        texte = f"{len(trouvees)} compétence{'s' if len(trouvees) > 1 else ''} sur {len(demandees)} dans ton profil."
    return {"points": round(MAX["competences"] * part), "texte": texte, "trouvees": trouvees, "manquantes": manquantes}


def _metier(offre: Offre, cibles: list[str]) -> dict[str, Any]:
    nom = FAMILLES.get(offre.famille or "", "Métier non reconnu")
    if offre.famille in cibles:
        return {"points": 20 if cibles.index(offre.famille) < 2 else 18, "texte": f"{nom} : dans tes métiers cibles."}
    points = VOISINS.get(offre.famille or "", 0)
    return {"points": points, "texte": f"{nom} : hors de tes métiers cibles."}


def _experience(offre: Offre, annees: float) -> dict[str, Any]:
    if offre.experience_min is not None:
        ecart = offre.experience_min - annees
        demande = f"{offre.experience_min:g} an{'s' if offre.experience_min > 1 else ''} demandé{'s' if offre.experience_min > 1 else ''}"
        if offre.experience_min < 1:
            demande = "Première expérience demandée" if offre.experience_min else "Ouvert aux débutants"
        points = 15 if ecart <= 0 else 11 if ecart <= 1 else 6 if ecart <= 2 else 2 if ecart <= 3 else 0
        return {"points": points, "texte": f"{demande}, tu en as {annees:g}."}
    if offre.niveau == "junior":
        return {"points": 15, "texte": "Poste junior."}
    if offre.niveau in ("senior", "direction"):
        return {"points": 2, "texte": "Poste senior, durée non précisée."}
    if offre.niveau == "confirme":
        return {"points": 8, "texte": "Profil confirmé recherché."}
    return {"points": 11, "texte": "Expérience non précisée."}


def _lieu(offre: Offre, regions: list[str], teletravail_ok: bool) -> dict[str, Any]:
    if offre.teletravail == "total" and teletravail_ok and offre.pays in (None, "FR"):
        return {"points": 10, "texte": "Télétravail total."}
    if offre.region and (offre.region in regions or not regions):
        d = offre.distance_km
        points = 10 if d is None or d <= 25 else 8 if d <= 45 else 6
        texte = f"{offre.ville or 'Dans ta région'}" + (f", à {d} km de chez toi." if d is not None else ".")
        if offre.teletravail == "hybride":
            texte = texte[:-1] + ", télétravail partiel."
        return {"points": points, "texte": texte}
    if offre.pays == "FR" and not offre.region:
        return {"points": 6, "texte": "En France, ville non précisée."}
    if offre.pays == "FR":
        return {"points": 2, "texte": f"{offre.ville or offre.lieu} : hors de ta région."}
    if offre.pays is None:
        return {"points": 4, "texte": "Lieu non précisé."}
    return {"points": 0, "texte": "À l'étranger."}


def _contrat(offre: Offre, voulus: list[str]) -> dict[str, Any]:
    if offre.contrat is None:
        return {"points": 6, "texte": "Contrat non précisé."}
    if offre.contrat in voulus:
        return {"points": 10, "texte": f"{offre.contrat} : dans tes choix."}
    return {"points": 0, "texte": f"{offre.contrat} : pas dans tes choix."}


def _plafonds(offre: Offre, recherche: dict[str, Any], detail: dict[str, Any]) -> list[tuple[int, str]]:
    limites = []
    if offre.resume_seul:
        limites.append((80, "seul le résumé est connu"))
    if offre.contrat and offre.contrat not in recherche["contrats"]:
        limites.append((35 if offre.contrat in ("Stage", "Alternance", "Freelance") else 55, f"{offre.contrat} hors de tes choix"))
    if offre.niveau == "direction":
        limites.append((30, "poste de direction"))
    elif offre.niveau == "senior":
        limites.append((55, "poste senior"))
    if offre.experience_min is not None and offre.experience_min - recherche["experience_ans"] >= 3:
        limites.append((55, f"{offre.experience_min:g} ans d'expérience demandés"))
    if detail["lieu"]["points"] == 0:
        limites.append((25, "poste à l'étranger"))
    elif detail["lieu"]["points"] == 2:
        limites.append((50, "hors de ta région"))
    if offre.famille and offre.famille not in recherche["familles"]:
        limites.append((70, "hors de tes métiers cibles"))
    plafond_salaire = offre.salaire_max or offre.salaire_min
    if plafond_salaire and plafond_salaire < (recherche.get("salaire_min") or 0):
        limites.append((60, "salaire sous ton minimum"))
    return limites


def noter(offre: Offre, profil: Profil | dict[str, float], recherche: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Calcule (score, détail). `profil` peut être le dict de niveaux déjà calculé."""
    niveaux = profil.niveaux() if isinstance(profil, Profil) else profil
    annees = float(recherche.get("experience_ans") or 0)
    detail: dict[str, Any] = {
        "competences": _competences(offre, niveaux, offre.famille in recherche["familles"]),
        "metier": _metier(offre, recherche["familles"]),
        "experience": _experience(offre, annees),
        "lieu": _lieu(offre, recherche["regions"], recherche["teletravail_ok"]),
        "contrat": _contrat(offre, recherche["contrats"]),
    }
    for cle, bloc in detail.items():
        bloc["max"] = MAX[cle]
    total = sum(b["points"] for b in detail.values())
    limites = _plafonds(offre, recherche, detail)
    if limites:
        borne, raison = min(limites)
        ramene = round(borne - (100 - total) * 0.25)  # garde l'ordre entre offres plafonnées
        if ramene < total:
            detail["plafond"] = {"valeur": borne, "raison": raison, "avant": total}
            total = ramene
    return int(total), detail


def appliquer(offre: Offre, niveaux: dict[str, float], recherche: dict[str, Any]) -> None:
    offre.score, offre.score_detail = noter(offre, niveaux, recherche)
