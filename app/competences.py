"""Référentiel de compétences data et détection dans un texte d'offre.

Chaque compétence a des motifs (regex) cherchés dans un texte sans accents.
Les mots ambigus (R, SAS, BI, Excel...) ont une règle à part, sensible à la casse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

# Même longueur avant/après : les positions restent valables dans le texte d'origine.
_ACCENTS = str.maketrans(
    "àâäáãåçéèêëíìîïñóòôöõúùûüýÿÀÂÄÁÃÅÇÉÈÊËÍÌÎÏÑÓÒÔÖÕÚÙÛÜÝ’`´–—‑\u00a0\u202f",
    "aaaaaaceeeeiiiinooooouuuuyyAAAAAACEEEEIIIINOOOOOUUUUY'''---  ",
)


def sans_accents(texte: str) -> str:
    return texte.translate(_ACCENTS)


@dataclass(frozen=True)
class Competence:
    nom: str
    categorie: str
    poids: float
    motif: str = ""  # insensible à la casse
    exact: str = ""  # sensible à la casse


def C(nom, categorie, poids, motif="", exact=""):
    return Competence(nom, categorie, poids, motif, exact)


BI, LANG, BDD, DE, CLOUD, IA, WEB, METH, METIER = (
    "BI & visualisation",
    "Langages",
    "Bases de données",
    "Data engineering",
    "Cloud",
    "Statistiques & IA",
    "Web analytics",
    "Méthode",
    "Outils métier",
)

_VOISIN = r"(?:Python|SQL|Scala|SAS|SPSS|Matlab|MATLAB|Julia|VBA|Java|R|Stata|STATA)"

REFERENTIEL: list[Competence] = [
    # --- BI ---
    C("Power BI", BI, 3, r"power\s?-?bi\b"),
    C("DAX", BI, 2, exact=r"\bDAX\b"),
    C("Power Query", BI, 1.5, r"power\s?query|langage m\b"),
    C("Tableau", BI, 2.5, r"tableau (?:software|desktop|server|prep|online|cloud|public)",
      r"(?<!\w)Tableau(?!x| de | des | d'| recapitulatif| comparatif| croise)(?=[\s,;/).&+]|$)"),
    C("Looker Studio", BI, 1.5, r"looker\s?studio|(?:google )?data\s?studio"),
    C("Looker", BI, 2, exact=r"\bLooker\b(?! ?[Ss]tudio)"),
    C("Qlik", BI, 2, r"qlik(?:\s?view|\s?sense)?\b"),
    C("SAP BusinessObjects", BI, 1.5, r"business\s?objects?\b(?! are)", r"\bSAP B[OI]\b"),
    C("MicroStrategy", BI, 1.5, r"microstrategy"),
    C("Metabase", BI, 1.5, r"metabase"),
    C("Superset", BI, 1.2, r"(?:apache )?superset"),
    C("Sigma / Omni / Hex", BI, 1, r"\bomni analytics\b|\bsigma computing\b", r"\bHex\b"),
    C("Grafana", BI, 1, r"grafana"),
    C("Excel", BI, 1.5, r"(?:ms|microsoft) excel|tableaux? croises? dynamiques?|pivot tables?", r"\b(?:Excel|EXCEL)\b"),
    C("Google Sheets", BI, 0.8, r"google sheets?|gsheets?"),
    C("Tableaux de bord", BI, 1.5, r"tableaux? de bord|dash-?boards?|dashboarding"),
    C("Data visualisation", BI, 1.5, r"data\s?-?vi[sz](?:ualisation|ualization)?\b|visualisations? de donnees|data story-?telling"),
    C("Reporting", BI, 1.2, r"reportings?\b|\brapports? d'(?:analyse|activite)"),
    C("KPI", BI, 1.2, r"\bkpis?\b|indicateurs? (?:cles?|de performance|de pilotage)"),
    C("Business Intelligence", BI, 1.5, r"business intelligence|informatique decisionnelle|\bdecisionnel(?:le)?s?\b", r"\bBI\b"),
    C("Power Apps", BI, 1, r"power\s?apps?|power\s?platform"),
    C("Power Automate", BI, 1, r"power\s?automate"),
    # --- Langages ---
    C("SQL", LANG, 3, r"\bsql\b(?! ?server)|\bpl/?sql\b|\bt-?sql\b"),
    C("Python", LANG, 2.5, r"\bpython\b"),
    C("R", LANG, 1.5, r"\brstudio\b|\btidyverse\b|\br shiny\b|\blangage r\b",
      rf"{_VOISIN}\s?(?:[,/&+]|\bet\b|\bou\b|\band\b|\bor\b|-)\s?R(?![\w&'-])|(?<![\w&'.-])R\s?(?:[,/+]|\bet\b|\bou\b|\band\b|\bor\b)\s?{_VOISIN}\b"),
    C("SAS", LANG, 1.2, r"\bsas (?:enterprise guide|viya|visual analytics|base|studio|macro)",
      r"(?:Python|SQL|R|SPSS|Stata|Matlab)\s?(?:[,/&+]|\bet\b|\bou\b)\s?SAS\b|\bSAS\s?(?:[,/&+]|\bet\b|\bou\b)\s?(?:Python|SQL|R\b|SPSS|Stata)"),
    C("VBA", LANG, 1, r"\bvba\b|macros? excel"),
    C("Scala", LANG, 1.2, r"\bscala\b"),
    C("Java", LANG, 1, r"\bjava\b(?!\s?script)"),
    C("JavaScript / TypeScript", LANG, 0.8, r"java\s?script|typescript|node\.?js"),
    C("React", LANG, 0.6, r"react(?:\.?js)?\b(?! (?:quickly|to))"),
    C("Bash", LANG, 0.7, r"\bbash\b|\bshell\b(?: script)?|\blinux\b|\bunix\b"),
    # --- Bases de données ---
    C("PostgreSQL", BDD, 1.5, r"postgre(?:s|sql)?\b"),
    C("MySQL", BDD, 1.2, r"\bmysql\b|mariadb"),
    C("SQL Server", BDD, 1.5, r"sql server|\bmssql\b|\bssms\b|\bssis\b|\bssas\b|\bssrs\b|\bmsbi\b"),
    C("Oracle", BDD, 1.2, r"\boracle\b"),
    C("MongoDB", BDD, 1, r"mongo\s?db"),
    C("Redis", BDD, 0.8, r"\bredis\b"),
    C("NoSQL", BDD, 1, r"\bno-?sql\b"),
    C("Elasticsearch", BDD, 1, r"elastic\s?search|\bkibana\b|\belk\b"),
    C("BigQuery", BDD, 2, r"big\s?query"),
    C("Snowflake", BDD, 2, r"snowflake"),
    C("Redshift", BDD, 1.5, r"redshift"),
    C("Databricks", BDD, 2, r"databricks|delta lake"),
    C("ClickHouse", BDD, 1, r"clickhouse"),
    C("DuckDB", BDD, 0.8, r"duckdb"),
    C("Hive", BDD, 1, exact=r"(?<!Data )\bHive(?:QL)?\b|\bHIVE\b"),
    # --- Data engineering ---
    C("ETL / ELT", DE, 1.8, r"\betl\b|\belt\b|\breverse etl\b"),
    C("dbt", DE, 2, r"\bdbt\b"),
    C("Airflow", DE, 1.8, r"airflow|cloud composer"),
    C("Dagster", DE, 1, r"\bdagster\b|\bprefect\b"),
    C("Orchestration", DE, 1, r"orchestrat(?:ion|eur|or)s?\b"),
    C("Kafka", DE, 1.2, r"\bkafka\b"),
    C("Spark", DE, 1.5, r"\bpyspark\b", r"\bSpark\b|\bSPARK\b"),
    C("Hadoop", DE, 1, r"\bhadoop\b|\bhdfs\b"),
    C("Streaming temps réel", DE, 1, r"streaming (?:de donnees|data)|data streaming|temps reel|real-?time (?:data|pipeline|processing)"),
    C("Talend", DE, 1.3, r"talend"),
    C("Informatica", DE, 1, r"\binformatica\b"),
    C("Alteryx", DE, 1.3, r"alteryx"),
    C("Dataiku", DE, 1.5, r"dataiku"),
    C("Fivetran / Airbyte", DE, 1, r"fivetran|airbyte|\bstitch\b"),
    C("Pipelines de données", DE, 1.3, r"pipelines? (?:de |of )?(?:donnees|data)|data pipelines?|pipelines? d'(?:ingestion|alimentation)"),
    C("Data Warehouse", DE, 1.6, r"data\s?-?ware\s?houses?|entrepots? de donnees|\bdwh\b|\bedw\b|data\s?marts?"),
    C("Data Lake", DE, 1.2, r"data\s?-?lakes?(?:house)?\b|\blakehouse\b"),
    C("Modélisation de données", DE, 1.8, r"modelisations? (?:de |des )?(?:la )?(?:donnees|data|dimensionnelle|semantique)|data model(?:l?ing|s)?\b|modeles? (?:de donnees|semantiques?|dimensionnels?)|semantic (?:layer|model)"),
    C("Schéma en étoile", DE, 1.5, r"(?:schema|modele|modelisation)s? en (?:etoile|flocon)|star schema|snowflake schema|dimensional model|\bkimball\b"),
    C("Qualité des données", DE, 1.5, r"qualite (?:de |des )?(?:la )?(?:donnees|data)|data quality|fiabilis(?:er|ation) (?:de |des |les |la )?(?:donnees|data)"),
    C("Gouvernance des données", DE, 1.2, r"gouvernance (?:de |des )?(?:la )?(?:donnees|data)|data governance|data catalog(?:ue)?|dictionnaire (?:de |des )donnees"),
    C("API REST", DE, 1, r"\bapis?\b"),
    C("Docker", DE, 1, r"\bdocker\b|conteneuris"),
    C("Kubernetes", DE, 0.8, r"kubernetes|\bk8s\b"),
    C("Terraform", DE, 0.8, r"terraform|infrastructure as code"),
    C("CI/CD", DE, 1, r"\bci\s?/\s?cd\b|github actions|gitlab[- ]ci|integration continue"),
    C("Git", DE, 1, r"\bgit(?:hub|lab)?\b"),
    C("FastAPI", DE, 0.6, r"fastapi|\bflask\b"),
    C("Django", DE, 0.6, r"\bdjango\b"),
    # --- Cloud ---
    C("Azure", CLOUD, 1.5, r"\bazure\b"),
    C("Microsoft Fabric", CLOUD, 1.6, r"(?:microsoft|ms) fabric|\bonelake\b", r"(?<=Power BI[ ,/&])\s?Fabric\b|\bFabric\s?[,/&(]"),
    C("Azure Synapse / Data Factory", CLOUD, 1.3, r"\bsynapse\b|data factory", r"\bADF\b"),
    C("AWS", CLOUD, 1.5, r"\baws\b|amazon web services|\bathena\b"),
    C("GCP", CLOUD, 1.5, r"\bgcp\b|google cloud"),
    # --- Statistiques & IA ---
    C("Statistiques", IA, 1.5, r"statisti(?:que|c)s?\b|statistical|econometri"),
    C("Machine Learning", IA, 1.3, r"machine learning|apprentissage (?:automatique|supervise)|modeles? predictifs?|predictive model", r"\bML\b"),
    C("Deep Learning", IA, 0.8, r"deep learning|tensorflow|pytorch|keras|reseaux? de neurones"),
    C("NLP", IA, 0.8, r"\bnlp\b|traitement (?:automatique )?du langage|natural language processing"),
    C("IA générative / LLM", IA, 1.2, r"ia generatives?|gen(?:erative)?\s?-?ai\b|\bllms?\b|\bgenia\b|\brag\b|prompt engineering|large language"),
    C("Pandas / NumPy", IA, 1, r"\bpandas\b|\bnumpy\b"),
    C("Scikit-learn", IA, 0.8, r"scikit|sklearn"),
    C("A/B testing", IA, 1.3, r"\ba/?b[- ]?test|tests? a/b|experimentation"),
    C("Prévision", IA, 1, r"forecast(?:ing|s)?\b|series? temporelles?|time series|modeles? de prevision"),
    C("Segmentation", IA, 0.9, r"segmentations? (?:client|de |cli)|customer segmentation|clustering|scoring client"),
    C("MLflow / MLOps", IA, 0.8, r"\bmlflow\b|\bmlops\b"),
    C("Streamlit", IA, 0.7, r"streamlit"),
    # --- Web analytics ---
    C("Google Analytics", WEB, 1.3, r"google analytics|\bga4\b|piano analytics|at internet|matomo|adobe analytics"),
    C("Tag management", WEB, 0.8, r"google tag manager|\bgtm\b|plan de (?:marquage|taggage)|tracking plan"),
    C("Product analytics", WEB, 1, r"\bamplitude\b|\bmixpanel\b|contentsquare|product analytics|posthog"),
    # --- Méthode ---
    C("Agile / Scrum", METH, 0.8, r"\bagiles?\b|\bscrum\b|\bkanban\b"),
    C("Jira / Confluence", METH, 0.5, r"\bjira\b|\bconfluence\b|\bnotion\b(?= )"),
    C("Recueil du besoin", METH, 1.2, r"recueil(?:lir)? (?:du|des|de|le|les) besoins?|recue?illir .{0,25}besoins?|expression (?:de|des) besoins?|requirements? gathering|analyse (?:du|des|de) besoins?|cahiers? des charges|comprendre les besoins"),
    C("Gestion de projet", METH, 0.5, r"gestion de projets?|project management|pilotage de projets?|conduite de projets?"),
    C("RGPD", METH, 0.7, r"\brgpd\b|\bgdpr\b"),
    C("Automatisation", METH, 1.2, r"automatis(?:ation|er|ations)|\bautomat(?:e|ion|ing) (?:report|process|data|of|the)"),
    C("Formation des utilisateurs", METH, 0.5, r"form(?:er|ation) (?:des |les |aux |d')?utilisateurs|accompagn(?:er|ement) (?:des |les )?(?:utilisateurs|metiers)|acculturation|self-?service"),
    C("Documentation", METH, 0.3, r"\bdocument(?:er|ation)\b"),
    C("Anglais", METH, 0.8, r"anglais|\benglish\b"),
    # --- Outils métier ---
    C("Salesforce", METIER, 0.8, r"salesforce"),
    C("SAP", METIER, 0.9, exact=r"\bSAP\b(?! B[OI]\b)"),
    C("HubSpot", METIER, 0.5, r"hubspot"),
    C("Données RH", METIER, 0.8, r"donnees rh\b|people analytics|\bsirh\b|\bhris\b|absenteisme|turnover"),
    C("Données financières", METIER, 0.8, r"controle de gestion|donnees financieres|financial data|\bfp&a\b"),
]

PAR_NOM = {c.nom: c for c in REFERENTIEL}

# Savoir A implique savoir B (utilisé côté profil, jamais pour ajouter une ligne au CV).
IMPLIQUE: dict[str, tuple[str, ...]] = {
    "Power BI": ("Business Intelligence", "Data visualisation", "Tableaux de bord", "Reporting", "KPI"),
    "Tableau": ("Business Intelligence", "Data visualisation", "Tableaux de bord"),
    "DAX": ("Power BI",),
    "PostgreSQL": ("SQL",),
    "MySQL": ("SQL",),
    "Hive": ("SQL", "Hadoop"),
    "MongoDB": ("NoSQL",),
    "Redis": ("NoSQL",),
    "Airflow": ("Orchestration", "Pipelines de données", "ETL / ELT"),
    "Dagster": ("Orchestration", "Pipelines de données"),
    "Kafka": ("Streaming temps réel",),
    "Schéma en étoile": ("Modélisation de données", "Data Warehouse"),
    "FastAPI": ("API REST",),
    "Scikit-learn": ("Machine Learning",),
    "MLflow / MLOps": ("Machine Learning",),
}

_PLUS = re.compile(
    r"un (?:gros |vrai |reel )?plus\b|apprecie|souhaite|idealement|serait un atout|est un atout|nice[- ]to[- ]have|"
    r"bonus|preferred|would be a plus|is a plus|\ba plus\b|facultatif|optionnel|bienvenue",
    re.I,
)


@lru_cache(maxsize=1)
def _compile() -> list[tuple[Competence, re.Pattern | None, re.Pattern | None]]:
    return [
        (c, re.compile(c.motif, re.I) if c.motif else None, re.compile(c.exact) if c.exact else None)
        for c in REFERENTIEL
    ]


def extraire(texte: str) -> list[dict]:
    """Compétences citées dans un texte, avec leur poids dans l'offre.

    Le poids monte avec la répétition et baisse de moitié si l'offre dit « un plus ».
    """
    plat = sans_accents(texte)
    lignes_plus = [(m.start(), m.end()) for m in re.finditer(r"[^\n.;]+", plat) if _PLUS.search(m.group())]
    trouvees = []
    for comp, motif, exact in _compile():
        positions: list[tuple[int, int]] = []
        for regex in (motif, exact):
            if regex:
                positions += [m.span() for m in regex.finditer(plat)]
        if not positions:
            continue
        positions.sort()
        nb = len({d for d, _ in positions})
        souhaite = all(any(a <= d < b for a, b in lignes_plus) for d, _ in positions)
        poids = comp.poids * (1 + min(nb - 1, 3) * 0.15) * (0.5 if souhaite else 1)
        d, f = positions[0]
        trouvees.append(
            {
                "nom": comp.nom,
                "categorie": comp.categorie,
                "poids": round(poids, 2),
                "nb": nb,
                "souhaite": souhaite,
                "forme": texte[d:f].strip(" ,/&")[:40],
            }
        )
    trouvees.sort(key=lambda c: -c["poids"])
    return trouvees


def etendre(noms: dict[str, float]) -> dict[str, float]:
    """Ajoute les compétences impliquées (Power BI -> Reporting...), au même niveau."""
    resultat = dict(noms)
    a_voir = list(noms)
    while a_voir:
        nom = a_voir.pop()
        for implique in IMPLIQUE.get(nom, ()):
            if resultat.get(implique, 0) < resultat[nom]:
                resultat[implique] = resultat[nom]
                a_voir.append(implique)
    return resultat


def reconnaitre(libelle: str) -> list[str]:
    """Compétences du référentiel correspondant à un libellé libre du profil (ex. « Pandas »)."""
    direct = [c.nom for c in REFERENTIEL if c.nom.lower() == libelle.lower()]
    if direct:
        return direct
    if libelle.strip() == "R":
        return ["R"]
    return [t["nom"] for t in extraire(libelle)]
