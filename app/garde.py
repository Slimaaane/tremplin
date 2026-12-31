"""Garde-fou : un texte généré ne doit rien affirmer que le profil ne contient pas.

On compare les chiffres et les outils cités aux seules sources autorisées (profil, offre).
Un texte qui dépasse est refusé et le texte d'origine reste en place.
"""

from __future__ import annotations

import re

from .competences import extraire, sans_accents
from .profil import Profil

_NOMBRES = {"un": "1", "une": "1", "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8",
            "neuf": "9", "dix": "10", "two": "2", "three": "3", "four": "4", "five": "5", "eight": "8", "ten": "10"}
# Toujours permis : savoir-être et mots généraux du métier.
_LIBRES = {"Documentation", "Gestion de projet", "Formation des utilisateurs", "Recueil du besoin", "Reporting", "KPI", "Tableaux de bord",
           "Data visualisation", "Business Intelligence", "Automatisation", "Anglais", "API REST", "Statistiques"}


def nombres(texte: str) -> set[str]:
    t = sans_accents(texte).lower()
    trouves = {re.sub(r"[\s.,](?=\d{3}\b)", "", n).replace(",", ".").rstrip(".") for n in re.findall(r"\d[\d\s.,]*\d|\d", t)}
    morceaux = set()
    for n in trouves:
        morceaux.update(x for x in re.split(r"\s+", n) if x)
    return morceaux


def verifier(texte: str, profil: Profil, autorise: str = "") -> list[str]:
    """Liste des affirmations non justifiées (vide = texte accepté)."""
    source = profil.corpus() + " " + autorise
    permis = nombres(source) | {v for k, v in _NOMBRES.items() if re.search(rf"\b{k}\b", sans_accents(source).lower())}
    problemes = [f"le nombre « {n} » n'est pas dans ton profil" for n in sorted(nombres(texte) - permis)]
    connues = set(profil.niveaux()) | _LIBRES | {c["nom"] for c in extraire(source)}
    problemes += [f"« {c['forme']} » n'est pas dans ton profil" for c in extraire(texte) if c["nom"] not in connues]
    return problemes


def verifier_cv(texte: str, original: str, profil: Profil) -> list[str]:
    """Pour une réalisation reformulée : mêmes outils et mêmes chiffres que l'original, pas ceux d'un autre projet."""
    problemes = [f"nombre ajouté : {n}" for n in sorted(nombres(texte) - nombres(original))]
    avant = {c["nom"] for c in extraire(original)} | _LIBRES
    problemes += [f"outil ajouté : {c['forme']}" for c in extraire(texte) if c["nom"] not in avant]
    if len(texte) > 1.6 * len(original) + 40:
        problemes.append("texte trop long")
    return problemes
