"""Lecture d'une offre : contrat, expérience, salaire, télétravail, langue, famille de métier, lieu."""

from __future__ import annotations

import html
import json
import math
import re
from functools import lru_cache

import nh3
from bs4 import BeautifulSoup

from . import config
from .competences import sans_accents

BALISES = {"p", "br", "ul", "ol", "li", "strong", "b", "em", "i", "h2", "h3", "h4", "a", "div", "span", "hr"}


def nettoyer_html(brut: str) -> tuple[str, str]:
    """HTML d'une offre -> (HTML sûr, texte brut). Une offre vient d'internet : on ne lui fait pas confiance."""
    if not brut:
        return "", ""
    if "&lt;" in brut and "<" not in brut:
        brut = html.unescape(brut)
    if not re.search(r"<[a-zA-Z/][^>]*>", brut):  # texte simple
        paragraphes = [p.strip() for p in re.split(r"\n\s*\n", brut) if p.strip()]
        brut = "".join(f"<p>{html.escape(p).replace(chr(10), '<br>')}</p>" for p in paragraphes)
    brut = re.sub(r"<(/?)h[156]\b", r"<\1h3", brut, flags=re.I)
    sur = nh3.clean(
        brut,
        tags=BALISES,
        attributes={"a": {"href"}},
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
    )
    sur = re.sub(r"<(p|div|span|h[234]|li)>(\s|&nbsp;|<br>)*</\1>", "", sur)
    soupe = BeautifulSoup(sur, "html.parser")
    for br in soupe.find_all("br"):
        br.replace_with("\n")
    for bloc in soupe.find_all(["p", "li", "h2", "h3", "h4", "div", "ul", "ol"]):
        bloc.append("\n")
    texte = soupe.get_text()
    texte = re.sub(r"[ \t\u00a0\u202f]+", " ", texte)
    texte = re.sub(r" ?\n ?", "\n", texte)
    return sur.strip(), re.sub(r"\n{3,}", "\n\n", texte).strip()


# --------------------------------------------------------------------- langue

_FR = set("le la les des une est vous nous avec pour dans sur votre notre et du au aux en qui que ce cette".split())
_EN = set("the and you we with for our your are will this that have from in of to on as is be".split())


def langue(texte: str, titre: str = "") -> str:
    if re.search(r"\b(?:responsable|charg[ée]e?|ing[ée]nieure?|d[ée]veloppeu(?:r|se)|stage|alternance|donn[ée]es)\b", titre, re.I):
        return "fr"  # un intitulé français sous une présentation en anglais : on écrit en français
    mots = re.findall(r"[a-zà-ÿ]+", texte.lower())[:600]
    return "en" if sum(m in _EN for m in mots) > sum(m in _FR for m in mots) else "fr"


# -------------------------------------------------------------------- contrat


def contrat(titre: str, texte: str = "", indice: str = "") -> str | None:
    """Type de contrat. Le titre prime, puis le champ de la source, puis le texte."""
    regles = [
        ("Alternance", r"alternan|apprenti|apprentice|contrat pro\b|professionnalisation"),
        ("Stage", r"\bstages?\b|stagiaire|\bintern(?:ship)?s?\b|trainee|fin d'etudes"),
        ("Freelance", r"freelance|independant|contractor|portage salarial"),
        ("CDD", r"\bcdd\b|fixed[- ]term|temporary|contractuel|duree determinee|remplacement"),
        ("CDI", r"\bcdi\b|permanent|duree indeterminee|titulaire|\bindefinido\b"),
    ]
    for source in (titre, indice):
        plat = sans_accents(source or "").lower()
        for nom, motif in regles:
            if re.search(motif, plat):
                return nom
    plat = sans_accents(texte).lower()
    for nom, motif in (("CDI", r"\bcdi\b|contrat a duree indeterminee|permanent contract"),
                       ("Stage", r"stage de (?:\d|fin)|convention de stage|internship"),
                       ("Alternance", r"en alternance|contrat d'apprentissage"),
                       ("CDD", r"\bcdd\b|fixed[- ]term contract")):
        if re.search(motif, plat):
            return nom
    if re.search(r"full[- ]?time|fulltime|temps plein", sans_accents(indice or "").lower()):
        return "CDI"
    return None


# ----------------------------------------------------------------- expérience


