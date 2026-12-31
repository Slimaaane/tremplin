"""Alertes emploi reçues par mail : LinkedIn, Indeed, HelloWork, Apec, France Travail…

Tremplin ne consulte pas ces sites. Ce sont eux qui t'écrivent, parce que tu leur as demandé, et on
lit seulement ce que le message contient : l'intitulé, l'entreprise, la ville et le lien.

La mise en page de ces messages change souvent. Plutôt que de suivre chaque site, on cherche les
intitulés de métiers de la data, puis on lit les quelques lignes qui les suivent."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import timedelta
from hashlib import sha256
from typing import Any
from urllib.parse import parse_qs, quote_plus, urlparse

from bs4 import BeautifulSoup, NavigableString, Tag
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import analyse, collecte, notifs, profil, reglages
from ..competences import sans_accents
from ..config import maintenant
from ..modeles import Offre
from ..offres import conditions_criteres
from ..sources.base import OffreBrute

SITES = {
    "linkedin.com": "LinkedIn", "indeed.com": "Indeed", "indeedemail.com": "Indeed", "hellowork.com": "HelloWork", "apec.fr": "Apec",
    "welcometothejungle.com": "Welcome to the Jungle", "welcomekit.co": "Welcome to the Jungle", "cadremploi.fr": "Cadremploi",
    "francetravail.fr": "France Travail", "francetravail.net": "France Travail", "pole-emploi.fr": "France Travail", "pole-emploi.net": "France Travail",
    "jobteaser.com": "JobTeaser", "glassdoor.com": "Glassdoor", "monster.fr": "Monster", "meteojob.com": "Meteojob", "talent.com": "Talent.com",
    "jobijoba.com": "Jobijoba", "jooble.org": "Jooble", "adzuna.fr": "Adzuna", "free-work.com": "Free-Work", "efinancialcareers.fr": "eFinancialCareers",
}
FRAICHEUR = 21  # une alerte plus vieille que trois semaines annonce surtout des postes pourvus

# Lien vers une annonce -> identifiant stable et adresse propre. Les paramètres d'origine sont
# laissés de côté : ils servent au suivi, et certains te reconnaissent.
_LIENS = [
    ("linkedin", r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d{6,})", "https://www.linkedin.com/jobs/view/{0}/"),
    ("indeed", r"indeed\.[a-z.]{2,6}/[^#]*[?&]jk=([0-9a-f]{12,20})\b", "https://fr.indeed.com/viewjob?jk={0}"),
    ("hellowork", r"hellowork\.com/(?:[^?#]*/)?emplois?/(\d{5,})", "https://www.hellowork.com/fr-fr/emplois/{0}.html"),
    ("apec", r"apec\.fr/[^?#]*detail-offre/(\w{6,})", "https://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/{0}"),
    ("wttj", r"welcometothejungle\.com/(?:\w\w/)?companies/([\w-]+)/jobs/([\w-]+)", "https://www.welcometothejungle.com/fr/companies/{0}/jobs/{1}"),
    ("france_travail", r"(?:francetravail|pole-emploi)\.fr/offres/recherche/detail/(\w{5,9})\b", "https://candidat.francetravail.fr/offres/recherche/detail/{0}"),
]
_LIENS = [(nom, re.compile(motif, re.I), forme) for nom, motif, forme in _LIENS]
_CLES = {"LinkedIn": "linkedin", "Indeed": "indeed", "HelloWork": "hellowork", "Apec": "apec", "Welcome to the Jungle": "wttj", "France Travail": "france_travail"}
NOMS = {cle: nom for nom, cle in _CLES.items()}

_EXPEDITEUR = re.compile(r"alert|jobs?[-_.]?(?:listing|match|noreply)|offres?|emplois?|recommand|suggest", re.I)
_SUIVI = re.compile(r"candidature|\bapplication|postule|entretien|interview|recruteu|recruiter", re.I)
# Une ligne qui parle de la recherche, et non d'un poste.
_ENTETE = re.compile(
    r"^\W*\d+\s?\+?\s|alerte|\boffres?\b|correspond|recherche|nouveaux postes|autres postes|\b(?:new|more|similar) jobs?\b|\bjobs? (?:in|for|near|alert)|"
    r"emplois? (?:a|dans|pour|en) |salaire moyen|newsletter|\bse desabonner|unsubscribe|[?!]$")
# Boutons, badges et mentions autour d'une annonce.
_BRUIT = re.compile(
    r"^\W*(?:voir|view|postuler|apply|easy apply|candidature simplifiee|en savoir plus|consulter|decouvrir|enregistrer|sauvegarder|save|masquer|not interested|pas interesse|partager|share|"
    r"nouveau\b|nouvelle\b|new\b|promu|promoted|sponsoris|a la une|urgent|il y a|publiee? |posted|aujourd|hier\b|just now|a l'instant|\d+\s?(?:jours?|heures?|days?|hours?|h|j|min)\b|"
    r"actively|recrut\w* activement|recrutement actif|en cours de recrutement|be an early|early applicant|soyez|sois |parmi les premiers|reponse rapide|"
    r"\d+\s?(?:relations?|connections?|anciens?|alumni|candidats?|candidatures?|applicants?|ecole)|match|score|note |avis|[\d,.]+\s?(?:/\s?5|★)|\[?image|logo|radar|https?:|\W*$)")
_CONTRAT = re.compile(r"^\W*(?:cdi|cdd|stage|alternance|interim|freelance|independant|temps plein|temps partiel|full[- ]time|part[- ]time|permanent)\b")
_SALAIRE = re.compile(r"\d[\d\s.,]*\s?(?:k|€|eur)", re.I)
_ETIQUETTE = re.compile(r"^(?:entreprise|soci[ée]t[ée]|employeur|lieu|localisation|contrat|type de contrat|salaire|r[ée]mun[ée]ration|company|location|salary)\s*:\s*", re.I)
_BLOCS = {"p", "div", "li", "ul", "ol", "tr", "td", "th", "table", "tbody", "thead", "h1", "h2", "h3", "h4", "h5", "h6", "br", "hr", "section", "article", "header", "footer", "center"}


@dataclass
class Ligne:
    texte: str
    lien: str | None = None


@dataclass
class Annonce:
    titre: str
    lien: str
    cle: str  # site d'origine
    ref: str
    entreprise: str = ""
    lieu: str = ""
    contrat: str = ""
    salaire: str = ""
    teletravail: str | None = None
    extrait: list[str] = field(default_factory=list)


def site(adresse: str) -> str | None:
    """Nom du site d'emploi qui écrit, None si l'adresse n'est pas celle d'un site d'emploi."""
    domaine = adresse.rsplit("@", 1)[-1].lower().strip("> ")
    return next((nom for d, nom in SITES.items() if domaine == d or domaine.endswith("." + d)), None)


