"""Dates dites en toutes lettres : ta disponibilité et le début des offres."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from .competences import sans_accents

MOIS = {
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "en": "January February March April May June July August September October November December".split(),
}
_RANG = {sans_accents(x).lower(): i for lot in MOIS.values() for i, x in enumerate(lot)}
_NOMS = "|".join(_RANG)
_DATE = re.compile(rf"(?:(\d{{1,2}})(?:er)? )?({_NOMS})(?: (20\d\d))?")
VITE = "des_que_possible"


# ------------------------------------------------------- ta disponibilité


def lire(reponse: str) -> tuple[str, str | tuple[str | None, int, str | None] | None]:
    """« Disponible le 1er septembre 2027 » -> (texte sans « disponible », (jour, mois de 0 à 11, année)).

    « maintenant » quand tu es libre tout de suite, None quand ce n'est pas une date."""
    texte = re.sub(r"^(?:je suis |i am )?(?:disponibilit[ée]|disponible|available)\b ?:? ?", "", " ".join(reponse.split()).rstrip(" ."), flags=re.I)
    brut = sans_accents(texte).lower()
    if re.search(r"maintenant|immediat|tout de suite|des que possible|\bnow\b", brut):
        return texte, "maintenant"
    jour_mois = re.sub(r"^(?:a partir (?:de |du |d')|des (?:le )?|en |le |from |in )", "", brut)
    if m := re.fullmatch(r"(?:(\d{1,2})/)?(\d{1,2})/(20\d\d)", jour_mois):
        return texte, (m[1], int(m[2]) - 1, m[3]) if 1 <= int(m[2]) <= 12 else None
    if m := _DATE.fullmatch(jour_mois):
        return texte, (m[1], _RANG[m[2]], m[3])
    return texte, None


def disponible_le(reponse: str, aujourd_hui: date) -> date | None:
    """Premier jour où tu peux commencer, si ta réponse est une date."""
    quand = lire(reponse)[1]
    if quand == "maintenant":
        return aujourd_hui
    if quand is None:
        return None
    jour, mois, an = quand
    annee = int(an) if an else aujourd_hui.year + (mois + 1 < aujourd_hui.month)
    return date(annee, mois + 1, max(1, min(int(jour or 1), 28)))


# ------------------------------------------------------ début d'une offre

_AMORCE = (r"\b(?:prise de (?:poste|fonctions?)|date de (?:debut|demarrage|prise de poste|disponibilite)|demarrage|debut(?: (?:souhaite|prevu|du contrat|de mission|de contrat))?|"
           r"a pourvoir|poste ouvert|start(?:ing)? date|starting|start|joining date|availability|disponibilite)\b")
_LIENS = (r"[ :,\-(]{0,4}(?:(?:souhaitee?|prevue?|ideale?|estimee?|envisagee?|est|sera|le|la|en|du|de|des|a|au|partir|compter|debut|courant|fin|mi|on|in|from|as|of|by|early|mid|late|is|date|:|-|,)"
          r" ?[:\-]? ?){0,6}")
_DEBUT = re.compile(rf"{_AMORCE}{_LIENS}(?:(?P<vite>des que possible|a\.?s\.?a\.?p\b|immediat\w*|as soon as possible|immediately)|(?:\d{{1,2}}(?:er)? )?\b(?P<mois>{_NOMS})\b(?: (?P<an>20\d\d))?|"
                    r"(?:\d{1,2}/)?(?P<chiffre>\d{1,2})/(?P<an2>20\d\d))")


def debut(texte: str, publiee: datetime | None) -> str | None:
    """Début annoncé par l'offre : « 2027-02 », « des_que_possible », ou rien si elle ne le dit pas."""
    t = re.sub(r"\s+", " ", sans_accents(texte).lower())
    for m in _DEBUT.finditer(t):
        if m["vite"]:
            return VITE
        if m["chiffre"]:
            if 1 <= int(m["chiffre"]) <= 12:
                return f"{m['an2']}-{int(m['chiffre']):02d}"
            continue
        if m["mois"] in ("may", "march") and not m["an"] and not re.search(r"(?::|\bin|\bfrom|\bof) ?$", t[m.start():m.start("mois")]):
            continue  # « start may require » n'est pas le mois de mai
        mois = _RANG[m["mois"]] + 1
        repere = publiee or datetime.now()
        return f"{int(m['an']) if m['an'] else repere.year + (mois < repere.month)}-{mois:02d}"
    return None


def accord(debut_: str | None, dispo: date | None, aujourd_hui: date) -> dict[str, Any] | None:
    """Le début de l'offre comparé à ta disponibilité. « tot » : trois mois ou plus avant toi."""
    if not debut_:
        return None
    if debut_ == VITE:
        an, mois, dire = aujourd_hui.year, aujourd_hui.month, "Dès que possible"
    else:
        an, mois = map(int, debut_.split("-"))
        dire = f"{MOIS['fr'][mois - 1].capitalize()} {an}"
    ecart = (dispo.year - an) * 12 + dispo.month - mois if dispo else 0
    return {"dire": dire, "vite": debut_ == VITE, "etat": "inconnu" if not dispo else "tot" if ecart >= 3 else "ok"}


def dire_mois(d: date) -> str:
    return f"{MOIS['fr'][d.month - 1]} {d.year}"
