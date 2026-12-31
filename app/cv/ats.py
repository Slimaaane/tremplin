"""Relit le PDF comme un logiciel de tri (ATS) et compare ses mots-clés à ceux de l'offre."""

from __future__ import annotations

import re
from typing import Any

from ..competences import extraire, sans_accents
from ..modeles import Offre
from ..profil import Profil
from . import latex

_DOUCES = {"Documentation", "Formation des utilisateurs", "Gestion de projet"}


def analyser(pdf: bytes, pages: int, offre: Offre | None, profil: Profil, langue: str) -> dict[str, Any]:
    texte = latex.texte(pdf)
    plat = sans_accents(texte).lower()
    niveaux = profil.niveaux()
    presentes = {c["nom"] for c in extraire(texte)}
    detail: dict[str, Any] = {"mots": len(re.findall(r"\w+", texte)), "pages": pages}

    if offre and offre.competences:
        couvertes, oubliees, absentes = [], [], []
        gagne = total = possible = 0.0
        for c in offre.competences:
            total += c["poids"]
            fiche = {"nom": c["nom"], "forme": c.get("forme", c["nom"]), "poids": c["poids"], "souhaite": c.get("souhaite", False)}
            if c["nom"] in presentes:
                couvertes.append(fiche)
                gagne += c["poids"]
                possible += c["poids"]
            elif niveaux.get(c["nom"]):
                oubliees.append(fiche)
                possible += c["poids"]
            else:
                absentes.append(fiche | {"douce": c["nom"] in _DOUCES})
        detail |= {
            "couverture": round(100 * gagne / total) if total else None,
            "atteignable": round(100 * possible / total) if total else None,
            "couvertes": couvertes, "oubliees": oubliees, "absentes": absentes,
        }

    i = profil.identite
    chiffres = re.sub(r"\D", "", texte)
    controles = [
        ("Tient sur une page", pages == 1, "Retire un projet ou raccourcis une réalisation."),
        ("Nom, e-mail et téléphone lisibles", bool(i.nom and i.email and i.telephone) and sans_accents(i.nom).lower() in plat and i.email.lower() in texte.lower()
         and re.sub(r"\D", "", i.telephone) in chiffres, "Vérifie tes coordonnées dans Mon profil."),
        ("Texte propre, sans icône parasite", not re.search(r"[\ue000-\uf8ff\ufffd]", texte), "Une icône est lue comme du texte."),
        ("Longueur équilibrée", 250 <= detail["mots"] <= 750, f"{detail['mots']} mots : vise entre 300 et 700."),
        ("Résultats chiffrés", len(re.findall(r"\b\d[\d\s,.]*(?:%|\b)", texte.split(i.email or "\0")[-1])) >= 6, "Ajoute des volumes, des durées ou des gains."),
    ]
    if offre:
        controles.append(("Même langue que l'offre", offre.langue == langue, "L'annonce est en anglais. Garde le français, ou passe en anglais si elle demande un CV en anglais."
                          if offre.langue == "en" else "L'annonce est en français."))
        mots = [m for m in re.findall(r"[a-z]{3,}", sans_accents(offre.titre).lower()) if m in ("data", "analyst", "analyste", "engineer", "consultant", "developpeur", "bi", "business", "analytics", "scientist")]
        entete = " ".join(plat.split("\n")[:4])
        controles.append(("Le titre reprend celui du poste", not mots or any(m in entete for m in mots), "Reprends l'intitulé de l'offre dans le titre."))
    detail["controles"] = [{"texte": t, "ok": bool(ok), "conseil": "" if ok else conseil} for t, ok, conseil in controles]
    return detail