def identifier(url: str | None, profondeur: int = 0) -> tuple[str, str, str] | None:
    """Lien d'une annonce -> (site, identifiant, adresse propre). Suit l'adresse cachée dans un lien de redirection, sans la visiter."""
    if not url or profondeur > 3:
        return None
    for nom, motif, forme in _LIENS:
        if m := motif.search(url):
            return nom, "/".join(m.groups()), forme.format(*m.groups())
    try:
        valeurs = [v for vs in parse_qs(urlparse(url).query).values() for v in vs]
    except ValueError:
        return None
    return next((x for v in valeurs if re.match(r"https?:", v, re.I) and (x := identifier(v, profondeur + 1))), None)


# ----------------------------------------------------------------- lecture


def _net(texte: str) -> str:
    return re.sub(r"[\s\u00a0\u034f\u200b-\u200f\u2060\ufeff\u00ad]+", " ", texte).strip(" \t*_|")


def _lignes_html(page: str) -> list[Ligne]:
    """Le message ligne à ligne, chacune avec le lien qu'elle porte."""
    soupe = BeautifulSoup(page, "html.parser")
    for x in soupe(["style", "script", "head", "title", "template"]):
        x.decompose()
    for x in soupe.find_all(style=re.compile(r"display:\s*none", re.I)):
        if not x.decomposed:
            x.decompose()
    sortie: list[Ligne] = []
    mots: list[str] = []
    liens: list[str] = []

    def vider() -> None:
        if texte := _net("".join(mots)):
            sortie.append(Ligne(texte, liens[0] if liens else None))
        mots.clear()
        liens.clear()

    def lire(noeud: Tag, href: str | None) -> None:
        for e in noeud.children:
            if type(e) is NavigableString:  # ni commentaire, ni balise conditionnelle d'Outlook
                mots.append(str(e))
                if href and e.strip():
                    liens.append(href)
            elif isinstance(e, Tag):
                bloc = e.name in _BLOCS
                if bloc:
                    vider()
                lire(e, e.get("href") or href if e.name == "a" else href)
                if bloc:
                    vider()

    try:
        lire(soupe, None)
    except RecursionError:
        return []
    vider()
    return sortie