def experience(texte: str) -> float | None:
    """Années d'expérience minimum demandées, si l'offre le dit."""
    t = sans_accents(texte).lower().replace("\n", " ")
    t = re.sub(r"\b(une?|deux|trois|quatre|cinq|six|sept|huit|dix|two|three|four|five)\b",
               lambda m: str({"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
                              "huit": 8, "dix": 10, "two": 2, "three": 3, "four": 4, "five": 5}[m.group()]), t)
    if re.search(r"debutants? accept|sans experience|jeunes? diplomes?|entry[- ]level|new grad", t):
        borne = 0.0
    elif re.search(r"premiere experience|first experience", t):
        borne = 0.5
    else:
        borne = None
    candidats: list[float] = []
    an = r"(?:ans?|annees?|years?|yrs?)"
    motifs = [
        rf"(\d{{1,2}})\s?(?:a|-|to|et|and)\s?\d{{1,2}}\+?\s?{an}(?:\s|')[^.]{{0,45}}experience",
        rf"(\d{{1,2}})\s?\+?\s?{an}(?:\s|')[^.]{{0,45}}experience",
        rf"experience[^.0-9]{{0,60}}(\d{{1,2}})\s?(?:a|-|to|et)\s?\d{{1,2}}\s?{an}",
        rf"experience[^.0-9]{{0,60}}(\d{{1,2}})\s?\+?\s?{an}",
        rf"(?:minimum|au moins|at least|min\.?)\s(?:de )?(\d{{1,2}})\s?{an}",
    ]
    for motif in motifs:
        for m in re.finditer(motif, t):
            n = float(m.group(1))
            avant = t[max(0, m.start() - 45): m.start()]
            # « 20 ans d'expérience » de l'entreprise, ou « Bac+5 » : ce n'est pas une exigence.
            if n <= 15 and not re.search(r"\b(?:nos|notre|our|forte?s? de|depuis|groupe|cabinet|societe|company)\b[^.]{0,40}$|bac ?\+? ?$", avant):
                candidats.append(n)
    if candidats:
        return min(candidats)
    return borne


_JEUNES = re.compile(
    r"jeunes? diplome\S*|debutants? (?:\w+ )?accept\S*|premier emploi|graduate program\w*|new ?grad\w*|(?:recent|fresh) graduate\w*|(?:fraichement|recemment|nouvellement) diplome\S*|"
    r"juniors? accept\S*|profil junior\b|sorti\S* (?:d'|de l')ecole|(?:stages?|alternances?) (?:compris\S*|inclus\S*|accept\S*)|"
    r"premiere experience[^.]{0,60}(?:stage|alternance|apprentissage)|\b0 (?:a|-) [123] ans|entry[- ]level|early[- ]career")


def jeunes_diplomes(titre: str, texte: str) -> str | None:
    """Le passage qui ouvre l'offre aux jeunes diplômés, cité tel quel. Le temps d'alternance compté comme de l'expérience en fait partie."""
    clair = re.sub(r"\s+", " ", f"{titre}. {texte}")
    plat = sans_accents(clair).lower()
    for m in _JEUNES.finditer(plat):
        avant = plat[max(0, m.start() - 40):m.start()]
        if re.search(r"\b(?:not|pas|no|former|accompagn\w+|encadr\w+|mentor\w*|coach\w*)\b[^.]*$", avant):
            continue  # « this is not an entry-level position », « encadrer des jeunes diplômés »
        gauche = max(0, *(i + 2 for x in (". ", "! ", "? ") if (i := clair.rfind(x, 0, m.start())) >= 0), 0)
        if m.start() - gauche > 70:
            gauche = clair.index(" ", m.start() - 70) + 1
        droite = min((i for x in (". ", "! ", "? ") if (i := clair.find(x, m.end())) >= 0), default=len(clair))
        coupe = droite - m.end() > 80
        if coupe:
            droite = clair.rindex(" ", m.end() - 1, m.end() + 80)
        return clair[gauche:droite].strip(" .,;:-") + ("…" if coupe else "")
    return None


def niveau(titre: str, xp: float | None) -> str | None:
    t = sans_accents(titre).lower()
    if re.search(r"\b(head|director|directeur|directrice|vp|chief|principal|partner)\b", t):
        return "direction"
    if re.search(r"\b(senior|sr|lead|staff|expert|confirmee?|experimente|manager|responsable|architecte?)\b", t):
        return "confirme" if re.search(r"\bconfirme", t) and "senior" not in t else "senior"
    if re.search(r"\b(junior|jr|debutant|graduate|entry)\b", t):
        return "junior"
    if xp is None:
        return None
    return "junior" if xp <= 2 else "confirme" if xp < 5 else "senior"


# -------------------------------------------------------------------- salaire


