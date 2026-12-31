"""Adapte le CV de base à une offre et le fait tenir sur une page.

Le principe : tout vient de la banque de profil. On choisit l'accroche du métier, on
remonte les compétences et réalisations que l'offre demande, puis on compile et on mesure
la page pour ajouter ou retirer des éléments selon leur priorité.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from .. import calendrier
from ..analyse import de, poste_vise
from ..calendrier import MOIS
from ..competences import PAR_NOM, extraire, reconnaitre
from ..modeles import Offre
from ..profil import Point, Profil, Projet
from . import latex

SECTIONS = {
    "competences": {"fr": "Compétences techniques", "en": "Technical skills"},
    "experiences": {"fr": "Expériences professionnelles", "en": "Work experience"},
    "projets": {"fr": "Projets data", "en": "Data projects"},
    "formations": {"fr": "Formation", "en": "Education"},
    "langues": {"fr": "Langues et centres d'intérêt", "en": "Languages and interests"},
}
ORDRES = {
    "competences": ["competences", "experiences", "projets", "formations", "langues"],
    "experience": ["experiences", "competences", "projets", "formations", "langues"],
}


def dire_disponibilite(reponse: str, langue: str = "fr", phrase: bool = False) -> str:
    """« Septembre 2027 » -> « Disponible à partir de septembre 2027. » ou, dans une lettre, « Je suis disponible… ».

    Une réponse qui n'est ni une date ni « tout de suite » est citée telle quelle en français, et omise en anglais."""
    texte, date = calendrier.lire(reponse)
    if not texte:
        return ""
    fr = langue != "en"
    debut = ("Je suis disponible" if phrase else "Disponible") if fr else ("I am available" if phrase else "Available")
    if date == "maintenant":
        return f"{debut} {'immédiatement' if fr else 'immediately'}."
    if date is None:
        return f"Disponibilité : {texte[:1].lower() + texte[1:]}." if fr else ""
    jour, mois, an = date
    quand = " ".join(x for x in (MOIS["fr" if fr else "en"][mois], an) if x)
    if jour:
        quand = f"{int(jour)}{'er' if fr and int(jour) == 1 else ''} {quand}"
    if not fr:
        return f"{debut} from {quand}."
    return f"{debut} à partir {'du ' + quand if jour else de(quand)}."


# Ce qui compte pour chaque métier, même si l'annonce ne le répète pas.
SOCLE = {
    "data_analyst": {"Power BI": 1.5, "SQL": 1.4, "DAX": 1, "Tableaux de bord": 1, "KPI": 1, "Python": 1, "Schéma en étoile": 0.8,
                     "Qualité des données": 0.8, "Statistiques": 0.6, "Data Warehouse": 0.5, "Automatisation": 0.5},
    "bi": {"Power BI": 1.8, "DAX": 1.4, "Schéma en étoile": 1.3, "SQL": 1.3, "Data Warehouse": 1, "Tableaux de bord": 1, "KPI": 0.8,
           "ETL / ELT": 0.8, "Qualité des données": 0.7},
    "analytics_engineer": {"SQL": 1.6, "Modélisation de données": 1.3, "Pipelines de données": 1.2, "Airflow": 1, "Dagster": 1,
                           "Data Warehouse": 1.1, "Qualité des données": 1, "Python": 1, "Power BI": 0.8},
    "data_engineer": {"Python": 1.4, "Pipelines de données": 1.4, "Airflow": 1.2, "Spark": 1.2, "Kafka": 1.1, "SQL": 1.1, "Docker": 0.8, "Data Lake": 0.8},
    "data_scientist": {"Machine Learning": 1.5, "Python": 1.4, "Scikit-learn": 1.1, "Statistiques": 1.1, "MLflow / MLOps": 0.9, "IA générative / LLM": 0.9},
}
# Outils que les offres d'analyste et de BI citent souvent : à place égale, ils passent avant une bibliothèque plus confidentielle.
RECHERCHES = {"Tableau", "Looker", "Looker Studio", "Qlik", "Excel", "Power Query", "Microsoft Fabric", "dbt", "BigQuery", "Snowflake", "Databricks", "Dataiku",
              "SQL Server", "GCP", "AWS", "Azure", "Airflow"}
