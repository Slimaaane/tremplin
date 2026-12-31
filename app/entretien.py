"""Préparation d'entretien : fiche par offre et cartes de révision espacée."""

from __future__ import annotations

import json
import random
from datetime import timedelta
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, ia, profil
from .analyse import de, titre_propre
from .competences import PAR_NOM
from .config import iso, maintenant
from .cv.adaptation import Options, Plan
from .modeles import Candidature, Reglage, Revision

# Jours d'attente avant de revoir une carte, selon le nombre de réussites d'affilée.
INTERVALLES = [0, 1, 3, 7, 16, 35]


@lru_cache(maxsize=1)
def questions() -> list[dict[str, Any]]:
    connues = json.loads((config.SEED / "questions.json").read_text(encoding="utf-8"))
    for q in connues:
        q["tags"] = [t for t in q["tags"] if t in PAR_NOM]
    return connues


@lru_cache(maxsize=1)
def dax() -> dict[str, Any]:
    """Exercices de DAX corrigés, sur un petit modèle en étoile. Rien n'est exécuté ici : on écrit, puis on compare."""
    return json.loads((config.SEED / "dax.json").read_text(encoding="utf-8"))


def cartes(s: Session, theme: str | None = None, competences: set[str] | None = None) -> dict[str, Any]:
    """Cartes à revoir en premier : jamais vues ou dont la date est passée."""
    suivi = {r.question: r for r in s.scalars(select(Revision))}
    maint, liste = maintenant(), []
    for q in questions():
        if theme and q["theme"] != theme:
            continue
        if competences is not None and not competences.intersection(q["tags"]):
            continue
        r = suivi.get(q["id"])
        liste.append({**q, "niveau_acquis": r.niveau if r else 0, "vues": r.vues if r else 0, "a_revoir": r is None or r.prochaine_le <= maint, "prochaine_le": iso(r.prochaine_le) if r else None})
    liste.sort(key=lambda q: (not q["a_revoir"], q["niveau_acquis"], q["niveau"]))
    themes = {}
    for q in questions():
        t = themes.setdefault(q["theme"], {"nom": q["theme"], "total": 0, "acquises": 0})
        t["total"] += 1
        t["acquises"] += (suivi[q["id"]].niveau >= 3) if q["id"] in suivi else 0
    return {"cartes": liste, "themes": list(themes.values())}


def repondre(s: Session, question: str, su: bool) -> dict[str, Any]:
    if question not in {q["id"] for q in questions()}:
        raise KeyError(question)
    r = s.get(Revision, question)
    if r is None:
        r = Revision(question=question, niveau=0, vues=0, reussies=0)
        s.add(r)
    r.vues += 1
    r.reussies += su
    r.niveau = min(r.niveau + 1, len(INTERVALLES) - 1) if su else 0
    r.prochaine_le = maintenant() + (timedelta(days=INTERVALLES[r.niveau]) if su else timedelta(minutes=10))
    s.flush()
    return {"niveau": r.niveau, "prochaine_le": iso(r.prochaine_le)}


# ------------------------------------------------------------- simulation

SIMULATIONS = ("complet", "rh", "technique", "cas")
_COMPORTEMENT, _CAS = "Métier et comportement", "Étude de cas"
_SECONDES = {_COMPORTEMENT: 120, _CAS: 300}  # 90 secondes pour une question technique