def salaire(texte: str) -> tuple[int | None, int | None, str | None]:
    """Fourchette annuelle brute, en euros. On ignore les montants mensuels ou journaliers ambigus."""
    t = sans_accents(texte).replace("\u20ac", "€")
    nombre = r"(\d{2,3}(?:[ .,]\d{3})?|\d{2,3}(?:[.,]\d)?)"
    motifs = [
        rf"€\s?{nombre}\s?(k|K)?\s?(?:-|a|to|et|–)\s?€?\s?{nombre}\s?(k|K)?",
        rf"{nombre}\s?(k|K)?\s?€?\s?(?:-|a|to|et|–|/)\s?{nombre}\s?(k|K)?\s?(?:€|eur|euros)",
        rf"{nombre}\s?(k|K)\s?€?\s?(?:-|a|to|et|–|/)\s?{nombre}\s?(k|K)\b",
    ]

    def valeur(brut: str, k: str | None, autre_k: str | None) -> float:
        v = brut.replace(" ", "")
        if re.fullmatch(r"\d{2,3}[.,]\d{3}", v):
            return float(re.sub(r"[.,]", "", v))
        n = float(v.replace(",", "."))
        return n * 1000 if (k or autre_k or n < 200) else n

    for motif in motifs:
        for m in re.finditer(motif, t):
            a, ka, b, kb = m.groups()
            bas, haut = valeur(a, ka, kb), valeur(b, kb, ka)
            if 18_000 <= bas <= haut <= 200_000:
                return int(bas), int(haut), m.group().strip()
    m = re.search(rf"(?:salaire|remuneration|package|salary)[^.\n]{{0,60}}?{nombre}\s?(k|K)?\s?€", t, re.I)
    if m:
        v = valeur(m.group(1), m.group(2), None)
        if 18_000 <= v <= 200_000:
            return int(v), None, m.group().strip()[-40:]
    return None, None, None


# ---------------------------------------------------------------- télétravail


def teletravail(texte: str, indice: str | None = None, adresse: bool = False) -> str | None:
    """`adresse` : l'offre donne une ville précise. Beaucoup d'entreprises cochent « remote »
    pour deux jours par semaine ; dans ce cas on n'annonce du télétravail total que si le texte le dit."""
    t = sans_accents(texte).lower()
    total = re.search(r"100\s?% (?:remote|teletravail|a distance)|full[- ]remote|fully remote|teletravail (?:total|complet)|remote[- ]first", t)
    if indice:
        i = sans_accents(str(indice)).lower()
        if "hybrid" in i:
            return "hybride"
        if "total" in i:
            return "total"
        if "remote" in i:
            return "total" if total or not adresse else "hybride"
        if "site" in i or "office" in i:
            return "sur_site"
    if total:
        return "total"
    if re.search(r"hybrid|\d\s?(?:a \d\s?)?jours? (?:de |par semaine (?:de |en )?|/ ?semaine (?:de )?)?(?:tele-?travail|tt\b|remote)|"
                 r"tele-?travail|remote (?:policy|work|days)|days? (?:of )?(?:remote|from home)|work from home", t):
        if re.search(r"pas de tele-?travail|no remote|teletravail non", t):
            return "sur_site"
        return "hybride"
    return None


# ------------------------------------------------------------------ intitulé

_INCLUSIF = re.compile(r"(?<=\w)(?:[.·•](?:e|se|euse|trice|rice|ve|ne|le|fe)(?:[.·•]?s)?\b|\((?:e|se|euse|trice|rice|ve|ne|le|fe)\))|(?<=[a-zé])/(?:e|se|euse|trice|rice|ve|ne)\b", re.I)

_POSTES = [
    (r"business analyst\w*\W*(?:en |de la )?(?:data|bi|donnees)\b|\b(?:data|bi) business analyst", "Business Analyst Data", "Data Business Analyst"),
    (r"analytics engineer|ingenieur\w* analytics", "Analytics Engineer", "Analytics Engineer"),
    (r"data analyst|analyste?s? (?:de )?(?:data|donnees)\b", "Data Analyst", "Data Analyst"),
    (r"\bbi analyst|analyste?s? (?:bi|decisionnel|power ?bi)\b", "Analyste BI", "BI Analyst"),
    (r"developpeu\w*\W.{0,12}power ?bi|power ?bi develop", "Développeur Power BI", "Power BI Developer"),
    (r"developpeu\w*\W.{0,12}(?:\bbi\b|decisionnel)|\bbi develop", "Développeur BI", "BI Developer"),
    (r"ingenieur\w*\W.{0,12}(?:\bbi\b|decisionnel)", "Ingénieur BI", "BI Engineer"),
    (r"\bbi engineer", "BI Engineer", "BI Engineer"),
    (r"consultant\w*\W.{0,30}power ?bi|power ?bi consultant", "Consultant Power BI", "Power BI Consultant"),
    (r"consultant\w*\W.{0,24}(?:\bbi\b|decisionnel|business intelligence)|\bbi consultant", "Consultant BI", "BI Consultant"),
    (r"data engineer|ingenieur\w* (?:de )?(?:data|donnees)\b", "Data Engineer", "Data Engineer"),
    (r"data scientist", "Data Scientist", "Data Scientist"),
    (r"consultant\w*\W.*\bdata\b|\bdata\b.*\bconsultant", "Consultant Data", "Data Consultant"),
    (r"business analyst|analyste metier", "Business Analyst", "Business Analyst"),
]