ORDRE_GROUPES = {
    "data_engineer": ["data_eng", "langages", "bdd", "outils", "bi", "ia", "dev"],
    "data_scientist": ["ia", "langages", "data_eng", "bi", "bdd", "outils", "dev"],
    "analytics_engineer": ["langages", "data_eng", "bi", "bdd", "outils", "ia", "dev"],
}
GROUPES_BI = ["bi", "langages", "bdd", "data_eng", "ia", "outils", "dev"]

# Trop généraux pour figurer dans le titre du CV.
_GENERIQUES = {"Schéma en étoile", "Tableaux de bord", "Data visualisation", "Reporting", "KPI", "Business Intelligence", "Statistiques", "Machine Learning",
               "Pipelines de données", "Modélisation de données", "Qualité des données", "Gouvernance des données", "Orchestration", "API REST",
               "Data Warehouse", "Data Lake", "Streaming temps réel", "ETL / ELT", "NoSQL", "Bash", "Git", "Pandas / NumPy", "Deep Learning", "NLP"}


# Noms du référentiel qui ne s'écrivent pas tels quels sur un CV ou dans une phrase.
_COURTS = {"JavaScript / TypeScript": "TypeScript", "Pandas / NumPy": "Pandas", "MLflow / MLOps": "MLflow", "IA générative / LLM": "IA générative"}
_EN = {"IA générative / LLM": "Generative AI", "Prévision": "Forecasting"}


def dire_outil(nom: str, langue: str, offre: Offre | None = None) -> str:
    """« JavaScript / TypeScript » : le nom que l'annonce emploie, sinon celui du profil."""
    if langue == "en" and nom in _EN:
        return _EN[nom]
    if " / " in nom and nom not in _EN and offre:
        texte = offre.description.lower().replace(" ", "")
        cite = next((x for x in nom.split(" / ") if x.lower().replace(" ", "") in texte), None)
        if cite:
            return cite
    return _COURTS.get(nom, nom)


# Savoir-faire que le profil couvre et que l'offre nomme : on reprend son mot dans la ligne adaptée.
MOTS_OFFRE = {
    "Modélisation de données": ("bi", "Modélisation de données", "Data modelling"),
    "Data visualisation": ("bi", "Data visualisation", "Data visualisation"),
    "Tableaux de bord": ("bi", "Tableaux de bord", "Dashboards"),
    "Reporting": ("bi", "Reporting", "Reporting"),
    "KPI": ("bi", "Suivi de KPI", "KPI tracking"),
    "Business Intelligence": ("bi", "Business Intelligence", "Business Intelligence"),
    "Data Warehouse": ("data_eng", "Data Warehouse", "Data Warehouse"),
    "Qualité des données": ("data_eng", "Qualité des données", "Data quality"),
    "Pipelines de données": ("data_eng", "Pipelines de données", "Data pipelines"),
    "Orchestration": ("data_eng", "Orchestration", "Orchestration"),
    "Streaming temps réel": ("data_eng", "Streaming temps réel", "Real-time streaming"),
    "Automatisation": ("outils", "Automatisation", "Automation"),
    "NoSQL": ("bdd", "NoSQL", "NoSQL"),
    "API REST": ("data_eng", "API REST", "REST APIs"),
    "CI/CD": ("outils", "CI/CD", "CI/CD"),
    "MLflow / MLOps": ("ia", "MLOps", "MLOps"),
}


@dataclass
class Options:
    gabarit: str = "classique"
    couleur: str = "#1F3A5F"
    langue: str = "fr"
    ordre: str = "competences"  # section placée en premier
    titre: str = ""
    accroche: str = ""
    disponibilite: str = ""
    projets_imposes: list[str] = field(default_factory=list)
    projets_exclus: list[str] = field(default_factory=list)
    reformulations: dict[str, str] = field(default_factory=dict)  # identifiant de réalisation -> texte vérifié
    spontanee: bool = False  # lettre sans annonce : on propose au lieu de répondre


@dataclass
class Element:
    """Morceau facultatif du CV, avec sa priorité et sa hauteur estimée en points."""

    cle: str
    priorite: float
    hauteur: float


# -------------------------------------------------------------- pertinence


