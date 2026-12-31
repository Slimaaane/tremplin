"""Questionnaire guidé : pose les questions qui manquent au profil et mesure ce que chaque réponse change.

Rien n'est deviné. Un chiffre, un outil ou une activité n'entre dans le profil que si tu le dis ;
les phrases proposées ne font que placer tes réponses dans tes propres réalisations.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from statistics import mean
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import analyse, offres, profil, reglages, score
from .competences import PAR_NOM, reconnaitre, sans_accents
from .modeles import Offre
from .profil import Certification, Competence, Point, Profil, Reponse, Texte

ETAPES = [("recherche", "Ce que tu cherches"), ("chiffres", "Tes résultats en chiffres"), ("travail", "Ton travail au quotidien"),
          ("outils", "Les outils demandés"), ("preuves", "Certifications et langues"), ("liens", "Liens et motivation")]

# Relevés en décembre 2026 sur des pages publiques, pour un profil de 0 à 2 ans.
REPERES = [
    {"lieu": "France", "bas": 35000, "haut": 42000, "source": "Hays 2026, cité par LearnThings", "url": "https://www.learnthings.fr/salaire-data-analyst-en-france/"},
    {"lieu": "France", "bas": 32000, "haut": 38000, "source": "Concerto RH", "url": "https://www.concerto-rh.fr/salaire-moyen-data-analyst-2026"},
    {"lieu": "France", "bas": 35000, "haut": 45000, "source": "coopererpourformer.fr", "url": "https://www.coopererpourformer.fr/salaire-data-analyst/"},
    {"lieu": "Paris", "bas": 40000, "haut": 50000, "source": "La nouvelle université", "url": "https://www.lanouvelleuniversite.fr/data-analyst-salaires-de-30k-a-70k-selon-l-experience"},
]

TELETRAVAIL = {"indifferent": "", "partiel": "1 à 2 jours de télétravail par semaine, à discuter.", "frequent": "3 jours de télétravail par semaine ou plus, à discuter.",
               "sur_site": "Présence sur site tous les jours possible.", "total": "Télétravail total souhaité."}

CERTIFICATIONS = [
    {"nom": "Power BI Data Analyst (PL-300)", "organisme": "Microsoft", "note": "La plus demandée pour un poste Power BI."},
    {"nom": "Fabric Analytics Engineer (DP-600)", "organisme": "Microsoft", "note": "La suite logique après la PL-300."},
    {"nom": "Fabric Data Engineer (DP-700)", "organisme": "Microsoft", "note": ""},
    {"nom": "Azure Data Fundamentals (DP-900)", "organisme": "Microsoft", "note": "Niveau débutant."},
    {"nom": "dbt Analytics Engineering", "organisme": "dbt Labs", "note": "Pour les postes d'analytics engineer."},
    {"nom": "SnowPro Core", "organisme": "Snowflake", "note": ""},
    {"nom": "Databricks Data Analyst Associate", "organisme": "Databricks", "note": ""},
    {"nom": "Google Data Analytics", "organisme": "Google, Coursera", "note": ""},
]


# ================================================================ chiffres


@dataclass(frozen=True)
class Mesure:
    """Une question chiffrée et la façon de placer la réponse dans une réalisation."""

    cle: str
    question: str
    fr: tuple[str, str]  # singulier, pluriel
    en: tuple[str, str]
    exemple: str = ""
    dans_fr: tuple[str, str] = ("", "")  # (expression à chiffrer, remplacement) ; sinon le chiffre va entre parenthèses
    dans_en: tuple[tuple[str, str], ...] = ()
    duree: bool = False  # deux durées : avant et après


MESURES = {m.cle: m for m in (
    Mesure("tableaux", "Combien de tableaux de bord as-tu livrés ?", ("tableau de bord", "tableaux de bord"), ("dashboard", "dashboards"), "12",
           (r"\bde tableaux de bord\b", "{de} tableaux de bord"), ((r"\bof (Power BI )?dashboards\b", r"of {n} \1dashboards"),)),
    Mesure("clients", "Pour combien de clients ?", ("client", "clients"), ("client", "clients"), "5",
           (r"\bpour (?:les|des) clients\b", "pour {n} clients"), ((r"\bfor the company's clients\b", "for {n} company clients"), (r"\bfor clients\b", "for {n} clients"))),
    Mesure("utilisateurs", "Combien de personnes s'en servent ?", ("utilisateur", "utilisateurs"), ("user", "users"), "40"),
    Mesure("indicateurs", "Combien d'indicateurs en tout ?", ("indicateur", "indicateurs"), ("indicator", "indicators"), "20",
           (r"\bd'indicateurs\b", "{de} indicateurs"), ((r"^Key indicators\b", "{N} key indicators"),)),
    Mesure("mesures_dax", "Combien de mesures DAX dans ton plus gros rapport ?", ("mesure DAX", "mesures DAX"), ("DAX measure", "DAX measures"), "60",
           (r"\bet mesures DAX\b", "et {n} mesures DAX"), ((r"\band DAX measures\b", "and {n} DAX measures"),)),
    Mesure("tables", "Combien de tables dans ton plus gros modèle ?", ("table", "tables"), ("table", "tables"), "15"),
    Mesure("lignes", "Combien de lignes de données en tout ?", ("ligne", "lignes"), ("row", "rows"), "500000"),
    Mesure("temps", "Combien de temps prenait le reporting avant, et maintenant ?", ("", ""), ("", ""), "",
           (r"\bpour réduire les délais de reporting\b", "qui font passer le reporting de {avant} à {apres}"), ((r"\bto shorten reporting time\b", "that cut reporting time from {avant} to {apres}"),), True),
    Mesure("gain", "Combien d'heures cela fait-il gagner par mois ?", ("heure gagnée par mois", "heures gagnées par mois"), ("hour saved per month", "hours saved per month"), "10"),
    Mesure("flux", "Combien d'échanges ou de flux as-tu automatisés ?", ("flux automatisé", "flux automatisés"), ("automated flow", "automated flows"), "6"),
    Mesure("notes", "Combien de notes de frais par mois passent par l'application ?", ("note de frais par mois", "notes de frais par mois"), ("claim per month", "claims per month"), "100"),
    Mesure("ecrans", "Combien d'écrans ou de pages as-tu développés ?", ("écran", "écrans"), ("screen", "screens"), "8"),
    Mesure("equipe", "À combien y avez-vous travaillé, toi compris ?", ("personne dans l'équipe", "personnes dans l'équipe"), ("person team", "people in the team"), "4"),
    Mesure("sources", "Combien de sources de données différentes ?", ("source de données", "sources de données"), ("data source", "data sources"), "5"),
    Mesure("tests", "Combien de tests automatisés ?", ("test", "tests"), ("test", "tests"), "30"),
    Mesure("interventions", "Combien d'interventions en tout ?", ("intervention", "interventions"), ("job", "jobs"), "20"),
)}

# Ce que dit la réalisation -> les questions utiles, dans l'ordre.
_REGLES = [
    (r"notes? de frais", ("utilisateurs", "notes", "gain")),
    (r"tableaux? de bord", ("tableaux", "clients", "utilisateurs", "gain")),
    (r"etoile|\bdax\b", ("tables", "mesures_dax", "lignes", "temps")),
    (r"indicateurs?|\bkpi\b", ("indicateurs", "utilisateurs", "sources")),
    (r"pipeline|collecte|entrepot|spark|agregation", ("lignes", "sources", "equipe")),
    (r"\btests?\b", ("tests", "equipe")),
    (r"automatis|synchronis", ("flux", "gain", "lignes")),
    (r"application|module|developpement", ("utilisateurs", "ecrans", "equipe")),
    (r"assistance|deploiement|support", ("interventions", "equipe")),
    (r"equipe", ("equipe",)),
]
_SANS_OBJET_A_L_ECOLE = {"utilisateurs", "clients", "gain", "notes", "interventions"}
UNITES = {"minute": ("minute", "minutes", "minute", "minutes"), "heure": ("heure", "heures", "hour", "hours"), "jour": ("jour", "jours", "day", "days"), "semaine": ("semaine", "semaines", "week", "weeks")}


def _deja(texte: str, m: Mesure) -> bool:
    """La réalisation donne déjà ce chiffre : « 8 indicateurs »."""
    mot = m.fr[1].split(" ")[0]
    return bool(mot) and bool(re.search(rf"\d[\d\s\u00a0\u202f.,]*(?:\w+ )?{re.escape(mot)}\b", texte))


def mesures_pour(texte: str, projet: bool = False, maximum: int = 4) -> list[Mesure]:
    simple = sans_accents(texte).lower()
    cles: list[str] = []
    for motif, lot in _REGLES:
        if re.search(motif, simple):
            cles += [c for c in lot if c not in cles and not (projet and c in _SANS_OBJET_A_L_ECOLE)]
            if len(cles) >= 3:
                break
    cles = cles or (["lignes", "equipe", "tests"] if projet else ["utilisateurs", "gain"])
    return [MESURES[c] for c in cles if not _deja(texte, MESURES[c])][:maximum]


_ECHELLES = {"": 1, "k": 1e3, "mille": 1e3, "millier": 1e3, "milliers": 1e3, "m": 1e6, "million": 1e6, "millions": 1e6}
_AINES = {"dizaine": 10, "douzaine": 12, "quinzaine": 15, "vingtaine": 20, "trentaine": 30, "quarantaine": 40, "cinquantaine": 50, "centaine": 100, "millier": 1000}


def _nombre(valeur: str) -> float | None:
    """« 1 200 », « 24k », « 2,5 millions », « une dizaine » -> nombre. Le reste n'est pas un chiffre."""
    t = re.sub(r"[\s\u00a0\u202f]", "", sans_accents(str(valeur)).lower())
    if t.removeprefix("une").removeprefix("un") in _AINES:
        return _AINES[t.removeprefix("une").removeprefix("un")]
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", t):
        t = re.sub(r"[.,]", "", t)
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)([a-z]*)", t)
    if not m or m[2] not in _ECHELLES:
        return None
    n = float(m[1].replace(",", ".")) * _ECHELLES[m[2]]
    return n if 0 < n < 1e12 else None