def _lignes_texte(corps: str) -> list[Ligne]:
    sortie = []
    for brut in corps.splitlines():
        url = re.search(r"https?://[^\s<>\")]+", brut)
        texte = _net(re.sub(r"[<(\[]?https?://[^\s<>\")]+[>)\]]?", " ", brut))
        if texte or url:
            sortie.append(Ligne(texte, url.group() if url else None))
    return sortie


def _plat(texte: str) -> str:
    return sans_accents(texte).lower().replace("’", "'")


def _intitule(texte: str) -> bool:
    """Un intitulé de métier data, pas une phrase qui en parle."""
    return 6 <= len(texte) <= 120 and texte[-1] not in ".…:;" and analyse.famille(texte) is not None and not _ENTETE.search(_plat(texte))


def _est_lieu(texte: str) -> bool:
    if len(texte) > 90:
        return False
    z = analyse.lieu(texte)
    return bool(z["ville"] or z["region"] or z["departement"] or z["pays"])


def _lieu_sur(texte: str) -> bool:
    """« Paris (75) », « Lyon, Auvergne-Rhône-Alpes, France » : une ville, à coup sûr. « Orange » peut être l'entreprise."""
    return bool(re.search(r"\(\d{2,3}\)|\b\d{5}\b|,|\bfrance\b", _plat(texte))) and _est_lieu(texte)


def _morceaux(texte: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"\s+[·•∙|–—]\s+", texte) if p.strip()]
    if len(parts) == 1:  # « Sopra Steria - I2S » est un nom, « Alten - Paris (75) » en contient deux
        tirets = [p.strip() for p in re.split(r"\s+-\s+", texte) if p.strip()]
        if len(tirets) > 1 and any(_est_lieu(p) for p in tirets[1:]):
            parts = tirets
    return parts or [texte]


def _completer(a: Annonce, lignes: list[Ligne]) -> None:
    """Entreprise, ville, contrat et salaire dans les lignes qui suivent l'intitulé."""
    recrute = re.match(r"(.{2,60}?)\s+recrute\s+(?:un[·.(]e\)?|une?\b)?\s*(.{4,90})$", a.titre)
    chez = re.match(r"(.{4,90}?)\s+(?:chez|at)\s+(.{2,60})$", a.titre)
    if recrute and analyse.famille(recrute[2]):
        a.titre, a.entreprise = recrute[2], recrute[1]
    elif chez and analyse.famille(chez[1]):
        a.titre, a.entreprise = chez[1], chez[2]
    for ligne in lignes:
        texte = _ETIQUETTE.sub("", ligne.texte)
        if not texte or _BRUIT.match(_plat(texte)) or texte == a.titre:
            continue
        if len(texte) > 110:
            a.extrait.append(texte)
            continue
        a.teletravail = a.teletravail or analyse.teletravail(texte)
        if re.search(r"\b(?:remote|a distance)\b", _plat(texte)):
            a.teletravail = a.teletravail or "total"
        for i, p in enumerate(_morceaux(re.sub(r"\((?:hybride?|sur site|on-?site|a distance|à distance|remote)\)", "", texte, flags=re.I))):
            p = re.sub(r"^t[ée]l[ée]travail(?: partiel| total)?\s+(?:à|a|in)\s+", "", p, flags=re.I)  # « Télétravail partiel à Montrouge (92) »
            plat = _plat(p)
            if _BRUIT.match(plat) or re.fullmatch(r"\W*(?:hybride?|sur site|on-?site|a distance|remote|teletravail\b.{0,25})\W*", plat) or re.fullmatch(r"\W*\d{2,3}\W*", p):
                continue
            if _CONTRAT.match(plat):
                a.contrat = a.contrat or re.split(r"\s+-\s+", p)[0]
            elif _SALAIRE.search(p):
                a.salaire = a.salaire or p
            elif not a.lieu and (_lieu_sur(p) or ((a.entreprise or i) and _est_lieu(p))):
                a.lieu = p
            elif not a.entreprise:
                a.entreprise = re.sub(r"\s+\d[.,]\d(?:\s?(?:★|/\s?5))?$", "", p)  # note des salariés, collée au nom
            else:
                a.extrait.append(p)