def poids_offre(offre: Offre | None, famille: str) -> dict[str, float]:
    """Importance de chaque compétence : ce que dit l'offre, plus un socle propre au métier."""
    socle = SOCLE.get(famille) or SOCLE["data_analyst"]
    if offre is None or not offre.competences:
        return dict(socle)
    poids = {nom: 0.35 * v for nom, v in socle.items()}
    for c in offre.competences:
        poids[c["nom"]] = poids.get(c["nom"], 0) + c["poids"]
    return poids


def _valeur(p: Point, poids: dict[str, float]) -> float:
    return sum(poids.get(t, 0) for t in p.tags)


def _classer(points: list[Point], poids: dict[str, float]) -> list[Point]:
    """Les plus demandées d'abord ; à intérêt proche, l'ordre de ton profil est respecté."""
    note = {p.id: _valeur(p, poids) / math.sqrt(len(p.tags) or 1) + 0.9 * (len(points) - i) for i, p in enumerate(points)}
    return sorted(points, key=lambda p: -note[p.id])


def _valeur_projet(p: Projet, poids: dict[str, float], famille: str) -> float:
    meilleurs = sorted((_valeur(x, poids) for x in p.points), reverse=True)[:2]
    couverture = {t for x in p.points for t in x.tags}
    return sum(meilleurs) + 0.3 * sum(poids.get(t, 0) for t in couverture) + (1.5 if famille in p.familles else 0)


# ------------------------------------------------------------- mise en forme


def periode(debut: str, fin: str, langue: str) -> str:
    def lire(d: str) -> str:
        if not d:
            return "présent" if langue == "fr" else "present"
        if "-" in d:
            a, m = d.split("-")[:2]
            return f"{MOIS[langue][int(m) - 1]} {a}"
        return d

    a, b = lire(debut), lire(fin)
    if debut[:4] == fin[:4] and "-" in debut and "-" in fin:  # juin – août 2024
        a = a.rsplit(" ", 1)[0]
    texte = f"{a} – {b}" if debut else b
    return texte[0].upper() + texte[1:]


def _court(debut: str, fin: str, langue: str) -> str:
    def lire(d: str) -> str:
        if not d:
            return "présent" if langue == "fr" else "present"
        return f"{d[5:7]}/{d[:4]}" if "-" in d else d

    return f"{lire(debut)} – {lire(fin)}"


def _lignes(texte: str, par_ligne: int = 104) -> int:
    return max(1, math.ceil(len(texte) / par_ligne))


def contacts(profil: Profil) -> list[list[dict[str, str]]]:
    i = profil.identite
    premiere = [
        {"icone": "Telephone", "texte": i.telephone, "url": "tel:+33" + "".join(c for c in i.telephone if c.isdigit())[1:] if i.telephone else ""},
        {"icone": "Courriel", "texte": i.email, "url": f"mailto:{i.email}"},
        {"icone": "Lieu", "texte": ", ".join(x for x in (i.ville, i.permis) if x), "url": ""},
    ]
    seconde = [
        {"icone": "Linkedin", "texte": i.linkedin, "url": f"https://www.{i.linkedin}" if i.linkedin.startswith("linkedin") else f"https://{i.linkedin}"},
        {"icone": "Github", "texte": i.github, "url": f"https://{i.github}"},
        {"icone": "Lien", "texte": i.site, "url": i.site if i.site.startswith("http") else f"https://{i.site}"},
    ]
    return [[c for c in ligne if c["texte"]] for ligne in (premiere, seconde) if any(c["texte"] for c in ligne)]


# ------------------------------------------------------------------- le plan