def titre_propre(titre: str) -> str:
    """« Data Analyst (F/H/X) - CDI » -> « Data Analyst »."""
    t = re.sub(r"[\(\[]\s*(?:(?:nb|[hfmwxdn])\s*[/.|-]\s*)+(?:nb|[hfmwxdn])\s*[\)\]]", "", titre, flags=re.I)
    t = re.sub(r"\b[hfmw]\s?/\s?[hfmw](?:\s?/\s?(?:nb|[xdn]))?\b", "", t, flags=re.I)
    t = re.sub(r"\((?:all genders?|tous? genres?|he/she/they)\)", "", t, flags=re.I)
    t = re.sub(r"\(\s*(?:cdi|cdd|stage|alternance|permanent)\b[^()]*\)", "", t, flags=re.I)  # « (CDI - Bordeaux) »
    t = re.sub(r"\s*[-–|,]\s*(?:cdi|cdd|stage|full[- ]time|temps plein|permanent)\b.*$", "", t, flags=re.I)
    t = re.sub(r"\s*[-–|,]\s*\d+\s*(?:à\s*\d+\s*)?ans?\b.*$", "", t, flags=re.I)  # « , 3 ans d'expérience minimum »
    if t.count("(") > t.count(")"):  # parenthèse coupée en route : « (CDI »
        t = t[:t.rindex("(")]
    return re.sub(r"\s+,", ",", re.sub(r"\s{2,}", " ", t)).strip(" -–|,") or titre.strip()


def sans_inclusif(titre: str) -> str:
    """« Consultant.e confirmé·e » -> « Consultant confirmé », pour écrire à la première personne."""
    return _INCLUSIF.sub("", titre)


_CONTRAT_DEVANT = re.compile(r"^(?:\W*(?:stage|alternance|apprentissage|cdi|cdd|freelance)\b(?: de fin d.[ée]tudes?)?(?: 20\d\d)?\W+(?=\w))+", re.I)
_VILLES_DERRIERE = r"paris(?: \d+| la d[ée]fense)?|idf|[îi]le[- ]de[- ]france|lyon|nantes|lille|bordeaux|toulouse|marseille|aix[- ]en[- ]provence|rennes|strasbourg|montpellier|nice|grenoble"
_LIEU_DERRIERE = re.compile(rf"\s*(?:[-–—|,(]\s*(?:{_VILLES_DERRIERE}|france|remote)|\s(?:{_VILLES_DERRIERE}))\s*(?:\(\d\d\))?\s*\)?\s*$", re.I)
_CAPITALES = {"DATA", "ANALYST", "ANALYSTE", "ANALYTICS", "BUSINESS", "CONSULTANT", "ENGINEER", "INGENIEUR", "INGÉNIEUR", "DEVELOPPEUR", "DÉVELOPPEUR", "SENIOR", "JUNIOR", "LOOKER", "MANAGER"}


def intitule(titre: str) -> str:
    """Le poste tel qu'il s'écrit dans une phrase : sans genre, contrat, ville, crochets ni capitales criardes."""
    propre = sans_inclusif(titre_propre(titre))
    court = re.sub(r"\s*\[[^\]]*\]", "", _CONTRAT_DEVANT.sub("", propre))
    court = re.sub(r"\s*\([^)]*$", "", _LIEU_DERRIERE.sub("", court)).strip(" -–—|,")  # « (Remote - France) » perd sa ville, puis sa parenthèse ouverte
    court = " ".join(m.capitalize() if m in _CAPITALES else m for m in court.split())
    return court if len(court.split()) > 1 or famille(court) else propre


def de(nom: str) -> str:
    """« de Veepee », mais « d'Alma »."""
    return f"d'{nom}" if sans_accents(nom[:1]).lower() in set("aeiou") else f"de {nom}"


