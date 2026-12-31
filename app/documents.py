"""CV et lettres : création, modification, versions et fichiers PDF."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, ia, profil, reglages
from .analyse import famille, intitule, poste_vise, titre_propre
from .competences import sans_accents
from .config import iso, maintenant
from .cv import ats, latex, lettre
from .cv.adaptation import Options, Plan, ajuster, recomposer
from .modeles import Candidature, Document, Offre
from .profil import Profil


def _fragment(texte: str, limite: int) -> str:
    propre = re.sub(r"[^A-Za-z0-9]+", "_", sans_accents(texte)).strip("_")
    if len(propre) <= limite:
        return propre
    coupe = propre[:limite + 1]
    return coupe.rsplit("_", 1)[0] if "_" in coupe else propre[:limite]


def nom_fichier(type_: str, p: Profil, offre: Offre | None, langue: str) -> str:
    """CV_EXEMPLE_Camille_Data_Analyst_Veepee.pdf : le recruteur sait de qui et de quoi il s'agit."""
    prefixe = "CV" if type_ == "cv" else ("Cover_letter" if langue == "en" else "Lettre")
    morceaux = [prefixe, _fragment(p.identite.nom.upper(), 30), _fragment(p.identite.prenom, 30)]
    if offre:
        poste = intitule(offre.titre)
        if len(poste) > 40:
            poste = poste_vise(offre.titre, langue) or poste
        morceaux += [_fragment(poste, 40), _fragment(offre.entreprise, 30)]
    return "_".join(m for m in morceaux if m) + ".pdf"


def chemin(d: Document) -> Path | None:
    if not d.fichier:
        return None
    cible = (config.DOCUMENTS / d.fichier).resolve()
    return cible if cible.is_relative_to(config.DOCUMENTS.resolve()) and cible.is_file() else None


def _ranger(d: Document, pdf: bytes, p: Profil, offre: Offre | None) -> None:
    """Écrit le PDF et la source .tex côte à côte."""
    dossier = config.DOCUMENTS / str(d.id)
    dossier.mkdir(parents=True, exist_ok=True)
    nom = nom_fichier(d.type, p, offre, d.langue)
    for ancien in dossier.glob("*.pdf"):
        if ancien.name != nom:
            ancien.unlink()
    (dossier / nom).write_bytes(pdf)
    (dossier / "source.tex").write_text(d.latex, encoding="utf-8")
    d.fichier = f"{d.id}/{nom}"


def _cible(offre: Offre | None, candidature: Candidature | None) -> Offre | None:
    """Candidature ajoutée à la main : son poste et son entreprise suffisent pour viser le titre, la lettre et le nom du fichier.

    L'objet renvoyé n'est jamais enregistré : son identifiant reste vide."""
    if offre or not candidature:
        return offre
    return Offre(titre=candidature.poste, entreprise=candidature.entreprise, lieu=candidature.lieu, ville=candidature.lieu or None, langue="fr",
                 famille=famille(candidature.poste), competences=[], description="")


def _libelle(type_: str, offre: Offre | None) -> str:
    if offre is None:
        return "CV de base" if type_ == "cv" else "Lettre type"
    return f"{titre_propre(offre.titre)}, {offre.entreprise}" if offre.entreprise else titre_propre(offre.titre)


def langue_voulue(s: Session, offre: Offre | None) -> str:
    """Le français, même pour une annonce en anglais, sauf si tes réglages demandent de suivre l'annonce."""
    return "en" if offre and offre.langue == "en" and reglages.lire(s, "cv")["langue"] == "offre" else "fr"


def lire_options(s: Session, donnees: dict[str, Any], offre: Offre | None) -> Options:
    """Options envoyées par l'interface, complétées par les réglages."""
    defauts = reglages.lire(s, "cv")
    gabarit = donnees.get("gabarit") or defauts["gabarit"]
    couleur = donnees.get("couleur") or defauts["couleur"]
    langue = donnees.get("langue") or langue_voulue(s, offre)
    return Options(
        gabarit=gabarit if gabarit in latex.GABARITS else "classique",
        couleur=couleur if re.fullmatch(r"#[0-9A-Fa-f]{6}", couleur) else "#1F3A5F",
        langue="en" if langue == "en" else "fr",
        ordre="experience" if donnees.get("ordre") == "experience" else "competences",
        titre=(donnees.get("titre") or "").strip()[:120], accroche=(donnees.get("accroche") or "").strip()[:700],
        disponibilite=profil.lire(s).reponse("disponibilite") if donnees.get("disponibilite", True) else "",
        projets_imposes=list(donnees.get("projets_imposes") or []), projets_exclus=list(donnees.get("projets_exclus") or []),
    )


def _memoriser_options(o: Options, donnees: dict[str, Any]) -> dict[str, Any]:
    """Tes choix, pas leur résultat : une disponibilité encore vide n'est pas une disponibilité masquée."""
    return {"ordre": o.ordre, "projets_imposes": o.projets_imposes, "projets_exclus": o.projets_exclus, "disponibilite": bool(donnees.get("disponibilite", True))}


def choix(d: Document) -> dict[str, Any]:
    """Ce qu'il faut redemander pour refaire ce document dans le même style."""
    return {"gabarit": d.gabarit, "couleur": d.couleur, "langue": d.langue} | d.analyse.get("options", {})


# ---------------------------------------------------------------- création


