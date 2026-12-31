"""Portfolio : une page web tirée du profil, en un seul fichier plus tes images.

Elle ne charge rien d'ailleurs, ne contient aucun script et n'affiche ni téléphone ni adresse.
Tremplin l'écrit sur ton ordinateur ; c'est toi qui la mets en ligne."""

from __future__ import annotations

import io
import re
import zipfile
from base64 import b64encode
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from jinja2 import Environment, FileSystemLoader
from PIL import Image, ImageOps
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import config, profil
from ..modeles import Reglage
from ..profil import Profil, Projet
from . import adresse, cible, diplome, disponibilite, metier, mois, periode

ICI = Path(__file__).parent
COULEURS = {"bleu": ("#1d5fbf", "#8dbbf6"), "vert": ("#0a6a4c", "#6ccfa8"), "prune": ("#7c2c68", "#e2a0cf"), "brique": ("#a33c18", "#f2a383")}
MAX_IMAGE = 15 * 1024 * 1024
MOTS = {
    "fr": {"projets": "Projets", "parcours": "Parcours", "etudes": "Études", "entreprise": "En entreprise", "outils": "Outils", "question": "La question", "resultat": "Le résultat", "code": "Voir le projet",
           "mail": "M'écrire", "depuis": "depuis", "capture": "Capture du projet", "notions": "Notions", "langues": "Langues", "certifs": "Certifications", "aller": "Aller aux projets", "prevue": "en préparation"},
    "en": {"projets": "Projects", "parcours": "Background", "etudes": "Education", "entreprise": "At work", "outils": "Tools", "question": "The question", "resultat": "The result", "code": "See the project",
           "mail": "Email me", "depuis": "since", "capture": "Screenshot of the project", "notions": "Basics", "langues": "Languages", "certifs": "Certifications", "aller": "Skip to projects", "prevue": "in progress"},
}


class ErreurImage(ValueError):
    pass


class Fiche(BaseModel):
    """Un projet montré, avec ce que le CV ne dit pas."""

    id: str = Field(max_length=60)
    question: str = Field("", max_length=600)
    resultat: str = Field("", max_length=600)
    legende: str = Field("", max_length=200)


class Reglages(BaseModel):
    langue: Literal["fr", "en"] = "fr"
    couleur: Literal["bleu", "vert", "prune", "brique"] = "bleu"
    intro: str = Field("", max_length=900)  # vide : l'accroche du profil
    email: bool = False
    fiches: list[Fiche] = Field([], max_length=30)


# ---------------------------------------------------------------- réglages


def dossier() -> Path:
    return config.DONNEES / "portfolio"


def _ordre(s: Session, p: Profil) -> list[Projet]:
    """Les projets du premier métier visé d'abord."""
    a = cible(s, p)
    famille = a.familles[0] if a and a.familles else ""
    montrables = [x for x in p.projets if x.actif and x.points]
    return sorted(montrables, key=lambda x: x.familles.index(famille) if famille in x.familles else 99)


def lire(s: Session, p: Profil | None = None) -> Reglages:
    p = p or profil.lire(s)
    ligne = s.get(Reglage, "portfolio")
    if ligne:
        r = Reglages.model_validate(ligne.valeur)
        connus = {x.id for x in p.projets}
        r.fiches = [f for f in r.fiches if f.id in connus]
        return r
    return Reglages(fiches=[Fiche(id=x.id) for x in _ordre(s, p)[:5]])


def ecrire(s: Session, r: Reglages) -> Reglages:
    vus: set[str] = set()
    r.fiches = [f for f in r.fiches if not (f.id in vus or vus.add(f.id))]
    ligne = s.get(Reglage, "portfolio")
    if ligne:
        ligne.valeur = r.model_dump()
    else:
        s.add(Reglage(cle="portfolio", valeur=r.model_dump()))
    s.flush()
    return r


# ------------------------------------------------------------------ images


def chemin_image(projet_id: str) -> Path:
    if not re.fullmatch(r"[\w-]{1,60}", projet_id):
        raise ErreurImage("Projet inconnu.")
    return dossier() / "images" / f"{projet_id}.webp"