def _dire(n: float, precision: str, langue: str) -> str:
    """12 -> « 12 », « environ 12 », « plus de 12 » ; 2 000 000 -> « 2 millions »."""
    if n >= 1e6:
        gros = f"{n / 1e6:.3g}"
        texte = f"{gros.replace('.', ',')} million{'s' if n >= 2e6 else ''}" if langue == "fr" else f"{gros} million"
    elif n == int(n):
        texte = f"{int(n):,}".replace(",", " " if langue == "fr" else ",")
    else:
        texte = f"{n:g}".replace(".", "," if langue == "fr" else ".")
    avant = {"environ": ("environ ", "about "), "plus": ("plus de ", "more than ")}.get(precision, ("", ""))
    return avant[langue != "fr"] + texte


def _de(texte: str) -> str:
    return f"d'{texte}" if texte[:1] in "aeiou" else f"de {texte}"


def _accorder(n: float, m: Mesure, precision: str, langue: str) -> str:
    formes = m.fr if langue == "fr" else m.en
    nom = formes[n >= 2]
    lien = ("de " if nom[:1] not in "aeiouhé" else "d'") if langue == "fr" and n >= 1e6 else ""  # « 2 millions de lignes »
    return f"{_dire(n, precision, langue)} {lien}{nom}"