def creer_cv(s: Session, offre: Offre | None, donnees: dict[str, Any], candidature: Candidature | None = None) -> Document:
    offre = _cible(offre, candidature)
    p, o = profil.lire(s), lire_options(s, donnees, offre)
    avis: dict[str, Any] = {}
    moteur = "regles"
    if donnees.get("ia") and offre and offre.id:
        r = ia.adapter_cv(s, p, offre, o.langue)
        moteur = "ia"
        o.reformulations = r["reformulations"]
        o.titre, o.accroche = o.titre or r.get("titre", ""), o.accroche or r.get("accroche", "")
        o.projets_imposes = o.projets_imposes or r["projets"]
        avis = {"conseils": r["conseils"], "refus": r["refus"]}
    contenu, source, resultat, espace = ajuster(Plan(p, offre, o))
    d = Document(type="cv", nom=_libelle("cv", offre), offre_id=offre.id if offre else None, candidature_id=candidature.id if candidature else None,
                 gabarit=o.gabarit, couleur=o.couleur, langue=o.langue, contenu=contenu, latex=source, pages=resultat.pages, moteur=moteur)
    d.analyse = ats.analyser(resultat.pdf, resultat.pages, offre, p, o.langue) | {"options": _memoriser_options(o, donnees), "espace": espace} | avis
    s.add(d)
    s.flush()
    _ranger(d, resultat.pdf, p, offre)
    if candidature:
        candidature.cv_id = d.id
    return d


def creer_lettre(s: Session, offre: Offre | None, donnees: dict[str, Any], candidature: Candidature | None = None) -> Document:
    offre = _cible(offre, candidature)
    p, o = profil.lire(s), lire_options(s, donnees, offre)
    o.spontanee = bool(candidature and candidature.spontanee)
    contenu, moteur, avis = lettre.lettre(p, offre, o), "regles", {}
    if donnees.get("ia") and offre and offre.id:
        paragraphes, refus = ia.rediger_lettre(s, p, offre, o.langue)
        avis = {"refus": refus}
        if len(paragraphes) >= 2:
            contenu["blocs"], moteur = [{"texte": x} for x in paragraphes], "ia"
    source, resultat = lettre.lettre_latex(contenu, p, o)
    d = Document(type="lettre", nom=_libelle("lettre", offre), offre_id=offre.id if offre else None, candidature_id=candidature.id if candidature else None,
                 gabarit=o.gabarit, couleur=o.couleur, langue=o.langue, contenu=contenu, latex=source, pages=resultat.pages, moteur=moteur)
    d.analyse = {"mots": len(re.findall(r"\w+", latex.texte(resultat.pdf))), "pages": resultat.pages, "options": _memoriser_options(o, donnees)} | avis
    s.add(d)
    s.flush()
    _ranger(d, resultat.pdf, p, offre)
    if candidature:
        candidature.lettre_id = d.id
    return d


# ------------------------------------------------------------ modification


def modifier(s: Session, d: Document, changements: dict[str, Any]) -> Document:
    """Contenu, présentation ou source LaTeX. Rien n'est enregistré si la compilation échoue."""
    offre = s.get(Offre, d.offre_id) if d.offre_id else _cible(None, s.get(Candidature, d.candidature_id) if d.candidature_id else None)
    p = profil.lire(s)
    if changements.get("nom"):
        d.nom = str(changements["nom"]).strip()[:200]
    if changements.get("latex") is not None:
        source = changements["latex"]
        resultat = latex.compiler(source)
        d.latex_manuel = True
    elif any(k in changements for k in ("contenu", "gabarit", "couleur")):
        o = lire_options(s, {"gabarit": changements.get("gabarit") or d.gabarit, "couleur": changements.get("couleur") or d.couleur, "langue": d.langue}, offre)
        contenu = {**d.contenu, **(changements.get("contenu") or {})}
        source, resultat = recomposer(contenu, p, o) if d.type == "cv" else lettre.lettre_latex(contenu, p, o)
        d.contenu, d.gabarit, d.couleur, d.latex_manuel = contenu, o.gabarit, o.couleur, False
    else:
        return d
    d.latex, d.pages, d.maj_le = source, resultat.pages, maintenant()
    garde = {k: v for k, v in d.analyse.items() if k in ("options", "conseils", "refus")}
    if d.type == "cv":
        d.analyse = ats.analyser(resultat.pdf, resultat.pages, offre, p, d.langue) | garde
    else:
        d.analyse = {"mots": len(re.findall(r"\w+", latex.texte(resultat.pdf))), "pages": resultat.pages} | garde
    _ranger(d, resultat.pdf, p, offre)
    s.flush()
    return d


def supprimer(s: Session, d: Document) -> None:
    for c in s.scalars(select(Candidature).where((Candidature.cv_id == d.id) | (Candidature.lettre_id == d.id))):
        c.cv_id = None if c.cv_id == d.id else c.cv_id
        c.lettre_id = None if c.lettre_id == d.id else c.lettre_id
    dossier = config.DOCUMENTS / str(d.id)
    if dossier.is_dir():
        shutil.rmtree(dossier)
    s.delete(d)


def resume(d: Document) -> dict[str, Any]:
    return {"id": d.id, "type": d.type, "nom": d.nom, "offre_id": d.offre_id, "candidature_id": d.candidature_id, "gabarit": d.gabarit, "couleur": d.couleur,
            "langue": d.langue, "pages": d.pages, "moteur": d.moteur, "latex_manuel": d.latex_manuel, "couverture": d.analyse.get("couverture"),
            "fichier": Path(d.fichier).name if d.fichier else None, "cree_le": iso(d.cree_le), "maj_le": iso(d.maj_le)}


def complet(d: Document) -> dict[str, Any]:
    return resume(d) | {"contenu": d.contenu, "latex": d.latex, "analyse": d.analyse}