def poste_vise(titre: str, langue: str = "fr") -> str | None:
    """Intitulé court et courant repris de l'annonce, sans niveau ni secteur. None s'il n'est pas reconnu."""
    t = sans_accents(sans_inclusif(titre)).lower()
    return next((fr if langue == "fr" else en for motif, fr, en in _POSTES if re.search(motif, t)), None)


# --------------------------------------------------------------------- métier

FAMILLES: dict[str, str] = {
    "data_analyst": "Data analyst",
    "bi": "BI / décisionnel",
    "analytics_engineer": "Analytics engineer",
    "business_analyst": "Business analyst",
    "data_engineer": "Data engineer",
    "data_scientist": "Data scientist",
    "gouvernance": "Data management",
    "projet_data": "Projet / produit data",
    "autre_data": "Autre métier data",
}

_DATA = r"\b(?:data|bi|donnees|analytics|decisionnel\w*|business intelligence|power ?bi|ia|ai)\b"
_FAMILLES_MOTIFS = [
    ("projet_data", rf"^\W*(?:chef\w* de projets?|cheffe|directeur\w* de projets?|project (?:manager|leader|owner)|(?:\w+ ){{0,3}}product (?:owner|manager)|"
                    rf"pmo|scrum master|proxy po|delivery manager|po)\b.{{0,60}}{_DATA}|{_DATA}.{{0,25}}\b(?:product (?:owner|manager)|chef\w* de projets?)"),
    ("analytics_engineer", r"analytics engineer|ingenieure? analytics"),
    ("data_scientist", r"data scien(?:tist|ce)|machine learning|\bml\b|\bai (?:engineer|builder|research)|ingenieure?\W{0,4}(?:\w{1,2}\W{1,2})?ia\b|deep learning|"
                       r"research scientist|applied scientist|ia generative|\bgenai\b|\bllm\b"),
    ("data_engineer", r"data engineer|ingenieure?\W{0,4}(?:\w{1,2}\W{1,2})?(?:de )?(?:data|donnees|big data)|data ?ops|data platform|"
                      r"developpeu(?:r|se)\S* (?:data|etl|talend|big data)|etl developer|database|bases? de donnees|\bdba\b|integrat\w+ (?:de )?donnees"),
    ("bi", r"business intelligence|\bbi\b|decisionnel|power ?bi|tableau software|qlik|data ?vi[sz]|msbi|business objects|looker|"
           r"reporting (?:analyst|specialist|manager)|(?:analyste?|charge\S*(?: de| du)?|consultante?|specialiste) reporting"),
    ("gouvernance", r"data (?:steward|manager|owner|governance|quality|management|architect)|gouvernance|architecte? (?:\w+ ){0,2}(?:data|donnees)|"
                    r"gestionnaire de donnees|responsable (?:de la )?donnees"),
    ("data_analyst", r"data[ -]?analy|analy[st]\w*[ -](?:de |of )?(?:data|donnees)|analyst\w* .{0,25}\bdata\b|\bdata\b.{0,25}analyst|"
                     r"product analyst|web analyst|marketing analyst|growth analyst|pricing analyst|digital analyst|"
                     r"charge\S* d'etudes? (?:statisti|data|marketing|donnees|quanti)|statisticien|data ?miner|"
                     r"analytics (?:manager|consultant|specialist|expert)|charge\S* d'analyses?|consultante? (?:en )?analytics"),
    ("business_analyst", r"business analyst|analyste (?:metier|fonctionnel|d'affaires)|operations analyst|ops analyst|financ\w+.{0,15}analyst"),
]
_HORS_SUJET = re.compile(
    r"data ?cent(?:er|re)|data protection|\bdpo\b|commercial|account (?:executive|manager)|\bsales (?:manager|exec)|avant-?vente|"
    r"candidature spontanee|spontaneous|open application|talent (?:pool|community)|site reliability|\bsre\b|devops|security engineer|"
    r"data cloud|recruit|talent acquisition|juriste|electric|saisie de donnees|data entry|chauffeur|business developer")


def famille(titre: str, competences: list[dict] | None = None) -> str | None:
    """Famille de métier d'après le titre, None si l'offre n'a rien à voir avec la data.

    « Consultant data » ne dit pas grand-chose : on regarde alors les outils demandés.
    """
    t = sans_accents(titre).lower()
    if _HORS_SUJET.search(t):
        return None
    for cle, motif in _FAMILLES_MOTIFS:
        if re.search(motif, t):
            return cle
    if not re.search(r"\bdata\b|donnees|\banalytics\b", t):
        return None
    if competences:
        poids = {"bi": 0.0, "data_engineer": 0.0, "data_scientist": 0.0}
        categories = {"BI & visualisation": "bi", "Web analytics": "bi", "Data engineering": "data_engineer", "Cloud": "data_engineer",
                      "Statistiques & IA": "data_scientist"}
        for c in competences:
            if c["categorie"] in categories:
                poids[categories[c["categorie"]]] += c["poids"]
        tete, second = sorted(poids.values(), reverse=True)[:2]
        if tete >= 4 and tete > 1.25 * second:
            return max(poids, key=poids.get)
    return "autre_data"