def _duree(valeur: Any, unite: str, langue: str) -> str:
    n = _nombre(str(valeur or ""))
    if n is None or unite not in UNITES:
        return ""
    formes = UNITES[unite][:2] if langue == "fr" else UNITES[unite][2:]
    return f"{_dire(n, '', langue)} {formes[n >= 2]}"


def _gagne_du_temps(r: dict[str, Any]) -> bool:
    """Faux si le temps d'après n'est pas plus court : la phrase dirait le contraire de ce qui s'est passé."""
    avant, apres = _nombre(str(r.get("valeur") or "")), _nombre(str(r.get("apres") or ""))
    minutes = {"minute": 1, "heure": 60, "jour": 1440, "semaine": 10_080}
    return bool(avant and apres) and apres * minutes.get(r.get("unite_apres", ""), 0) < avant * minutes.get(r.get("unite", ""), 0)


def _placer(phrase: str, motif: str, modele: str, valeurs: dict[str, str]) -> str:
    """La phrase avec le chiffre à sa place, ou rien si l'expression n'y figure pas."""
    m = re.search(motif, phrase)
    return phrase[:m.start()] + m.expand(modele.format(**valeurs)) + phrase[m.end():] if m else ""


def chiffrer(texte: Texte, reponses: dict[str, dict[str, Any]]) -> Texte:
    """Place les chiffres donnés dans la réalisation, en français et en anglais."""
    sortie = {}
    for langue in ("fr", "en"):
        phrase, reste = getattr(texte, langue).strip().rstrip("."), []
        if not phrase:
            sortie[langue] = ""
            continue
        for cle, r in reponses.items():
            m = MESURES.get(cle)
            if m is None:
                continue
            motifs = (m.dans_fr,) if langue == "fr" and m.dans_fr[0] else m.dans_en if langue == "en" else ()
            if m.duree:
                avant, apres = _duree(r.get("valeur"), r.get("unite", ""), langue), _duree(r.get("apres"), r.get("unite_apres", ""), langue)
                if not avant or not apres or not _gagne_du_temps(r):
                    continue
                valeurs, seul = {"avant": avant, "apres": apres}, f"reporting passé de {avant} à {apres}" if langue == "fr" else f"reporting time cut from {avant} to {apres}"
            else:
                n = _nombre(r.get("valeur") or "")
                if n is None:
                    continue
                dit = _dire(n, r.get("precision", ""), langue)
                valeurs, seul = {"n": dit, "N": dit[:1].upper() + dit[1:], "de": _de(dit)}, _accorder(n, m, r.get("precision", ""), langue)
                if n < 2 or n >= 1e6:
                    motifs = ()  # « 1 tableau de bord », « 2 millions de lignes » : l'accord change, on l'écrit à part
            nouvelle = next((x for motif, modele in motifs if (x := _placer(phrase, motif, modele, valeurs))), None)
            if nouvelle:
                phrase = nouvelle
            else:
                reste.append(seul)
        if reste:
            phrase += f", {', '.join(reste)}" if phrase.endswith(")") else f" ({', '.join(reste)})"
        sortie[langue] = phrase
    return Texte(**sortie)


