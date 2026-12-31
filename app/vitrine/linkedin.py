"""Textes à coller sur LinkedIn, tirés du profil et coupés aux limites du site."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from .. import analyse, reglages, stats
from ..competences import PAR_NOM
from ..profil import Competence, Profil
from . import DOMAINES, adresse, cible, diplome, disponibilite, enumerer, metier, mois, periode

# Relevées en décembre 2026 dans plusieurs guides ; LinkedIn ne les publie pas toutes.
LIMITES = {"titre": 220, "infos": 2600, "experience": 2000, "poste": 100, "competences": 50}
REGIONS = {"11": ("Île-de-France", "the Paris area")}

MOTS = {
    "fr": {"ici": "En entreprise, chez {0} :", "projets": "Quelques projets :", "outils": "Outils : {0}.", "certif": "Certification en préparation : {0}.", "certifs": "Certifications : {0}.",
           "langues": "Langues : {0}.", "joindre": "Pour me joindre : un message ici{0}.", "ou": " ou {0}", "cherche": "Je cherche un poste en {0}, en {1}", "en": ", en {0}", "chez": "chez", "technique": "Outils : {0}"},
    "en": {"ici": "At work, at {0}:", "projets": "A few projects:", "outils": "Tools: {0}.", "certif": "Certification in progress: {0}.", "certifs": "Certifications: {0}.",
           "langues": "Languages: {0}.", "joindre": "To reach me: a message here{0}.", "ou": " or {0}", "cherche": "I am looking for a {0} position in {1}", "en": ", in {0}", "chez": "at", "technique": "Tools: {0}"},
}


def competences(s: Session, p: Profil) -> list[Competence]:
    """D'abord ce que tu fais en entreprise, puis ce que les offres demandent le plus. Sans les notions : LinkedIn n'affiche pas de niveau."""
    demande = {c["nom"]: c["nb"] for c in stats.marche(s)["competences"]}
    solides = [c for c in p.competences if c.niveau >= 2]
    coeur = ("bi", "langages", "bdd", "data_eng", "ia")
    return sorted(solides, key=lambda c: (-c.niveau, c.groupe not in coeur, -max((demande.get(r, 0) for r in c.references()), default=0)))


def titres(p: Profil, tri: list[Competence], accroche: Any, langue: str) -> list[str]:
    nom = metier(p, accroche, langue)
    outils = [x for c in tri if c.groupe in ("bi", "langages", "bdd", "data_eng") and len(x := c.libelle(langue)) <= 14 and x.lower() not in nom.lower()]
    etude = diplome(p.formations[0], langue) if p.formations else ""
    dispo = disponibilite(p, langue)
    poste = p.en_poste()
    sortie = []
    for nb in (4, 3, 2):  # les outils sont ce qu'on raccourcit d'abord
        x = " | ".join(m for m in (nom, ", ".join(outils[:nb]), etude, dispo) if m)
        if len(x) <= LIMITES["titre"]:
            sortie.append(x)
            break
    if poste:
        actuel = poste.poste.dans(langue).replace(", alternance", " en alternance").replace(", stage", " en stage")
        x = " | ".join(m for m in (f"{actuel} {MOTS[langue]['chez']} {poste.entreprise}" if poste.entreprise else actuel, etude, dispo) if m)
        if len(x) <= LIMITES["titre"]:
            sortie.append(x)
    return sortie


def _recherche(s: Session, p: Profil, langue: str) -> str:
    regl, m = reglages.lire(s, "recherche"), MOTS[langue]
    i = langue == "en"
    domaines = [DOMAINES[f][i] for f in regl["familles"] if f in DOMAINES][:3]
    contrats = {"CDI": "permanent", "CDD": "fixed-term"} if i else {}
    voulus = [contrats.get(c, c) for c in regl["contrats"] if c in ("CDI", "CDD")]
    if not domaines or not voulus:
        return ""
    lieu = REGIONS.get(regl["regions"][0]) if len(regl["regions"]) == 1 else None
    dispo = disponibilite(p, langue)
    fin = f"{', from ' if i else ', à partir de '}{dispo.removeprefix('Available from ').removeprefix('Disponible en ')}" if dispo else ""
    return m["cherche"].format(enumerer(voulus, langue), enumerer(domaines, langue)) + (m["en"].format(lieu[i]) if lieu else "") + fin + "."


def infos(s: Session, p: Profil, tri: list[Competence], accroche: Any, langue: str, email: bool) -> str:
    m = MOTS[langue]
    famille = (reglages.lire(s, "recherche")["familles"] or [""])[0]
    poste = p.en_poste()
    projets = sorted((x for x in p.projets if x.actif and x.points), key=lambda x: (x.familles.index(famille) if famille in x.familles else 99))
    certifs = [c for c in p.certifications if not c.en_cours]
    prevues = [c.nom for c in p.certifications if c.en_cours]
    contact = m["ou"].format(p.identite.email) if email and p.identite.email else ""
    for nb_projets, nb_points in ((3, 5), (3, 4), (2, 3), (1, 2), (0, 1)):  # on raccourcit jusqu'à tenir
        blocs = [accroche.texte.dans(langue) if accroche else "", _recherche(s, p, langue)]
        if poste and poste.points:
            blocs.append("\n".join([m["ici"].format(poste.entreprise), *[f"• {x.dans(langue)}" for x in poste.points[:nb_points]]]))
        if nb_projets and projets:
            blocs.append("\n".join([m["projets"], *[f"• {x.nom.dans(langue)}{f' ({x.contexte.dans(langue)})' if x.contexte.dans(langue) else ''}. {x.points[0].dans(langue)}" for x in projets[:nb_projets]]]))
        fin = [m["outils"].format(", ".join(c.libelle(langue) for c in tri[:12]))]
        if certifs:
            fin.append(m["certifs"].format(", ".join(c.nom for c in certifs)))
        if prevues:
            fin.append(m["certif"].format(", ".join(prevues)))
        if p.langues:
            fin.append(m["langues"].format(", ".join(f"{x.nom.dans(langue).lower() if langue == 'fr' else x.nom.dans(langue)} ({x.niveau.dans(langue)})" for x in p.langues)))
        blocs += ["\n".join(fin), m["joindre"].format(contact)]
        texte = "\n\n".join(b for b in blocs if b)
        if len(texte) <= LIMITES["infos"]:
            break
    return texte[: LIMITES["infos"]]


def _techniques(tri: list[Competence], points: list[Any], langue: str) -> list[str]:
    """Compétences utilisées en entreprise et citées par les étiquettes de ces réalisations."""
    tags = {t for x in points for t in x.tags if t in PAR_NOM}
    return [c.libelle(langue) for c in tri if c.niveau == 3 and tags & set(c.references())]


def textes(s: Session, p: Profil, langue: str = "fr", email: bool = False) -> dict[str, Any]:
    tri, accroche = competences(s, p), cible(s, p)
    experiences = []
    for e in p.experiences:
        if e.optionnel or not e.points:
            continue
        texte = "\n".join(f"• {x.dans(langue)}" for x in e.points)
        experiences.append({
            "id": e.id, "poste": e.poste.dans(langue)[: LIMITES["poste"]], "entreprise": e.entreprise, "lieu": e.lieu,
            "periode": periode(e.debut, e.fin, langue) if e.fin else f"{mois(e.debut, langue)} - {'present' if langue == 'en' else 'en cours'}",
            "texte": texte[: LIMITES["experience"]], "competences": _techniques(tri, e.points, langue)[:10]})
    famille = accroche.familles[0] if accroche and accroche.familles else ""
    projets = [{"id": x.id, "nom": x.nom.dans(langue), "lien": adresse(x.lien),
                "texte": "\n".join([*[y.dans(langue) for y in x.points], *([MOTS[langue]["technique"].format(x.stack)] if x.stack else [])])[: LIMITES["experience"]]}
               for x in sorted((y for y in p.projets if y.actif and y.points), key=lambda y: famille not in y.familles)[:5]]
    return {
        "titres": titres(p, tri, accroche, langue), "infos": infos(s, p, tri, accroche, langue, email), "experiences": experiences, "projets": projets,
        "competences": [c.libelle(langue) for c in tri][: LIMITES["competences"]], "notions": [c.libelle(langue) for c in p.competences if c.niveau == 1],
        "metiers": [analyse.FAMILLES[f] for f in reglages.lire(s, "recherche")["familles"] if f in analyse.FAMILLES][:5],
        "profil": adresse(p.identite.linkedin), "email": bool(p.identite.email), "limites": LIMITES,
    }