class Plan:
    """Contenu possible du CV pour une offre ; `selection` dit quels éléments facultatifs sont retenus."""

    def __init__(self, profil: Profil, offre: Offre | None, options: Options):
        self.profil, self.offre, self.o = profil, offre, options
        self.famille = (offre.famille if offre else None) or "data_analyst"
        self.poids = poids_offre(offre, self.famille)
        self.niveaux = profil.niveaux()
        self.demandees = {c["nom"] for c in (offre.competences if offre else [])}
        self.projets = self._projets()
        self.points = {e.id: _classer(e.points, self.poids) for e in profil.experiences}
        self.ajouts: dict[str, list[str]] = {}  # groupe -> mots de l'offre à ajouter
        self.refs_ajoutees: set[str] = set()
        self.elements = {e.cle: e for e in self._elements()}
        self.selection: set[str] = set()

    # ---- choix

    def _projets(self) -> list[Projet]:
        dispo = [p for p in self.profil.projets if p.actif and p.points and p.id not in self.o.projets_exclus]
        dispo.sort(key=lambda p: -_valeur_projet(p, self.poids, self.famille))
        imposes = [p for i in self.o.projets_imposes for p in dispo if p.id == i]
        return imposes + [p for p in dispo if p not in imposes]

    def _elements(self) -> list[Element]:
        sortie = []
        for i, xp in enumerate(e for e in self.profil.experiences if not e.optionnel):
            garantis = 3 if i == 0 else 1
            for rang, p in enumerate(self.points[xp.id]):
                if rang >= garantis:
                    base = (74 if i == 0 else 36) - 8 * (rang - garantis)
                    sortie.append(Element(f"point:{xp.id}:{p.id}", base, 12.5 * _lignes(self._texte(p))))
        for rang, pr in enumerate(self.projets[:6]):
            impose = pr.id in self.o.projets_imposes
            tri = _classer(pr.points, self.poids)
            sortie.append(Element(f"projet:{pr.id}", 100 if impose else [92, 84, 64, 46, 24, 10][rang], 19 + 12.5 * _lignes(self._texte(tri[0]))))
            for j, p in enumerate(tri[1:3]):
                sortie.append(Element(f"point:{pr.id}:{p.id}", [70, 56, 34, 18, 8, 4][rang] - 10 * j, 12.5 * _lignes(self._texte(p))))
        for xp in self.profil.experiences:
            if xp.optionnel:
                sortie.append(Element(f"xp:{xp.id}", 22, 33))
        for f in self.profil.formations:
            if f.optionnel:
                sortie.append(Element(f"formation:{f.id}", 40, 15))
        for i, c in enumerate(self.profil.certifications):  # obtenue, elle pèse plus qu'un troisième projet
            sortie.append(Element(f"certif:{c.id}", (52 if c.en_cours else 88) - 6 * i, 15))
        for rang, g in enumerate(self._groupes()):
            if rang >= 4:
                sortie.append(Element(f"groupe:{g['cle']}", [60, 44, 28][min(rang - 4, 2)], 14))
        if self.profil.interets.dans(self.o.langue):
            sortie.append(Element("interets", 38, 14))
        return sortie

    def _texte(self, p: Point) -> str:
        return self.o.reformulations.get(p.id) or p.dans(self.o.langue)

    def _groupes(self) -> list[dict[str, Any]]:
        """Lignes de compétences : ce que l'offre demande d'abord, une ligne par groupe."""
        ordre = ORDRE_GROUPES.get(self.famille, GROUPES_BI)
        sortie = []
        for g in sorted(self.profil.groupes, key=lambda g: ordre.index(g.cle) if g.cle in ordre else 99):
            candidats = []
            for i, c in enumerate(c for c in self.profil.competences if c.groupe == g.cle):
                refs = c.references()
                if refs and set(refs) <= self.refs_ajoutees:  # déjà dit avec le mot de l'offre
                    continue
                poids = max((self.poids.get(r, 0) or 0.4 * (r in RECHERCHES) for r in refs), default=0)
                demandee = any(r in self.demandees for r in refs)
                if c.niveau == 1 and not demandee:
                    continue
                libelle = c.libelle(self.o.langue)
                if c.niveau == 1:
                    libelle += " (notions)" if self.o.langue == "fr" else " (basics)"
                candidats.append((-(poids + 0.6 * c.niveau), i, libelle, demandee))
            if not candidats or (g.cle == "dev" and not any(d for *_, d in candidats)):
                continue
            ajouts = self.ajouts.get(g.cle, [])
            retenus, longueur = [], sum(len(x) + 2 for x in ajouts)
            for _, _, libelle, _ in sorted(candidats):
                if libelle in ajouts or longueur + len(libelle) + 2 > 84:
                    continue
                retenus.append(libelle)
                longueur += len(libelle) + 2
            sortie.append({"cle": g.cle, "libelle": g.libelle.dans(self.o.langue), "elements": retenus[:3] + ajouts + retenus[3:]})
        return sortie

    def completer_mots(self, texte_cv: str) -> bool:
        """Ajoute les mots de l'offre couverts par le profil mais absents du CV. Vrai si quelque chose a changé."""
        presents = {c["nom"] for c in extraire(texte_cv)}
        manquants = [c for c in (self.offre.competences if self.offre else []) if c["nom"] not in presents and self.niveaux.get(c["nom"], 0) >= 0.8]
        change = False
        for c in manquants:
            if c["nom"] in MOTS_OFFRE:
                groupe, fr, en = MOTS_OFFRE[c["nom"]]
                mot = en if self.o.langue == "en" else fr
            else:  # compétence du profil écartée faute de place dans sa ligne
                mienne = next((x for x in self.profil.competences if c["nom"] in x.references()), None)
                if mienne is None:
                    continue
                groupe, mot = mienne.groupe, mienne.libelle(self.o.langue)
            liste = self.ajouts.setdefault(groupe, [])
            if mot not in liste and len(liste) < 3:
                liste.append(mot)
                self.refs_ajoutees.add(c["nom"])
                change = True
        return change

    # ---- textes

    def outils_vedettes(self, nb: int = 3) -> list[str]:
        """Outils maîtrisés les plus demandés par l'offre, pour le titre."""
        source = self.poids.items() if self.offre and self.offre.competences else [("Power BI", 3), ("SQL", 2), ("Python", 1)]
        outils = [n for n, _ in sorted(source, key=lambda x: -x[1])
                  if self.niveaux.get(n, 0) >= 0.8 and n not in _GENERIQUES and n in PAR_NOM
                  and PAR_NOM[n].categorie not in ("Méthode", "Outils métier")]
        return outils[:nb]

    def titre(self) -> str:
        if self.o.titre:
            return self.o.titre
        accroche = self.profil.accroche(self.famille)
        base = (poste_vise(self.offre.titre, self.o.langue) if self.offre else None) or (accroche.titre.dans(self.o.langue) if accroche else "Data Analyst")
        outils = [dire_outil(x, self.o.langue, self.offre) for x in self.outils_vedettes() if x.lower() not in base.lower()]
        return f"{base} – {', '.join(outils)}" if outils else base

    def accroche(self) -> str:
        if self.o.accroche:
            texte = self.o.accroche
        else:
            a = self.profil.accroche(self.famille)
            texte = a.texte.dans(self.o.langue) if a else ""
        if not re.search(r"\bdisponible (?:à|d[èe]s|en|imm)|\bavailable (?:from|in|imm)", texte, re.I):  # déjà dit dans ton accroche
            dispo = dire_disponibilite(self.o.disponibilite, self.o.langue)
            texte = f"{texte} {dispo.replace(' ', chr(160))}".strip()  # espaces insécables : la date ne finit pas seule à la ligne
        return texte

    # ---- contenu final

    def contenu(self) -> dict[str, Any]:
        lg, sel = self.o.langue, self.selection
        experiences = []
        for i, xp in enumerate(self.profil.experiences):
            if xp.optionnel and f"xp:{xp.id}" not in sel:
                continue
            garantis = 1 if xp.optionnel or i else 3
            points = [p for r, p in enumerate(self.points[xp.id]) if r < garantis or f"point:{xp.id}:{p.id}" in sel]
            experiences.append({
                "id": xp.id, "titre": xp.poste.dans(lg), "sous_titre": ", ".join(x for x in (xp.entreprise, xp.lieu) if x),
                "dates": periode(xp.debut, xp.fin, lg), "dates_courtes": _court(xp.debut, xp.fin, lg),
                "points": [{"id": p.id, "texte": self._texte(p)} for p in points],
            })
        projets = []
        for pr in self.projets:
            if f"projet:{pr.id}" not in sel:
                continue
            tri = _classer(pr.points, self.poids)
            points = [p for r, p in enumerate(tri) if r == 0 or f"point:{pr.id}:{p.id}" in sel]
            contexte = pr.contexte.dans(lg)
            projets.append({
                "id": pr.id, "titre": pr.nom.dans(lg) + (f" ({contexte})" if contexte else ""), "sous_titre": "", "lien": pr.lien,
                "dates": " · ".join(self._stack(pr)), "dates_courtes": "",
                "points": [{"id": p.id, "texte": self._texte(p)} for p in points],
            })
        langues = [{"libelle": "Langues" if lg == "fr" else "Languages",
                    "elements": [f"{x.nom.dans(lg)} ({x.niveau.dans(lg)})" for x in self.profil.langues]}]
        if "interets" in sel:
            langues.append({"libelle": "Intérêts" if lg == "fr" else "Interests", "elements": [self.profil.interets.dans(lg)]})
        return {
            "titre": self.titre(), "accroche": self.accroche(), "ordre": ORDRES.get(self.o.ordre, ORDRES["competences"]),
            "competences": [{"libelle": g["libelle"], "elements": g["elements"]} for r, g in enumerate(self._groupes()) if r < 4 or f"groupe:{g['cle']}" in sel],
            "experiences": experiences,
            "projets": projets,
            "formations": [{"id": f.id, "titre": f.diplome.dans(lg), "sous_titre": ", ".join(x for x in (f.etablissement, f.lieu) if x and x not in f.etablissement or x == f.etablissement),
                            "dates": f"{f.debut} – {f.fin}" if f.debut and f.fin else f.debut or f.fin}
                           for f in self.profil.formations if not f.optionnel or f"formation:{f.id}" in sel] + self._certifications(),
            "langues": langues,
        }

    def _certifications(self) -> list[dict[str, str]]:
        """À la suite des diplômes. Une certification en préparation est présentée comme telle."""
        fr, sortie = self.o.langue == "fr", []
        for c in self.profil.certifications:
            if f"certif:{c.id}" not in self.selection:
                continue
            date = periode("", c.date, self.o.langue) if c.date else ""
            courte = f"{c.date[5:7]}/{c.date[:4]}" if "-" in c.date else c.date
            if c.en_cours:
                courte = "en préparation" if fr else "in progress"
                date = courte + (f", {date[:1].lower() + date[1:] if fr else date}" if date else "")
            sortie.append({"id": f"certif:{c.id}", "titre": f"Certification {c.nom}" if fr else f"{c.nom} certification", "sous_titre": c.organisme,
                           "dates": date, "dates_courtes": courte, "lien": c.lien})
        return sortie

    def _stack(self, pr: Projet) -> list[str]:
        """Technologies du projet, les plus demandées d'abord, sur une demi-ligne."""
        noms = [x.strip() for x in pr.stack.split(",") if x.strip()]
        tri = sorted(enumerate(noms), key=lambda x: (-max((self.poids.get(r, 0) for r in reconnaitre(x[1])), default=0), x[0]))
        retenus, longueur, place = [], 0, 88 - len(pr.nom.dans(self.o.langue)) - len(pr.contexte.dans(self.o.langue))
        for _, n in tri:
            if longueur + len(n) + 3 > min(place, 52):
                break
            retenus.append(n)
            longueur += len(n) + 3
        return retenus