def poser_image(projet_id: str, octets: bytes) -> None:
    """Réenregistre l'image : plus légère, et sans les données cachées (lieu, appareil, auteur)."""
    cible_ = chemin_image(projet_id)
    if len(octets) > MAX_IMAGE:
        raise ErreurImage("Image trop lourde : 15 Mo au maximum.")
    try:
        with Image.open(io.BytesIO(octets), formats=["PNG", "JPEG", "WEBP"]) as im:
            if im.width * im.height > 60_000_000:
                raise ErreurImage("Image trop grande.")
            im = ImageOps.exif_transpose(im)
            im = im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
            im.thumbnail((1800, 1800))
            propre = Image.new(im.mode, im.size)
            propre.paste(im)
    except ErreurImage:
        raise
    except Exception as e:  # Pillow lève des erreurs de plusieurs familles selon le fichier
        raise ErreurImage("Je n'ai pas pu lire cette image. Utilise un fichier PNG, JPEG ou WebP.") from e
    cible_.parent.mkdir(parents=True, exist_ok=True)
    propre.save(cible_, "WEBP", quality=88, method=5)


def retirer_image(projet_id: str) -> None:
    chemin_image(projet_id).unlink(missing_ok=True)


# ------------------------------------------------------------------- frise


def _mois(texte: str, fin: bool, ecole: bool) -> int | None:
    """Date du profil -> numéro de mois. Une année seule vaut septembre pour le début d'une formation, août pour sa fin."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{2}))?", texte.strip())
    if not m:
        return None
    rang = int(m[2]) if m[2] else (8 if fin else 9) if ecole else (12 if fin else 1)
    return int(m[1]) * 12 + rang - 1 + fin  # la fin est comprise


def frise(p: Profil, langue: str, jour: date) -> dict[str, Any] | None:
    """Études et postes sur la même échelle de temps. Positions en pourcentage de la largeur."""
    present = jour.year * 12 + jour.month
    lignes: dict[str, list[dict[str, Any]]] = {"etudes": [], "entreprise": []}
    for f in p.formations:
        a, b = _mois(f.debut, False, True), _mois(f.fin, True, True) or present
        if a is not None and b > a and not f.optionnel:
            lignes["etudes"].append({"a": a, "b": b, "nom": diplome(f, langue), "ou": f.etablissement, "periode": f"{f.debut[:4]} - {f.fin[:4]}" if f.fin else f"{MOTS[langue]['depuis']} {f.debut[:4]}"})
    for e in p.experiences:
        a, b = _mois(e.debut, False, False), _mois(e.fin, True, False) or present
        if a is not None and b > a and not e.optionnel:
            lignes["entreprise"].append({"a": a, "b": b, "nom": e.poste.dans(langue), "ou": e.entreprise, "periode": periode(e.debut, e.fin, langue) if e.fin else f"{MOTS[langue]['depuis']} {mois(e.debut, langue)}"})
    tout = lignes["etudes"] + lignes["entreprise"]
    if not tout:
        return None
    debut = min(x["a"] for x in tout) // 12 * 12
    fin = -(-max(x["b"] for x in tout) // 12) * 12
    large = fin - debut
    for x in tout:
        x["gauche"], x["largeur"] = round(100 * (x["a"] - debut) / large, 2), round(100 * (x["b"] - x["a"]) / large, 2)
    for lot in lignes.values():
        lot.sort(key=lambda x: x["a"])
        for x, suivant in zip(lot, [*lot[1:], None], strict=True):  # place libre pour le texte, jusqu'à la barre suivante
            x["place"] = round((suivant["gauche"] if suivant else 100) - x["gauche"], 2)
    return {"annees": [{"nom": a, "gauche": round(100 * (a * 12 - debut) / large, 2)} for a in range(debut // 12, fin // 12)], "lignes": lignes, "large": large}


# -------------------------------------------------------------------- page


@lru_cache(maxsize=1)
def _polices() -> dict[str, str]:
    return {n: b64encode((ICI / f"{n}.woff2").read_bytes()).decode() for n in ("titre", "texte")}


_env = Environment(loader=FileSystemLoader(ICI), autoescape=True, trim_blocks=True, lstrip_blocks=True)


def contenu(s: Session, p: Profil, r: Reglages, jour: date) -> dict[str, Any]:
    langue, accroche = r.langue, cible(s, p)
    par_id = {x.id: x for x in p.projets}
    projets = []
    for f in r.fiches:
        x = par_id.get(f.id)
        if not x:
            continue
        image = chemin_image(x.id)
        projets.append({
            "id": x.id, "nom": x.nom.dans(langue), "contexte": x.contexte.dans(langue), "outils": x.stack, "lien": adresse(x.lien), "points": [y.dans(langue) for y in x.points if y.dans(langue)],
            "question": f.question.strip(), "resultat": f.resultat.strip(), "legende": f.legende.strip(), "image": f"images/{x.id}.webp" if image.exists() else None, "taille": _taille(image)})
    groupes = []
    for g in p.groupes:
        noms = [c.libelle(langue) for c in p.competences if c.groupe == g.cle and c.niveau >= 2]
        if noms:
            groupes.append((g.libelle.dans(langue), noms))
    notions = [c.libelle(langue) for c in p.competences if c.niveau == 1]
    if notions:
        groupes.append((MOTS[langue]["notions"], notions))
    if p.certifications:
        groupes.append((MOTS[langue]["certifs"], [c.nom + (f" ({MOTS[langue]['prevue']})" if c.en_cours else "") for c in p.certifications]))
    if p.langues:
        groupes.append((MOTS[langue]["langues"], [f"{x.nom.dans(langue)} ({x.niveau.dans(langue)})" for x in p.langues]))
    liens = [(nom, x) for nom, x in (("LinkedIn", adresse(p.identite.linkedin)), ("GitHub", adresse(p.identite.github))) if x]
    if r.email and re.fullmatch(r"[^\s@<>\"]+@[^\s@<>\"]+\.\w+", p.identite.email):
        liens.insert(0, (MOTS[langue]["mail"], f"mailto:{p.identite.email}"))
    return {
        "nom": p.nom_complet(), "metier": metier(p, accroche, langue), "intro": r.intro.strip() or (accroche.texte.dans(langue) if accroche else ""), "disponibilite": disponibilite(p, langue),
        "liens": liens, "projets": projets, "groupes": groupes, "frise": frise(p, langue, jour),
        "experiences": [{"poste": e.poste.dans(langue), "ou": e.entreprise, "periode": periode(e.debut, e.fin, langue) if e.fin else f"{MOTS[langue]['depuis'].capitalize()} {mois(e.debut, langue)}",
                         "points": [y.dans(langue) for y in e.points]} for e in p.experiences if e.points and not e.optionnel],
    }


def _taille(image: Path) -> tuple[int, int] | None:
    if not image.exists():
        return None
    with Image.open(image) as im:
        return im.size


def page(s: Session, apercu: bool = False, jour: date | None = None) -> str:
    p = profil.lire(s)
    r = lire(s, p)
    clair, sombre = COULEURS[r.couleur]
    return _env.get_template("portfolio.html.j2").render(
        **contenu(s, p, r, jour or datetime.now(config.FUSEAU).date()), langue=r.langue, mots=MOTS[r.langue], clair=clair, sombre=sombre, polices=_polices(), apercu=apercu)


def conseils(p: Profil, r: Reglages) -> list[str]:
    """Ce qui rendrait la page plus convaincante, du plus utile au moins utile."""
    par_id = {x.id: x for x in p.projets}
    montres = [par_id[f.id] for f in r.fiches if f.id in par_id]
    sortie = []
    if not montres:
        return ["Choisis au moins un projet."]
    sans_image = [x.nom.fr for x in montres if not chemin_image(x.id).exists()]
    if len(sans_image) == len(montres):
        sortie.append("Ajoute au moins une image. Pour un poste BI, une capture de tableau de bord se lit plus vite qu'un paragraphe.")
    if not any(f.question.strip() for f in r.fiches):
        sortie.append("Écris la question à laquelle répond ton premier projet. C'est ce qu'on te demandera en entretien.")
    sans_lien = sum(not adresse(x.lien) for x in montres)
    if sans_lien:
        sortie.append(f"{sans_lien} projet{'s' if sans_lien > 1 else ''} sur {len(montres)} sans lien vers le code. Tu peux l'ajouter dans la section Projets.")
    if len(montres) > 6:
        sortie.append(f"{len(montres)} projets, c'est beaucoup : garde les quatre à six meilleurs.")
    return sortie


def fichiers(s: Session) -> dict[str, bytes]:
    """La page et ses images, prêtes à être mises en ligne."""
    r = lire(s)
    sortie = {"index.html": page(s).encode()}
    for f in r.fiches:
        image = chemin_image(f.id)
        if image.exists():
            sortie[f"images/{f.id}.webp"] = image.read_bytes()
    return sortie


def archive(s: Session) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, octets in fichiers(s).items():
            z.writestr(nom, octets)
    return tampon.getvalue()


def depot(p: Profil) -> str:
    """Nom du dépôt GitHub qui donne une adresse courte : pseudo.github.io, en minuscules."""
    m = re.search(r"github\.com/([A-Za-z0-9-]{1,39})/?$", p.identite.github.strip())
    return f"{m[1].lower()}.github.io" if m else ""