def annonces(page: str, corps: str = "", sure: bool = False, origine: str = "") -> list[Annonce]:
    """Annonces de métiers data contenues dans un message.

    `sure` : le message est bien une alerte. Un lien opaque (redirection de l'expéditeur) suffit alors ;
    sinon on n'accepte que les liens reconnus, pour ne pas confondre une offre et le poste d'un contact."""
    for lignes in (_lignes_html(page) if page else [], _lignes_texte(corps)):
        trouvees = _annonces(lignes, sure, origine)
        if trouvees:
            return trouvees
    return []


def _annonces(lignes: list[Ligne], sure: bool, origine: str) -> list[Annonce]:
    debuts: list[int] = []
    for i, x in enumerate(lignes):
        avant = lignes[debuts[-1]].lien if debuts else None
        meme = x.lien and avant and (x.lien == avant or (identifier(x.lien) or x.lien) == (identifier(avant) or avant))
        if _intitule(x.texte) and not meme:  # même lien : c'est encore la même annonce, son résumé par exemple
            debuts.append(i)
    sortie: dict[tuple[str, str], Annonce] = {}
    for n, i in enumerate(debuts):
        fin = min(debuts[n + 1] if n + 1 < len(debuts) else len(lignes), i + 10)
        fenetre = lignes[i + 1:fin]
        connu = identifier(lignes[i].lien) or next((x for y in fenetre if (x := identifier(y.lien))), None)
        # Fin de l'annonce : son bouton, ou le premier lien vers une autre annonce (son logo précède son titre).
        for j, y in enumerate(fenetre):
            autre = identifier(y.lien)
            if connu and autre and autre[:2] != connu[:2]:
                fenetre = fenetre[:j]
                break
        opaque = None
        if not connu and sure:
            boutons = [y.lien for y in fenetre if y.lien and re.match(r"\W*(?:voir|view|postuler|apply|consulter|decouvrir|en savoir)", _plat(y.texte))]
            opaque = next((x for x in [lignes[i].lien, *boutons] if x and x.lower().startswith("http")), None)
        if not connu and not opaque:
            continue
        a = Annonce(lignes[i].texte, connu[2] if connu else opaque, connu[0] if connu else origine, connu[1] if connu else "")
        _completer(a, fenetre)
        if not a.ref:
            a.ref = sha256(_plat(f"{a.titre}|{a.entreprise}|{a.lieu}").encode()).hexdigest()[:24]
        if (a.cle, a.ref) not in sortie:
            sortie[a.cle, a.ref] = a
    return list(sortie.values())


# ----------------------------------------------------------- enregistrement


def est_probable(de_nom: str, de_adresse: str) -> bool:
    """L'expéditeur est celui des alertes du site, pas celui des messages privés ou des confirmations."""
    return bool(_EXPEDITEUR.search(de_adresse.split("@")[0]) or _EXPEDITEUR.search(_plat(de_nom)))


def parle_candidature(sujet: str) -> bool:
    """« Votre candidature a été envoyée » : le message suit une candidature, il n'annonce pas d'offre."""
    return bool(_SUIVI.search(_plat(sujet)))