# =============================================================== activités


@dataclass(frozen=True)
class Activite:
    cle: str
    groupe: str
    question: str
    fr: str
    en: str
    tags: tuple[str, ...]


ACTIVITES = [
    Activite("besoin", "relation", "Recueillir le besoin auprès des clients ou des équipes", "recueil du besoin", "requirements gathering", ("Recueil du besoin",)),
    Activite("restitution", "relation", "Présenter tes tableaux de bord et tes analyses", "présentation des résultats", "presentation of results", ("Data visualisation",)),
    Activite("formation", "relation", "Former ou accompagner les personnes qui utilisent tes rapports", "formation des utilisateurs", "user training", ("Formation des utilisateurs",)),
    Activite("documentation", "relation", "Écrire de la documentation", "documentation", "documentation", ("Documentation",)),
    Activite("projets", "relation", "Mener plusieurs projets ou clients de front", "gestion de projets en parallèle", "project management across several clients", ("Gestion de projet",)),
    Activite("preparation", "donnees", "Préparer les données avec Power Query", "préparation des données avec Power Query", "data preparation with Power Query", ("Power Query",)),
    Activite("requetes", "donnees", "Écrire des requêtes SQL sur des bases métier", "requêtes SQL sur les bases métier", "SQL queries on business databases", ("SQL",)),
    Activite("qualite", "donnees", "Contrôler et corriger la qualité des données", "contrôle de la qualité des données", "data quality checks", ("Qualité des données",)),
    Activite("dictionnaire", "donnees", "Définir les indicateurs, tenir un dictionnaire de données", "dictionnaire de données", "data dictionary", ("Gouvernance des données", "KPI")),
    Activite("rgpd", "donnees", "Protéger des données personnelles (RGPD)", "respect du RGPD", "GDPR compliance", ("RGPD",)),
    Activite("service", "plateforme", "Publier sur Power BI Service et planifier les actualisations", "publication sur Power BI Service avec actualisation planifiée",
             "publishing to Power BI Service with scheduled refresh", ("Power BI",)),
    Activite("rls", "plateforme", "Limiter ce que chaque personne peut voir (sécurité par ligne, RLS)", "sécurité au niveau des lignes (RLS)", "row-level security (RLS)", ("Power BI",)),
    Activite("maintenance", "plateforme", "Maintenir et faire évoluer des rapports existants", "maintenance et évolution des rapports", "maintenance and improvement of existing reports", ("Power BI", "Reporting")),
]
_PAR_CLE = {a.cle: a for a in ACTIVITES}
GROUPES = {"relation": "Avec les clients et les équipes", "donnees": "Avec les données", "plateforme": "Sur Power BI"}


def phrase_activites(cles: list[str], groupe: str) -> Texte:
    choisies = [a for a in ACTIVITES if a.groupe == groupe and a.cle in cles]
    if not choisies:
        return Texte()

    def assembler(mots: list[str], et: str) -> str:
        t = ", ".join(mots[:-1]) + (f" {et} " if len(mots) > 1 else "") + mots[-1]
        return t[:1].upper() + t[1:]

    return Texte(fr=assembler([a.fr for a in choisies], "et"), en=assembler([a.en for a in choisies], "and"))


# =================================================================== état


def _etat(s: Session) -> dict[str, Any]:
    e = reglages.lire(s, "questionnaire") or {}
    return {"faites": [], "chiffres": {}, "passes": [], "activites": {"cles": [], "textes": {}}, "outils": {}, "recherche": {}} | e


def _garder(s: Session, e: dict[str, Any]) -> None:
    reglages.ecrire(s, "questionnaire", e)


def _poste(p: Profil):
    return p.en_poste() or (p.experiences[0] if p.experiences else None)


def _points(p: Profil) -> list[tuple[str, Point, bool]]:
    """Réalisations à chiffrer : le travail d'abord, puis les projets qui n'ont encore aucun chiffre."""
    travail = [(e.entreprise, x, False) for e in p.experiences for x in e.points if not x.id.startswith("act_")]
    projets = [(e.nom.fr, x, True) for e in p.projets if e.actif for x in e.points]
    return travail + projets