# --------------------------------------------------------------- vers LaTeX


def vers_latex(contenu: dict[str, Any], profil: Profil, options: Options, espace: float = 0, taille: float = 9.6) -> str:
    """Contenu structuré -> source LaTeX complète."""
    lg = options.langue

    def e(t: Any) -> latex.Latex:
        return latex.Latex(latex.echapper(t, lg))

    def entree(x: dict[str, Any]) -> dict[str, Any]:
        lien = str(x.get("lien") or "")
        return {**{k: e(v) for k, v in x.items() if isinstance(v, str)}, "points": [e(p["texte"]) for p in x.get("points", []) if p["texte"].strip()],
                "dates_courtes": e(x.get("dates_courtes") or ""), "lien": lien if not lien or lien.startswith("http") else f"https://{lien}"}

    sections = []
    for cle in contenu["ordre"]:
        lignes = contenu.get(cle) or []
        if not lignes:
            continue
        if cle in ("competences", "langues"):
            lignes = [{"libelle": e(g["libelle"]), "elements": [e(x) for x in g["elements"]]} for g in lignes if g["elements"]]
        else:
            lignes = [entree(x) for x in lignes]
        titre = SECTIONS[cle][lg]
        if cle == "formations" and any(str(x.get("id", "")).startswith("certif:") for x in contenu[cle]):
            titre = "Formation et certifications" if lg == "fr" else "Education and certifications"
        sections.append({"type": cle, "titre": e(titre), "lignes": lignes})
    couleur = options.couleur.lstrip("#").upper()
    mots = ", ".join(x for g in contenu["competences"] for x in g["elements"])[:380]
    sobre = options.gabarit == "sobre"
    return latex.rendre(
        options.gabarit,
        langue=lg, taille=f"{taille:g}", interligne=f"{taille * 1.27:.2f}", espace=f"{espace:.2f}",
        marges={"cote": 1.6 if options.gabarit != "sobre" else 1.8, "haut": 1.25, "bas": 1.1},
        couleurs={"principale": "000000" if sobre else couleur, "secondaire": "444444" if sobre else latex.nuance(couleur, 0.28), "texte": "000000" if sobre else "3A424D"},
        meta={"titre": e(f"CV {profil.nom_complet()}, {contenu['titre']}"), "auteur": e(profil.nom_complet()), "mots": e(mots)},
        cv={
            "prenom": e(profil.identite.prenom), "nom": e(profil.identite.nom), "titre": e(contenu["titre"]), "accroche": e(contenu["accroche"]),
            "contacts": [[{**c, "texte": e(c["texte"])} for c in ligne] for ligne in contacts(profil)], "sections": sections,
        },
    )