def simulation(s: Session, genre: str, c: Candidature | None = None, graine: int | None = None) -> dict[str, Any]:
    """Une série chronométrée : d'abord ce que l'offre demande et ce que tu sais le moins."""
    alea = random.Random(graine)
    toutes = cartes(s)["cartes"]
    alea.shuffle(toutes)
    offre = c.offre if c else None
    voulues = {x["nom"] for x in offre.competences} if offre and offre.competences else {n for n, f in profil.lire(s).niveaux().items() if f >= 0.6}
    toutes.sort(key=lambda q: (not voulues.intersection(q["tags"]), not q["a_revoir"], q["niveau_acquis"]))
    par_id = {q["id"]: q for q in toutes}
    fixes = ("com_presentation", "com_pourquoi_nous", "com_questions")

    def techniques(nb: int) -> list[dict[str, Any]]:
        """Deux questions au plus par thème, de la plus simple à la plus difficile."""
        prises: list[dict[str, Any]] = []
        for q in toutes:
            if q["theme"] not in _SECONDES and sum(x["theme"] == q["theme"] for x in prises) < 2 and len(prises) < nb:
                prises.append(q)
        return sorted(prises, key=lambda q: q["niveau"])

    comportement = [q for q in toutes if q["theme"] == _COMPORTEMENT and q["id"] not in fixes]
    cas = [q for q in toutes if q["theme"] == _CAS]
    debut, fin = [par_id[i] for i in fixes[:2]], [par_id[fixes[2]]]
    serie = {
        "complet": lambda: debut + comportement[:1] + techniques(3) + cas[:1] + fin,
        "rh": lambda: debut + comportement[:4] + fin,
        "technique": lambda: techniques(6),
        "cas": lambda: sorted(cas[:3], key=lambda q: q["niveau"]),
    }[genre]()
    questions_posees = []
    for q in serie:
        texte = q["question"]
        if q["id"] == "com_pourquoi_nous" and c and c.entreprise:
            texte = f"Pourquoi {c.entreprise} ?"
        questions_posees.append({"id": q["id"], "theme": q["theme"], "question": texte, "reponse": q["reponse"], "duree_s": _SECONDES.get(q["theme"], 90)})
    return {"genre": genre, "pour": {"id": c.id, "poste": titre_propre(c.poste), "entreprise": c.entreprise} if c else None, "questions": questions_posees}


def simulations(s: Session) -> list[dict[str, Any]]:
    ligne = s.get(Reglage, "simulations")
    return ligne.valeur if ligne else []


def noter_simulation(s: Session, genre: str, duree_s: int, notes: dict[str, int], pour: str = "") -> list[dict[str, Any]]:
    """Garde le bilan. « Bien » compte comme une carte sue, « À retravailler » la remet au programme du jour."""
    valeurs = list(notes.values())
    for ident, note in notes.items():
        if note != 1:
            repondre(s, ident, note == 2)
    bilan = {"quand": iso(maintenant()), "genre": genre, "pour": pour, "duree_s": duree_s, "total": len(valeurs), "bien": valeurs.count(2), "correct": valeurs.count(1), "faible": valeurs.count(0)}
    ligne = s.get(Reglage, "simulations")
    if ligne:
        ligne.valeur = [bilan, *ligne.valeur][:50]
    else:
        s.add(Reglage(cle="simulations", valeur=[bilan]))
    s.flush()
    return simulations(s)


def _preuves(p: profil.Profil, demandees: list[str], maximum: int = 6) -> list[dict[str, str]]:
    """Tes réalisations à citer, chacune avec toutes les compétences demandées qu'elle démontre."""
    realisations = [(e.entreprise, pt) for e in p.experiences for pt in e.points] + [(e.nom.fr, pt) for e in p.projets for pt in e.points]
    restantes = [d for d in demandees if any(d in pt.tags for _, pt in realisations)]
    choisies: list[tuple[str, Any, list[str]]] = []
    while restantes and len(choisies) < maximum:
        ou, point = max((x for x in realisations if restantes[0] in x[1].tags), key=lambda x: sum(r in x[1].tags for r in restantes))
        choisies.append((ou, point, [r for r in restantes if r in point.tags]))
        restantes = [r for r in restantes if r not in point.tags]
    # Peu de compétences demandées : une deuxième preuve vaut mieux qu'une fiche vide.
    prises = {id(pt) for _, pt, _ in choisies}
    autres = [(ou, pt, [d for d in demandees if d in pt.tags]) for ou, pt in realisations if id(pt) not in prises]
    choisies += sorted((x for x in autres if x[2]), key=lambda x: -len(x[2]))[: max(0, 4 - len(choisies))]
    return [{"competence": ", ".join(noms), "texte": pt.fr, "ou": ou} for ou, pt, noms in choisies]