def _trouver_point(p: Profil, ident: str) -> Point | None:
    return next((x for _, x, _ in _points(p) if x.id == ident), None)


def _marche(s: Session, recherche: dict[str, Any]) -> tuple[int, Counter[str]]:
    """Ce que citent les offres de tes métiers dans toute la France, hors stage et alternance."""
    lignes = s.scalars(select(Offre).options(*offres.SANS_TEXTE).where(Offre.active.is_(True), Offre.doublon_de.is_(None), Offre.famille.in_(recherche["familles"])))
    retenues = [o for o in lignes if o.contrat not in ("Stage", "Alternance")]
    return len(retenues), Counter(c["nom"] for o in retenues for c in o.competences)


def _mesurer(lot: list[Offre], niveaux: dict[str, float], recherche: dict[str, Any]) -> dict[str, int]:
    notes = [score.noter(o, niveaux, recherche)[0] for o in lot]
    parts = []
    for o in lot:
        total = sum(c["poids"] for c in o.competences)
        if total:
            parts.append(sum(c["poids"] for c in o.competences if niveaux.get(c["nom"])) / total)
    return {"couverture": round(100 * mean(parts)) if parts else 0, "score": round(mean(notes)) if notes else 0, "fortes": sum(n >= 75 for n in notes)}


def effet(s: Session, p: Profil, e: dict[str, Any], recherche: dict[str, Any]) -> dict[str, Any]:
    """Avant et maintenant, sur les mêmes offres : celles de tes critères actuels."""
    lot = list(s.scalars(select(Offre).options(*offres.SANS_TEXTE).where(*offres.visibles(), *offres.conditions_criteres(recherche))))
    return {"offres": len(lot), "avant": _mesurer(lot, e["depart"], recherche), "maintenant": _mesurer(lot, p.niveaux(), recherche)}


def lire(s: Session) -> dict[str, Any]:
    p, e, recherche = profil.lire(s), _etat(s), reglages.lire(s, "recherche")
    if "depart" not in e:
        e["depart"] = p.niveaux()
        _garder(s, e)
    niveaux = p.niveaux()
    total, presence = _marche(s, recherche)

    chiffres = []
    for ou, x, projet in _points(p):
        fait = e["chiffres"].get(x.id)
        origine = Texte(**fait["origine"]) if fait else Texte(fr=x.fr, en=x.en)
        a_un_chiffre = bool(re.search(r"\d", origine.fr))
        if projet and a_un_chiffre and not fait:
            continue
        chiffres.append({
            "id": x.id, "ou": ou, "projet": projet, "origine": origine.model_dump(), "actuel": {"fr": x.fr, "en": x.en}, "deja": a_un_chiffre,
            "etat": "fait" if fait else "passe" if x.id in e["passes"] else "a_faire", "reponses": fait["reponses"] if fait else {},
            "mesures": [{"cle": m.cle, "question": m.question, "exemple": m.exemple, "duree": m.duree} for m in mesures_pour(origine.fr, projet)],
        })

    actives = e["activites"]
    poste = _poste(p)
    textes = {}
    for g in GROUPES:
        existant = next((x for x in poste.points if x.id == f"act_{g}"), None) if poste else None
        textes[g] = {"fr": existant.fr, "en": existant.en} if existant else None

    outils = []
    for nom, nb in presence.most_common():
        reponse = e["outils"].get(nom)
        pas_un_outil = nom == "Gouvernance des données" or PAR_NOM[nom].categorie == "Méthode" and nom != "Jira / Confluence"  # demandé à l'étape « travail »
        if reponse is None and (nb < 2 or niveaux.get(nom, 0) >= 0.8 or pas_un_outil):
            continue
        outils.append({"nom": nom, "categorie": PAR_NOM[nom].categorie, "nb": nb, "reponse": reponse, "notions": reponse is None and niveaux.get(nom, 0) > 0})

    anglais = next((x for x in p.langues if x.nom.fr.lower().startswith("anglais")), None)
    faits = {
        "recherche": (int(bool(recherche.get("salaire_min"))) + int("teletravail" in e["recherche"]) + int("mobilite" in e["recherche"]), 3),
        "chiffres": (sum(c["etat"] != "a_faire" for c in chiffres if not c["projet"]), sum(not c["projet"] for c in chiffres)),
        "travail": (len(actives["cles"]), 0), "outils": (sum(o["reponse"] is not None for o in outils), len(outils)),
        "preuves": (len(p.certifications), 0), "liens": (sum(bool(x.lien) for x in p.projets if x.actif) + bool(p.identite.site) + bool(p.motivation.fr), 0),
    }
    etapes = [{"cle": c, "titre": t, "faite": c in e["faites"] or (faits[c][1] > 0 and faits[c][0] >= faits[c][1]), "nb": faits[c][0], "total": faits[c][1]} for c, t in ETAPES]
    return {
        "etapes": etapes, "effet": effet(s, p, e, recherche), "offres_metier": total,
        "recherche": {k: recherche[k] for k in ("salaire_min", "salaire_cible", "regions", "familles", "contrats", "entreprises_exclues")}
        | {"teletravail": e["recherche"].get("teletravail"), "mobilite": e["recherche"].get("mobilite") or {"vehicule": False, "demenager": False}, "mobilite_dite": "mobilite" in e["recherche"],
           "disponibilite": p.reponse("disponibilite"), "ville": p.identite.ville, "permis": p.identite.permis, "phrase_salaire": p.reponse("salaire"), "phrase_mobilite": p.reponse("mobilite")},
        "reperes": REPERES, "salaires_lus": _salaires(s, recherche),
        "familles": [{"cle": k, "nom": v} for k, v in analyse.FAMILLES.items()],
        "regions": [{"cle": k, "nom": v} for k, v in sorted(analyse._communes()[1].items(), key=lambda x: x[1])],
        "chiffres": chiffres,
        "travail": {"poste": poste.entreprise if poste else "", "cles": actives["cles"], "textes": textes,
                    "groupes": [{"cle": g, "titre": t, "activites": [{"cle": a.cle, "question": a.question, "nb": max((presence[x] for x in a.tags if PAR_NOM[x].categorie == "Méthode" or x in ("Power Query", "Qualité des données", "Gouvernance des données")), default=0)}
                                                                      for a in ACTIVITES if a.groupe == g]} for g, t in GROUPES.items()]},
        "outils": outils,
        "certifications": {"liste": [c.model_dump() for c in p.certifications], "suggestions": CERTIFICATIONS},
        "anglais": {"niveau": anglais.niveau.fr if anglais else "", "phrase": p.reponse("anglais")},
        "liens": {"projets": [{"id": x.id, "nom": x.nom.fr, "lien": x.lien} for x in p.projets if x.actif], "site": p.identite.site, "github": p.identite.github, "motivation": p.motivation.model_dump()},
    }