def ranger(s: Session, m: Any, sure: bool) -> list[int]:
    """Ajoute aux offres celles d'un message -> identifiants des nouvelles, hors doublons."""
    if m.quand < maintenant() - timedelta(days=FRAICHEUR):
        return []
    recherche, niveaux = reglages.lire(s, "recherche"), profil.lire(s).niveaux()
    neuves = []
    for a in annonces(m.page, m.corps, sure, _CLES.get(m.site, m.site)):
        source = f"alerte:{a.cle}"[:40]
        deja = s.scalar(select(Offre).where(Offre.source == source, Offre.ref_externe == a.ref))
        if deja:  # tu l'as peut-être complétée : on note seulement qu'elle est toujours proposée
            deja.revue_le, deja.active = maintenant(), True
            continue
        offre, neuve = collecte.enregistrer(s, OffreBrute(
            source=source, ref=a.ref, titre=a.titre, entreprise=a.entreprise, url=a.lien, description="\n".join(a.extrait), lieux=[a.lieu] if a.lieu else [],
            contrat=a.contrat, teletravail=a.teletravail, salaire_texte=a.salaire or None, publiee_le=m.quand), recherche, niveaux)
        if offre is not None and neuve and offre.doublon_de is None:
            neuves.append(offre.id)
    return neuves


def prevenir(s: Session, neuves: list[int]) -> None:
    """Un seul mot pour tout le relevé, et seulement pour ce qui entre dans tes critères."""
    if not neuves:
        return
    offres = s.scalars(select(Offre).where(Offre.id.in_(neuves), *conditions_criteres(reglages.lire(s, "recherche"))).order_by(Offre.score.desc())).all()
    if len(offres) == 1:
        o = offres[0]
        notifs.creer(s, "offre", f"{analyse.titre_propre(o.titre)}{f' chez {o.entreprise}' if o.entreprise else ''}", f"Reçue par une alerte {nom(o.source)}.", f"/offres/{o.id}", cle=f"offre:{o.id}")
    elif offres:
        tete = ", ".join(f"{analyse.titre_propre(o.titre)}{f' ({o.entreprise})' if o.entreprise else ''}" for o in offres[:3])
        notifs.creer(s, "offre", f"{len(offres)} offres reçues par tes alertes", tete, "/offres?etat=nouvelles&tri=ajout", cle=f"alertes:{offres[0].id}")


def nom(source: str) -> str:
    cle = source.split(":", 1)[-1]
    return NOMS.get(cle, cle)


def retrouver(s: Session, url: str) -> Offre | None:
    """L'offre reçue par alerte qui correspond à cette page, pour la compléter au lieu d'en créer une autre."""
    x = identifier(url)
    return s.scalar(select(Offre).where(Offre.source == f"alerte:{x[0]}", Offre.ref_externe == x[1])) if x else None


def recherches(mots: list[str]) -> list[dict[str, Any]]:
    """Pages où créer une alerte. Elles s'ouvrent à ton clic, dans ton navigateur."""
    formes = [
        ("LinkedIn", "https://www.linkedin.com/jobs/search/?keywords={0}&location=%C3%8Ele-de-France%2C%20France", "Active l'alerte au-dessus des résultats, puis choisis l'envoi par e-mail."),
        ("Indeed", "https://fr.indeed.com/jobs?q={0}&l=%C3%8Ele-de-France", "Connecte-toi, puis active l'alerte proposée avec les résultats."),
        ("HelloWork", "https://www.hellowork.com/fr-fr/emploi/recherche.html?k={0}&l=%C3%8Ele-de-France", "Crée l'alerte depuis la page des résultats."),
        ("Apec", "https://www.apec.fr/candidat/recherche-emploi.html/emploi?motsCles={0}", "Ajoute l'Île-de-France, puis crée l'alerte depuis les résultats."),
        ("France Travail", "https://candidat.francetravail.fr/offres/recherche?motsCles={0}&lieux=11R", "Connecte-toi, puis abonne-toi à la recherche."),
    ]
    return [{"site": nom_, "aide": aide, "liens": [{"nom": m, "url": forme.format(quote_plus(m))} for m in mots]} for nom_, forme, aide in formes]