def ajuster(plan: Plan) -> tuple[dict[str, Any], str, latex.Resultat, float]:
    """Remplit la page sans déborder : compile, mesure, ajoute ou retire selon les priorités."""
    profil, options = plan.profil, plan.o
    tri = sorted(plan.elements.values(), key=lambda x: -x.priorite)
    budget = 330.0  # place approximative laissée par les éléments toujours présents
    for el in tri:
        if el.hauteur <= budget:
            plan.selection.add(el.cle)
            budget -= el.hauteur

    def coherent() -> None:  # une réalisation sans son projet n'a pas de sens
        for cle in list(plan.selection):
            if cle.startswith("point:"):
                parent = cle.split(":")[1]
                if any(p.id == parent for p in plan.projets) and f"projet:{parent}" not in plan.selection:
                    plan.selection.discard(cle)

    refuses: set[str] = set()
    coherent()
    contenu = plan.contenu()
    source = vers_latex(contenu, profil, options)
    resultat = latex.compiler(source)
    for _ in range(7):
        libre = resultat.libre
        if resultat.pages > 1 or libre < 0:
            manque = max(-libre, 6)
            for el in reversed(tri):
                if el.cle in plan.selection:
                    plan.selection.discard(el.cle)
                    refuses.add(el.cle)
                    manque -= el.hauteur
                    if manque <= 0:
                        break
            else:
                break
        else:
            ajout = next((x for x in tri if x.cle not in plan.selection and x.cle not in refuses and x.hauteur + 3 < libre
                          and (not x.cle.startswith("point:") or x.cle.split(":")[1] not in {p.id for p in plan.projets}
                               or f"projet:{x.cle.split(':')[1]}" in plan.selection)), None)
            if ajout is None:
                break
            plan.selection.add(ajout.cle)
        coherent()
        contenu = plan.contenu()
        source = vers_latex(contenu, profil, options)
        resultat = latex.compiler(source)

    if resultat.pages == 1 and plan.completer_mots(latex.texte(resultat.pdf)):
        essai_contenu = plan.contenu()
        essai_source = vers_latex(essai_contenu, profil, options)
        essai = latex.compiler(essai_source)
        if essai.pages == 1:
            contenu, source, resultat = essai_contenu, essai_source, essai

    espace = 0.0
    if resultat.pages == 1 and resultat.libre > 8:  # répartit le blanc restant entre les blocs
        espace = min(resultat.libre / (len(contenu["ordre"]) + 0.35 * (len(contenu["experiences"]) + len(contenu["projets"]))) * 0.9, 9)
        essai_source = vers_latex(contenu, profil, options, espace)
        essai = latex.compiler(essai_source)
        if essai.pages == 1:
            source, resultat = essai_source, essai
        else:
            espace = 0.0
    return contenu, source, resultat, espace


def recomposer(contenu: dict[str, Any], profil: Profil, options: Options) -> tuple[str, latex.Resultat]:
    """Après une modification à la main : resserre un peu si ça déborde, sans rien supprimer."""
    dernier = None
    for espace, taille in ((2, 9.6), (0, 9.6), (0, 9.3), (-1.5, 9.1), (-2, 8.8)):
        source = vers_latex(contenu, profil, options, espace, taille)
        resultat = latex.compiler(source)
        dernier = (source, resultat)
        if resultat.pages == 1:
            break
    return dernier