def avancement(s: Session) -> dict[str, int]:
    """Pour l'accueil : sans mesurer l'effet, qui demande de relire les offres."""
    p, e, recherche = profil.lire(s), _etat(s), reglages.lire(s, "recherche")
    travail = [x.id for _, x, projet in _points(p) if not projet]
    faites = set(e["faites"])
    if travail and all(i in e["chiffres"] or i in e["passes"] for i in travail):
        faites.add("chiffres")
    if recherche.get("salaire_min") and {"teletravail", "mobilite"} <= e["recherche"].keys():
        faites.add("recherche")
    return {"faites": len(faites), "total": len(ETAPES)}


def _salaires(s: Session, recherche: dict[str, Any]) -> list[dict[str, Any]]:
    """Les salaires écrits dans les offres de tes métiers, pour comparer aux repères."""
    lignes = s.scalars(select(Offre).options(*offres.SANS_TEXTE).where(
        Offre.active.is_(True), Offre.doublon_de.is_(None), Offre.salaire_min.is_not(None), Offre.famille.in_([*recherche["familles"], "business_analyst", "data_engineer"])))
    retenues = [o for o in lignes if o.contrat not in ("Stage", "Alternance") and o.niveau not in ("senior", "direction") and (o.experience_min or 0) <= 5]
    retenues.sort(key=lambda o: o.salaire_min)
    return [{"id": o.id, "titre": analyse.titre_propre(o.titre), "entreprise": o.entreprise, "bas": o.salaire_min, "haut": o.salaire_max, "experience": o.experience_min} for o in retenues[:8]]


# ================================================================ réponses


def _repondre(p: Profil, ident: str, question: str, texte: str) -> None:
    ligne = next((r for r in p.reponses if r.id == ident), None)
    if ligne:
        ligne.reponse = texte
    else:
        p.reponses.append(Reponse(id=ident, question=question, reponse=texte))