def fiche(s: Session, c: Candidature, avec_ia: bool = False) -> dict[str, Any]:
    """Fiche de préparation : ce que l'offre demande, tes preuves, tes écarts, les questions probables."""
    p, o = profil.lire(s), c.offre
    plan = Plan(p, o, Options())
    demandees = [x["nom"] for x in (o.competences if o else [])]
    ecarts = [{"nom": x["nom"], "souhaite": x.get("souhaite", False), "proche": _proche(x["nom"], plan.niveaux)}
              for x in (o.competences if o else []) if not plan.niveaux.get(x["nom"])][:6]
    cibles = set(demandees)
    ordre = {n: i for i, n in enumerate(demandees)}
    techniques = [q for q in questions() if cibles.intersection(q["tags"])]
    techniques.sort(key=lambda q: (min(ordre.get(t, 99) for t in q["tags"]), q["niveau"]))
    comportement = [q for q in questions() if q["theme"] == _COMPORTEMENT and q not in techniques]
    sortie: dict[str, Any] = {
        "poste": titre_propre(c.poste), "entreprise": c.entreprise, "preuves": _preuves(p, demandees), "ecarts": ecarts,
        "questions": [{"id": q["id"], "theme": q["theme"], "question": q["question"], "reponse": q["reponse"]} for q in (comportement[:2] + techniques[:8] + comportement[2:5])],
        "a_demander": [
            "Quelles décisions ce poste doit-il aider à prendre dans les six premiers mois ?",
            "D'où viennent les données aujourd'hui, et quelle confiance leur accordez-vous ?",
            "Comment l'équipe data est-elle organisée, et avec qui travaillerais-je au quotidien ?",
            "Quels outils sont en place, et lesquels vont changer ?",
            "Quelle est la suite du processus, et sous quel délai ?",
        ],
        "a_verifier": [x for x in (
            f"Le site et l'actualité {de(c.entreprise)}" if c.entreprise else "",
            f"Le trajet jusqu'à {o.ville} ({o.distance_km} km)" if o and o.distance_km else "",
            f"La fourchette affichée : {o.salaire_texte}" if o and o.salaire_texte else "Le salaire n'est pas affiché : prépare ta fourchette",
            "L'offre est en anglais : prépare ta présentation dans les deux langues" if o and o.langue == "en" else "",
        ) if x],
        "genere_le": iso(maintenant()), "moteur": "regles",
    }
    if avec_ia and o:
        r = ia.fiche_entretien(s, p, o, "fr")
        sortie |= {"moteur": "ia", "resume": r.resume_poste, "points_forts": r.points_forts, "points_faibles": r.points_faibles,
                   "questions_ia": [q.model_dump() for q in r.questions], "a_demander": r.a_demander or sortie["a_demander"]}
    return sortie


_PARENTS = {
    "Snowflake": "PostgreSQL", "BigQuery": "PostgreSQL", "Redshift": "PostgreSQL", "SQL Server": "PostgreSQL", "Oracle": "PostgreSQL", "Databricks": "Spark",
    "Tableau": "Power BI", "Looker": "Power BI", "Looker Studio": "Power BI", "Qlik": "Power BI", "MicroStrategy": "Power BI", "Metabase": "Power BI", "Superset": "Power BI",
    "SAP BusinessObjects": "Power BI", "dbt": "SQL", "Talend": "Airflow", "Informatica": "Airflow", "Alteryx": "Python", "Dataiku": "Python", "Azure Synapse / Data Factory": "Airflow",
    "Microsoft Fabric": "Power BI", "Power Query": "Power BI", "Excel": "Power BI", "VBA": "Python", "SAS": "Python", "Scala": "Spark", "Kubernetes": "Docker", "Fivetran / Airbyte": "Airflow",
    "Prévision": "Statistiques", "A/B testing": "Statistiques", "Google Sheets": "Power BI", "GCP": "Docker", "Azure": "Docker",
}


def _proche(nom: str, niveaux: dict[str, float]) -> str | None:
    """Compétence voisine déjà acquise, pour présenter l'écart honnêtement."""
    voisin = _PARENTS.get(nom)
    return voisin if voisin and niveaux.get(voisin, 0) >= 0.8 else None
