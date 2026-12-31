"""Ce que les recruteurs voient de toi en ligne : profil LinkedIn et portfolio.

Les textes viennent du profil, comme les CV. Rien n'est publié d'ici : tu copies, ou tu mets toi-même la page en ligne."""

from __future__ import annotations

import re

from sqlalchemy.orm import Session

from .. import reglages
from ..profil import Accroche, Formation, Profil

DOMAINES = {
    "data_analyst": ("analyse de données", "data analysis"), "bi": ("BI", "BI"), "analytics_engineer": ("analytics engineering", "analytics engineering"),
    "data_engineer": ("data engineering", "data engineering"), "data_scientist": ("data science", "data science"), "business_analyst": ("business analysis", "business analysis"),
    "projet_data": ("conseil data", "data consulting"), "gouvernance": ("gouvernance des données", "data governance"),
}
MOIS = {"fr": ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."],
        "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]}


def cible(s: Session, p: Profil) -> Accroche | None:
    """L'accroche du premier métier visé : c'est elle qui donne le ton."""
    familles = reglages.lire(s, "recherche")["familles"]
    return p.accroche(familles[0] if familles else None)


def metier(p: Profil, accroche: Accroche | None, langue: str) -> str:
    """« Data Analyst » et ton outil de BI principal, quand tu l'utilises en entreprise."""
    titre = accroche.titre.dans(langue) if accroche else ""
    outil = next((c.libelle(langue) for c in p.competences if c.groupe == "bi" and c.niveau == 3), "")
    return f"{titre} {outil}".strip() if outil and outil.lower() not in titre.lower() else titre


def diplome(f: Formation, langue: str) -> str:
    """« Master Data Engineering & IA (M2 en cours) » -> « Master Data Engineering & IA »."""
    return re.sub(r"\s*\([^)]*\)", "", f.diplome.dans(langue)).strip()


def mois(date: str, langue: str) -> str:
    """« 2025-09 » -> « sept. 2025 »."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", date.strip())
    if not m:
        return date
    return f"{MOIS[langue][int(m[2]) - 1]} {m[1]}" if m[2] and 1 <= int(m[2]) <= 12 else m[1]


def periode(debut: str, fin: str, langue: str) -> str:
    """« juin - août 2024 », « nov. 2024 - janv. 2025 »."""
    if debut[:4] == fin[:4] and len(debut) == 7 and debut != fin:
        return f"{mois(debut, langue).split(' ')[0]} - {mois(fin, langue)}"
    return mois(debut, langue) if debut == fin else f"{mois(debut, langue)} - {mois(fin, langue)}"


def disponibilite(p: Profil, langue: str) -> str:
    """« Disponible en septembre 2027 », seulement si ta réponse est une date."""
    m = re.fullmatch(r"\s*(?:en |à partir de |dès )?([a-zéûô]+)\s+(20\d\d)\s*\.?\s*", p.reponse("disponibilite"), re.I)
    if not m:
        return ""
    from ..calendrier import MOIS as NOMS

    nom = m[1].lower()
    if nom not in NOMS["fr"]:
        return ""
    if langue == "en":
        return f"Available from {NOMS['en'][NOMS['fr'].index(nom)].capitalize()} {m[2]}"
    return f"Disponible en {nom} {m[2]}"


def adresse(lien: str) -> str:
    """Lien web sûr et complet, vide s'il ne ressemble pas à une adresse."""
    lien = lien.strip()
    if re.match(r"https?://[^\s/]+\.[^\s]+$", lien, re.I):
        return lien
    return f"https://{lien}" if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:/\S*)?", lien) else ""


def enumerer(mots: list[str], langue: str) -> str:
    lien = "or" if langue == "en" else "ou"
    return mots[0] if len(mots) == 1 else f"{', '.join(mots[:-1])} {lien} {mots[-1]}" if mots else ""