def _euros(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " €"


def repondre_recherche(s: Session, r: dict[str, Any]) -> None:
    p, e = profil.lire(s), _etat(s)
    change = {k: r[k] for k in ("salaire_min", "salaire_cible", "regions", "familles", "contrats", "entreprises_exclues") if r.get(k) is not None}
    if change:
        reglages.modifier(s, "recherche", change)
    recherche = reglages.lire(s, "recherche")
    if {"salaire_min", "salaire_cible"} & change.keys():
        bas, haut = recherche["salaire_min"], recherche["salaire_cible"]
        dire = f"Entre {_euros(bas)} et {_euros(haut)} brut par an" if bas and haut and haut > bas else f"À partir de {_euros(bas or haut)} brut par an" if bas or haut else ""
        _repondre(p, "salaire", "Prétentions salariales", f"{dire}, selon le poste et les avantages." if dire else "")
    if r.get("teletravail") is not None:
        e["recherche"]["teletravail"] = r["teletravail"]
        _repondre(p, "teletravail", "Télétravail souhaité", TELETRAVAIL[r["teletravail"]] or "Rythme à définir ensemble, avec ou sans télétravail.")
    if r.get("mobilite") is not None or "regions" in change:
        mobilite = r.get("mobilite") or e["recherche"].get("mobilite")
        if mobilite is not None:
            e["recherche"]["mobilite"] = mobilite
            _repondre(p, "mobilite", "Mobilité et permis", _dire_mobilite(p, mobilite, recherche["regions"]))
    profil.ecrire(s, p)
    _garder(s, e)


def _dire_mobilite(p: Profil, m: dict[str, bool], regions: list[str]) -> str:
    noms = [analyse._communes()[1][r] for r in regions if r in analyse._communes()[1]]
    permis = p.identite.permis[:1].lower() + p.identite.permis[1:] if p.identite.permis else ""
    voiture = " et véhicule" if m.get("vehicule") else ""
    debut = ", ".join(x for x in (f"J'habite à {p.identite.ville}" if p.identite.ville else "", f"{permis}{voiture}" if permis else voiture.removeprefix(" et ")) if x)
    ou = ("Toute la France me convient" if not noms else f"Je cherche dans ces régions : {', '.join(noms)}" if len(noms) > 1 else f"Je cherche en {noms[0]}" if noms[0][:1] in "ÎINBO" else f"Région : {noms[0]}")
    return f"{debut}. {ou}{', et je peux déménager' if m.get('demenager') else ''}.".removeprefix(". ")


def proposer(s: Session, ident: str, reponses: dict[str, dict[str, Any]]) -> Texte | None:
    p, e = profil.lire(s), _etat(s)
    x = _trouver_point(p, ident)
    return chiffrer(_origine(x, e["chiffres"].get(ident)), reponses) if x else None


def _origine(x: Point, fait: dict[str, Any] | None) -> Texte:
    """La phrase d'avant les chiffres, sauf si tu l'as retouchée depuis dans Mon profil."""
    if fait and {"fr": x.fr, "en": x.en} == fait["resultat"]:
        return Texte(**fait["origine"])
    return Texte(fr=x.fr, en=x.en)


def repondre_chiffres(s: Session, ident: str, reponses: dict[str, dict[str, Any]], texte: Texte | None, action: str) -> bool:
    p, e = profil.lire(s), _etat(s)
    x = _trouver_point(p, ident)
    if x is None:
        return False
    fait = e["chiffres"].get(ident)
    e["passes"] = [i for i in e["passes"] if i != ident]
    if action == "passer":
        e["passes"].append(ident)
    elif action == "annuler":
        if fait:
            avant = _origine(x, fait)
            x.fr, x.en = avant.fr, avant.en
            del e["chiffres"][ident]
    else:
        origine = _origine(x, fait)
        final = texte or chiffrer(origine, reponses)
        x.fr, x.en = final.fr.strip() or origine.fr, final.en.strip() or origine.en
        e["chiffres"][ident] = {"origine": origine.model_dump(), "reponses": reponses, "resultat": {"fr": x.fr, "en": x.en}}
    profil.ecrire(s, p)
    _garder(s, e)
    return True


def repondre_activites(s: Session, cles: list[str], textes: dict[str, Texte]) -> None:
    """Une réalisation par groupe d'activités cochées, rattachée à ton poste actuel."""
    p, e = profil.lire(s), _etat(s)
    poste, avant = _poste(p), set(e["activites"]["cles"])
    cles = [a.cle for a in ACTIVITES if a.cle in cles]
    e["activites"] = {"cles": cles, "textes": {}}
    if poste:
        for g in GROUPES:
            du_groupe = {a.cle for a in ACTIVITES if a.groupe == g}
            existant = next((x for x in poste.points if x.id == f"act_{g}"), None)
            if not du_groupe & set(cles):
                poste.points = [x for x in poste.points if x is not existant]
                continue
            garder = existant if existant and du_groupe & set(cles) == du_groupe & avant else None  # rien n'a changé : ta phrase reste
            t = textes.get(g) or (Texte(fr=garder.fr, en=garder.en) if garder else phrase_activites(cles, g))
            tags = list(dict.fromkeys(t_ for c in cles if c in du_groupe for t_ in _PAR_CLE[c].tags))
            if existant:
                existant.fr, existant.en, existant.tags = t.fr, t.en, tags
            else:
                poste.points.append(Point(id=f"act_{g}", fr=t.fr, en=t.en, tags=tags))
    profil.ecrire(s, p)
    _garder(s, e)


GROUPE_DE = {"BI & visualisation": "bi", "Langages": "langages", "Bases de données": "bdd", "Data engineering": "data_eng", "Cloud": "data_eng", "Statistiques & IA": "ia"}


def ajouter_competence(p: Profil, nom: str, niveau: int, baisser: bool = False) -> Competence:
    """Ajoute une compétence au bon groupe, ou change le niveau de celle qui existe."""
    refs = reconnaitre(nom)
    existante = next((c for c in p.competences if c.nom.lower() == nom.lower() or (refs and c.references() == refs)), None)
    if existante:
        existante.niveau = niveau if baisser else max(existante.niveau, niveau)
        return existante
    groupe = GROUPE_DE.get(PAR_NOM[refs[0]].categorie if refs else "", "outils")
    groupes = [g.cle for g in p.groupes]
    p.competences.append(Competence(nom=nom, groupe=groupe if groupe in groupes else (groupes[-1] if groupes else "outils"), niveau=niveau))
    return p.competences[-1]


def repondre_outil(s: Session, nom: str, niveau: int | None) -> bool:
    """3 en entreprise, 2 en projet, 1 notions, 0 jamais utilisé, None pour effacer la réponse."""
    if nom not in PAR_NOM:
        return False
    p, e = profil.lire(s), _etat(s)
    avant = e["outils"].get(nom)
    if avant:  # la réponse précédente avait modifié le profil : on revient d'abord à l'état d'origine
        depart = e["origines_outils"].get(nom) if "origines_outils" in e else None
        for c in [c for c in p.competences if nom in c.references()]:
            if depart:
                c.niveau = depart
            elif c.references() == [nom]:
                p.competences.remove(c)
    if niveau:
        existante = next((c for c in p.competences if nom in c.references()), None)
        e.setdefault("origines_outils", {})[nom] = existante.niveau if existante else None
        ajouter_competence(p, existante.nom if existante else nom, niveau, baisser=True)
    if niveau is None:
        e["outils"].pop(nom, None)
    else:
        e["outils"][nom] = niveau
    profil.ecrire(s, p)
    _garder(s, e)
    return True


def refuser_le_reste(s: Session) -> None:
    """« Je n'utilise aucun des autres » : la liste est finie en un clic."""
    ouverts = [o["nom"] for o in lire(s)["outils"] if o["reponse"] is None and not o["notions"]]
    e = _etat(s)
    e["outils"] |= dict.fromkeys(ouverts, 0)
    e["faites"] = [*dict.fromkeys([*e["faites"], "outils"])]
    _garder(s, e)


def repondre_certifications(s: Session, liste: list[Certification]) -> None:
    p = profil.lire(s)
    p.certifications = [c for c in liste if c.nom.strip()]
    profil.ecrire(s, p)


def repondre_anglais(s: Session, niveau: str, test: str, points: str) -> None:
    p = profil.lire(s)
    ligne = next((x for x in p.langues if x.nom.fr.lower().startswith("anglais")), None)
    dit = ", ".join(x for x in (niveau.strip(), f"{test.strip()} {points.strip()}".strip() if points.strip() else "") if x)
    if ligne is None:
        p.langues.append(profil.Langue(nom=Texte(fr="Anglais", en="English"), niveau=Texte(fr=dit, en=dit)))
    else:
        ligne.niveau = Texte(fr=dit, en=dit)
    _repondre(p, "anglais", "Niveau d'anglais", dit)
    profil.ecrire(s, p)


def adresse(texte: str) -> str:
    """« https://github.com/moi/projet/ » -> « github.com/moi/projet » ; vide si ce n'est pas une adresse."""
    t = re.sub(r"^https?://(?:www\.)?", "", texte.strip(), flags=re.I).rstrip("/")
    return t if re.fullmatch(r"[\w-]+(?:\.[\w-]+)+(?:[/?#][^\s<>\"{}\\]*)?", t) else ""


def repondre_liens(s: Session, projets: dict[str, str], site: str | None, github: str | None, motivation: Texte | None) -> None:
    p = profil.lire(s)
    for x in p.projets:
        if x.id in projets:
            x.lien = adresse(projets[x.id])
    if site is not None:
        p.identite.site = adresse(site)
    if github is not None:
        p.identite.github = adresse(github)
    if motivation is not None:
        p.motivation = motivation
    profil.ecrire(s, p)


def marquer(s: Session, cle: str, faite: bool) -> None:
    e = _etat(s)
    e["faites"] = [c for c in e["faites"] if c != cle] + ([cle] if faite else [])
    _garder(s, e)