# ----------------------------------------------------------------------- lieu


@lru_cache(maxsize=1)
def _communes() -> tuple[dict[str, tuple], dict[str, str]]:
    brut = json.loads((config.SEED / "communes.json").read_text(encoding="utf-8"))
    index: dict[str, tuple] = {}
    for nom, dep, reg, lat, lon, pop in brut["communes"]:  # triées par population : la plus grande gagne
        cle = _cle_ville(nom)
        index.setdefault(cle, (nom, dep, reg, lat, lon, pop))
    alias = {"la defense": "Puteaux", "paris la defense": "Puteaux", "saint ouen": "Saint-Ouen-sur-Seine",
             "evry": "Évry-Courcouronnes", "boulogne": "Boulogne-Billancourt", "levallois": "Levallois-Perret",
             "issy": "Issy-les-Moulineaux", "neuilly": "Neuilly-sur-Seine", "velizy": "Vélizy-Villacoublay",
             "roissy": "Roissy-en-France", "sophia antipolis": "Valbonne", "la plaine saint denis": "Saint-Denis",
             "greater paris": "Paris", "paris area": "Paris", "aix": "Aix-en-Provence", "lille metropole": "Lille"}
    for a, vraie in alias.items():
        if _cle_ville(vraie) in index:
            index.setdefault(a, index[_cle_ville(vraie)])
    return index, brut["regions"]


