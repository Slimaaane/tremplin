"""Tes histoires d'entretien : une réalisation, quatre temps, et les questions auxquelles elle répond."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import profil
from .config import iso
from .modeles import Histoire, Reglage

PARTIES = ("situation", "tache", "action", "resultat")

THEMES = {
    "reussite": "Une réussite",
    "difficulte": "Une difficulté surmontée",
    "equipe": "Un travail en équipe",
    "client": "Un client exigeant",
    "erreur": "Une erreur et sa leçon",
    "initiative": "Une initiative",
    "apprentissage": "Un outil appris vite",
    "delai": "Un délai serré",
}

MOTS_MINUTE = 150  # débit d'une présentation orale posée


def mesurer(texte: str) -> dict[str, int]:
    mots = len(re.findall(r"\w+(?:['’-]\w+)*", texte))
    return {"mots": mots, "duree_s": round(60 * mots / MOTS_MINUTE)}


def en_dict(h: Histoire) -> dict[str, Any]:
    return {
        "id": h.id, "titre": h.titre, "source": h.source, **{p: getattr(h, p) for p in PARTIES},
        "themes": h.themes, "manque": [p for p in PARTIES if not getattr(h, p).strip()],
        **mesurer(" ".join(getattr(h, p) for p in PARTIES)), "maj_le": iso(h.maj_le),
    }


def _titre(texte: str) -> str:
    """Le début d'une ligne de CV, coupé avant la parenthèse, les deux-points ou la fin de phrase."""
    court = re.split(r"\s+\(|\s*:\s|,\s", texte, maxsplit=1)[0].strip(" .")
    if len(court) <= 90:
        return court
    return court[:90].rsplit(" ", 1)[0] + "…"


def propositions(p: profil.Profil, prises: set[str]) -> list[dict[str, Any]]:
    """Ce que ton CV affirme déjà : chaque ligne peut devenir une question d'entretien."""
    sortie = [
        {"source": pt.id, "titre": _titre(pt.fr), "ou": e.entreprise, "action": pt.fr, "themes": []}
        for e in p.experiences if not e.optionnel for pt in e.points
    ]
    sortie += [
        {"source": e.id, "titre": e.nom.fr, "ou": e.contexte.fr or "projet", "action": "\n".join(pt.fr for pt in e.points),
         "themes": ["equipe"] if re.search(r"équipe|binôme", e.contexte.fr) else []}
        for e in p.projets if e.actif and e.points
    ]
    return [x for x in sortie if x["source"] and x["source"] not in prises]


def presentation(s: Session) -> dict[str, Any]:
    """Ta réponse à « Présente-toi » : la tienne, sinon la présentation courte du profil comme point de départ."""
    ligne = s.get(Reglage, "presentation")
    texte = ligne.valeur if ligne else profil.lire(s).reponse("presentation")
    return {"texte": texte, "a_ecrire": ligne is None, **mesurer(texte)}


def ecrire_presentation(s: Session, texte: str) -> None:
    ligne = s.get(Reglage, "presentation")
    if not texte.strip():
        if ligne:
            s.delete(ligne)
    elif ligne:
        ligne.valeur = texte.strip()
    else:
        s.add(Reglage(cle="presentation", valeur=texte.strip()))
    s.flush()


def tout(s: Session) -> dict[str, Any]:
    connues = [en_dict(h) for h in s.scalars(select(Histoire).order_by(Histoire.creee_le, Histoire.id))]
    pretes = [h for h in connues if not h["manque"]]
    return {
        "histoires": connues, "pretes": len(pretes),
        "themes": [{"cle": c, "nom": n, "n": sum(c in h["themes"] for h in pretes)} for c, n in THEMES.items()],
        "propositions": propositions(profil.lire(s), {h["source"] for h in connues}),
        "presentation": presentation(s),
    }