def _cle_ville(nom: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", sans_accents(nom).lower().replace("œ", "oe")).strip()


REGIONS_ALIAS = {
    "11": ("ile de france", "idf", "region parisienne", "paris region"), "84": ("auvergne rhone alpes",),
    "32": ("hauts de france",), "44": ("grand est",), "75": ("nouvelle aquitaine",), "76": ("occitanie",),
    "93": ("provence alpes cote d azur", "paca"), "52": ("pays de la loire",), "53": ("bretagne",),
    "28": ("normandie",), "27": ("bourgogne franche comte",), "24": ("centre val de loire",),
}


# Pays et grandes villes hors de France rencontrés dans les offres.
_ETRANGER = {
    "US": "etats unis|united states|usa|us|u s|new york|san francisco|boston|chicago|austin|seattle|los angeles|denver|atlanta|miami|toronto us",
    "GB": "royaume uni|united kingdom|uk|england|london|londres|manchester|edinburgh", "DE": "allemagne|germany|deutschland|berlin|munich|munchen|hamburg|frankfurt|cologne|koln|dusseldorf|stuttgart",
    "ES": "espagne|spain|espana|madrid|barcelona|barcelone|valencia|malaga", "IT": "italie|italy|milan|milano|rome|roma|turin",
    "PT": "portugal|lisbon|lisbonne|lisboa|porto", "NL": "pays bas|netherlands|amsterdam|rotterdam|utrecht", "BE": "belgique|belgium|bruxelles|brussels|antwerp|anvers|gand",
    "CH": "suisse|switzerland|geneve|geneva|zurich|lausanne", "LU": "luxembourg", "IE": "irlande|ireland|dublin", "PL": "pologne|poland|warsaw|varsovie|krakow|cracovie|wroclaw",
    "RO": "roumanie|romania|bucharest|bucarest", "CZ": "czech|tchequie|prague", "AT": "autriche|austria|vienna|vienne autriche", "SE": "suede|sweden|stockholm",
    "DK": "danemark|denmark|copenhagen|copenhague", "FI": "finlande|finland|helsinki", "NO": "norvege|norway|oslo", "GR": "grece|greece|athens|athenes",
    "CA": "canada|montreal|toronto|vancouver|quebec", "BR": "bresil|brazil|sao paulo", "MX": "mexique|mexico", "AR": "argentine|argentina|buenos aires", "CO": "colombie|colombia|bogota",
    "MA": "maroc|morocco|casablanca|rabat|tanger|fes", "TN": "tunisie|tunisia|tunis", "DZ": "algerie|algeria|alger", "SN": "senegal|dakar", "CI": "cote d ivoire|abidjan", "ZA": "south africa|cape town|johannesburg",
    "LB": "liban|lebanon|beirut|beyrouth", "AE": "emirats|united arab emirates|dubai|abu dhabi", "SA": "saudi arabia|arabie saoudite|riyadh|riyad", "IL": "israel|tel aviv", "TR": "turquie|turkey|istanbul",
    "IN": "inde|india|bangalore|bengaluru|mumbai|pune|hyderabad|delhi|gurgaon", "SG": "singapour|singapore", "JP": "japon|japan|tokyo", "CN": "chine|china|shanghai|beijing|shenzhen", "HK": "hong kong",
    "KR": "coree|korea|seoul", "AU": "australie|australia|sydney|melbourne", "MY": "malaisie|malaysia|kuala lumpur", "TH": "thailande|thailand|bangkok", "VN": "vietnam|ho chi minh|hanoi", "PH": "philippines|manila",
    "HU": "hongrie|hungary|budapest", "BG": "bulgarie|bulgaria|sofia", "RS": "serbie|serbia|belgrade", "UA": "ukraine|kyiv", "EE": "estonie|estonia|tallinn", "LT": "lituanie|lithuania|vilnius", "MU": "maurice|mauritius",
    "LV": "lettonie|latvia|riga", "SK": "slovaquie|slovakia|bratislava", "SI": "slovenie|slovenia|ljubljana", "HR": "croatie|croatia|zagreb", "MK": "macedoine|macedonia|skopje", "AL": "albanie|albania|tirana",
    "BA": "bosnie|bosnia|sarajevo", "MD": "moldavie|moldova|chisinau", "AM": "armenie|armenia|yerevan", "CY": "chypre|cyprus|nicosia|limassol", "MT": "malte|malta", "IS": "islande|iceland|reykjavik",
    "EG": "egypte|egypt|cairo", "NG": "nigeria|lagos", "KE": "kenya|nairobi", "CM": "cameroun|cameroon|douala", "ID": "indonesie|indonesia|jakarta", "NZ": "nouvelle zelande|new zealand|auckland",
    "CL": "chili|chile|santiago", "PE": "perou|peru", "PK": "pakistan|karachi|lahore", "BD": "bangladesh|dhaka", "LK": "sri lanka|colombo", "TW": "taiwan|taipei", "QA": "qatar|doha", "JO": "jordanie|jordan|amman",
}


_LIAISONS = {"du", "de", "des", "d", "en", "sur", "sous", "les", "lez", "aux"}


@lru_cache(maxsize=1)
def _etranger() -> re.Pattern:
    return re.compile("|".join(rf"(?P<{code}>\b(?:{noms})\b)" for code, noms in _ETRANGER.items()))


@lru_cache(maxsize=1)
def _petites_communes() -> dict[str, tuple]:
    """Toutes les autres communes de France. Leurs noms sont souvent des mots courants : seulement un nom entier compte."""
    index: dict[str, tuple] = {}
    for ligne in (config.SEED / "petites_communes.txt").read_text(encoding="utf-8").splitlines():
        nom, dep, reg, lat, lon = ligne.split("|")
        index.setdefault(_cle_ville(nom), (nom, dep, reg, float(lat), float(lon), 0))
    return index


_PAS_UNE_VILLE = {"centre", "nord", "sud", "est", "ouest", "remote", "europe", "france", "siege", "region", "ville", "bureau", "lieu", "site", "hybrid", "hybride", "office", "home"}


def _petite_commune(cle: str) -> tuple | None:
    if len(cle) < 4 or cle in _PAS_UNE_VILLE:
        return None
    index = _petites_communes()
    return next((index[k] for k in (cle, f"le {cle}", f"la {cle}", f"les {cle}", f"l {cle}") if k in index), None)


def _commune(cle: str) -> tuple | None:
    """Commune exacte. Un tout petit village cède la place à la ville connue du même début (Marcq -> Marcq-en-Barœul)."""
    index, _ = _communes()
    exacte = index.get(cle)
    if exacte and exacte[5] < 5000 and len(cle) > 3:
        grandes = [v for k, v in index.items() if k.startswith(cle + " ") and v[5] > 10 * exacte[5]]
        if grandes:
            return max(grandes, key=lambda v: v[5])
    return exacte


def commune(nom: str) -> tuple | None:
    """Commune de France par son nom exact, grande ou petite."""
    cle = _cle_ville(nom or "")
    return _communes()[0].get(cle) or _petites_communes().get(cle)


def lieu_gps(lat: float, lon: float) -> dict:
    """Commune probable d'un point, en secours : la plus proche, à l'avantage des grandes, plus étendues (79 % de justes sur 150 points vérifiés)."""
    index, _ = _communes()
    v = min(index.values(), key=lambda c: ((c[3] - lat) ** 2 + ((c[4] - lon) * 0.7) ** 2) / max(c[5], 1) ** 0.4)
    return {"ville": v[0], "departement": v[1], "region": v[2], "pays": "FR", "lat": v[3], "lon": v[4]}


def lieu(texte: str, pays: str | None = None, champ: bool = True) -> dict:
    """Reconnaît une ville française dans un lieu écrit librement (« 9th arrondissement of Paris, 75009 »).

    champ=False pour un titre ou une ligne d'annonce : « Sales » et « Luxe » y sont des mots, pas des communes."""
    resultat = {"ville": None, "departement": None, "region": None, "pays": pays.upper()[:2] if pays else None,
                "lat": None, "lon": None}
    if not texte:
        return resultat
    index, _ = _communes()
    plat = _cle_ville(texte)
    trouve = None
    for morceau in re.split(r"[,;/|()–]|\s-\s", texte):  # d'abord les morceaux exacts
        cle = re.sub(r"\b(cedex|\d+|arrondissement|er|e|eme|ville de)\b", " ", _cle_ville(morceau))
        cle = re.sub(r"\s+", " ", cle).strip()
        if resultat["pays"] != "FR" and _etranger().fullmatch(cle):
            continue  # « US » n'est pas la commune d'Us, dans le Val-d'Oise
        trouve = _commune(cle) if cle in index else _petite_commune(cle) if champ else None
        if trouve:
            break
    if not trouve:
        mots = plat.split()
        for taille in range(min(5, len(mots)), 0, -1):
            for i in range(len(mots) - taille + 1):
                cle = " ".join(mots[i:i + taille])
                if cle in index and (taille > 1 or index[cle][5] > 40_000):
                    suite = mots[i + taille:i + taille + 2]
                    if len(suite) == 2 and suite[0] in _LIAISONS and index[cle][5] < 100_000:
                        continue  # « Le Bourget du Lac » n'est pas « Le Bourget »
                    trouve = index[cle]
                    break
            if trouve:
                break
    cp = re.search(r"\b((?:0[1-9]|[1-8]\d|9[0-5])\d{3})\b", texte) or re.search(r"\((\d{2})\)|^(\d{2}) - ", texte)
    if trouve:
        resultat.update(ville=trouve[0], departement=trouve[1], region=trouve[2], lat=trouve[3], lon=trouve[4])
    elif cp:
        dep = next(g for g in cp.groups() if g)[:2]
        ville = next((v for v in index.values() if v[1] == dep), None)
        if ville:
            resultat.update(departement=dep, region=ville[2])
    else:
        for code, noms in REGIONS_ALIAS.items():
            if any(re.search(rf"\b{n}\b", plat) for n in noms):
                resultat["region"] = code
    ailleurs = _etranger().search(plat) if resultat["pays"] is None and not re.search(r"\bfrance\b", plat) else None
    if ailleurs and not (trouve and _cle_ville(trouve[0]) not in ailleurs.group()):
        resultat["pays"] = ailleurs.lastgroup
    if resultat["region"] and (resultat["pays"] in (None, "FR")):
        resultat["pays"] = "FR"
    elif resultat["pays"] is None and re.search(r"\bfrance\b", plat):
        resultat["pays"] = "FR"
    elif resultat["pays"] not in (None, "FR"):
        resultat.update(ville=None, departement=None, region=None, lat=None, lon=None)
    return resultat


def _km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a1, o1, a2, o2 = map(math.radians, (lat1, lon1, lat2, lon2))
    h = math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((o2 - o1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def situer(texte: str, lat: float, lon: float) -> dict:
    """Annonce avec un point GPS : la ville vient du texte, la distance vient du point."""
    z = lieu(texte, "FR")
    if not z["ville"] or _km(z["lat"], z["lon"], lat, lon) > 25:  # « Bureau de Lyon », ou deux communes du même nom
        z = lieu_gps(lat, lon)
    return {**z, "lat": lat, "lon": lon}


def distance_km(lat: float | None, lon: float | None, domicile: str) -> int | None:
    maison = commune(domicile)
    if lat is None or lon is None or not maison:
        return None
    return round(_km(maison[3], maison[4], lat, lon))


def email_contact(texte: str) -> str | None:
    """Première adresse de contact plausible (on écarte RGPD, support, no-reply...)."""
    for m in re.finditer(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texte):
        a = m.group().rstrip(".").lower()
        if not re.search(r"(?:privacy|rgpd|gdpr|dpo|dataprotection|no-?reply|support|accommodat|accessib|legal|"
                         r"example|sentry|handicap)", a):
            return a
    return None
