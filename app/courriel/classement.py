"""Lecture d'un e-mail de recrutement : quelle réponse, et pour quelle candidature ?

La décision se prend phrase par phrase. Les phrases au conditionnel (« si votre profil
est retenu... », « sans réponse sous 3 semaines... ») ne comptent pas comme une réponse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from rapidfuzz import fuzz

from ..competences import sans_accents
from ..config import FUSEAU
from ..modeles import Candidature
from ..profil import cle

LIBELLES = {"accuse": "Accusé de réception", "refus": "Refus", "entretien": "Entretien proposé", "test": "Test à passer",
            "proposition": "Proposition d'embauche", "infos": "Renseignements demandés", "autre": "Autre"}
STATUTS = {"refus": "refusee", "entretien": "entretien", "test": "entretien", "proposition": "proposition"}

# (motif, force) : 2 = suffit à décider, 1 = indice
_MOTIFS: dict[str, list[tuple[str, int]]] = {
    "refus": [
        (r"(?:ne|n') ?(?:\w+ ){0,5}(?:pas|donner|donnerons) (?:\w+ ){0,3}(?:suite|retenir|retenu|retenue|poursuivre|selectionn\w+)", 2),
        (r"n'a (?:malheureusement )?pas (?:ete )?(?:retenue?|selectionnee?|pu etre retenue?)", 2),
        (r"pas (?:ete )?(?:retenue?s?|selectionnee?s?)\b", 2),
        (r"ne (?:correspond|correspondait|repond)\w* (?:malheureusement )?pas", 2),
        (r"(?:suite|reponse) (?:defavorable|negative)", 2),
        (r"(?:d'autres|autres) (?:candidat\w*|profils?)(?: \w+){0,6} (?:correspond\w*|adequation|proches?|experience|retenu\w*|avance\w*)", 2),
        (r"(?:poursuivre|avancer|continuer) (?:\w+ ){0,3}avec (?:d'autres|un autre|une autre)", 2),
        (r"poste (?:a (?:deja )?ete |est (?:desormais |deja )?|vient d'etre )(?:pourvu|ferme|annule|suspendu)", 2),
        (r"(?:sommes|avons) (?:au )?regret|regrettons de vous informer", 2),
        (r"(?:not|won't|n't) (?:be |to )?(?:\w+ ){0,2}(?:moving|move|proceed\w*|progress\w*|continu\w*|pursu\w*) (?:\w+ ){0,3}(?:forward|with|further|your)", 2),
        (r"(?:move|moving|proceed|proceeding|gone) (?:forward )?with (?:other|another|different) (?:candidates?|applicants?|profiles?)", 2),
        (r"(?:have |has )?not (?:been )?(?:selected|shortlisted|successful|retained)", 2),
        (r"(?:position|role) (?:has been|is|was) (?:already |now )?(?:filled|closed|cancel\w+)", 2),
        (r"(?:we|i) regret to inform|unable to offer you|not (?:the right|a) (?:match|fit)|pursue other (?:candidates|applicants)", 2),
        (r"\bmalheureusement\b|\bunfortunately\b", 1),
        (r"bonne (?:continuation|chance) dans (?:vos|votre|la suite)|best of luck|wish you (?:all the best|success|the best)|plein succes", 1),
        (r"conserver(?:ons)? (?:votre|ton) (?:cv|candidature|profil)|keep your (?:cv|resume|application|details) (?:on|in)", 1),
    ],
    "proposition": [
        (r"(?:plaisir|heureux|ravie?s?) de (?:vous|te) (?:proposer|offrir) (?:\w+ ){0,3}(?:poste|cdi|cdd|contrat|emploi)", 2),
        (r"(?:promesse|proposition|offre) d'embauche|lettre d'engagement", 2),
        (r"(?:pleased|delighted|happy|excited|thrilled) to (?:\w+ )?offer you|(?:formal|official) (?:job )?offer|offer letter", 2),
        (r"(?:candidature|profil) (?:a ete|est) (?:retenue?|acceptee?)(?! pour (?:un|la|le) (?:entretien|suite|prochaine))", 2),
        (r"signature (?:de votre|du) contrat|date d'(?:embauche|integration)", 1),
    ],
    "test": [
        (r"tests? (?:techniques?|en ligne|de (?:competences|logique|personnalite|connaissances)|sql|python|power bi)", 2),
        (r"cas pratique|etude de cas|exercice (?:technique|pratique|a (?:realiser|rendre|faire))|mise en situation", 2),
        (r"questionnaire (?:technique|en ligne|de (?:personnalite|preselection|motivation)|a (?:remplir|completer))", 2),
        (r"codingame|coderpad|hackerrank|testgorilla|testdome|codility|assessfirst|maki people|makipeople|coderbyte|codesignal", 2),
        (r"(?:technical|online|coding|skills?) (?:test|assessment|challenge|exercise)|take-?home|case study|home assignment", 2),
        (r"evaluation en ligne|entretien video differe|video differee", 2),
    ],
    "entretien": [
        (r"(?:invit\w+|convi\w+|propos\w+|planifi\w+|fix\w+|organis\w+|convenir|souhait\w+|aimer\w+|aurai\w*|serai\w*) (?:\S+ ){0,8}(?:entretien|echange|rencontr\w+|rendez-vous|visio\w*|appel|call)", 2),
        (r"(?:entretien|echange|appel|point) (?:\w+ ){0,2}(?:telephonique|visio\w*|teams|zoom|google meet|de \d+ ?min\w*|physique|en presentiel|rh\b)", 2),
        (r"(?:vos|votre|tes|ta|quelles sont vos) (?:prochaines )?(?:disponibilites?|creneaux?)", 2),
        (r"(?:choisir|reserver|selectionner|proposer|trouver) (?:\w+ ){0,3}creneaux?", 2),
        (r"calendly\.com|cal\.com/|doodle\.com|meetings\.hubspot|goodtime\.io|savvycal", 2),
        (r"vous rencontrer|te rencontrer|faire (?:votre|ta) connaissance|echanger (?:avec vous|ensemble|de vive voix)", 2),
        (r"(?:etes|seriez|es|serais)-(?:vous|tu) (?:disponible|libre)", 2),
        (r"(?:invite|like|love|schedule|arrange|set up|book) (?:\w+ ){0,6}(?:interview|call|chat|conversation|meeting)", 2),
        (r"(?:your|you) (?:\w+ ){0,2}(?:availability|availabilities|available (?:for|on|this|next))|(?:pick|choose|select) (?:\w+ ){0,3}(?:slot|time)", 2),
        (r"next (?:step|stage|round) (?:\w+ ){0,5}interview|speak with you|talk to you about", 2),
        (r"prochaine etape|suite du processus|retenu\w* (?:\w+ ){0,3}pour (?:un|la|le) (?:entretien|suite|prochaine)", 1),
    ],
    "infos": [
        (r"(?:merci de|veuillez|pourriez-vous|pouvez-vous|peux-tu) (?:bien vouloir )?(?:nous |me |m')?(?:\w+ )?(?:transmettre|communiquer|preciser|indiquer|confirmer|envoyer|fournir|faire parvenir|completer)", 2),
        (r"(?:pretentions|attentes) salariales|date de (?:disponibilite|debut)|duree de (?:votre )?preavis", 2),
        (r"(?:could|can) you (?:please )?(?:\w+ )?(?:confirm|provide|share|send|tell|clarify)|please (?:provide|send|share|complete|confirm)|salary expectations?|notice period", 2),
        (r"(?:document|piece|information)s? (?:manquante?s?|complementaires?|suivante?s?)|completer (?:votre|ton) (?:dossier|candidature|profil)", 2),
    ],
    "accuse": [
        (r"(?:avons|ai|a) bien (?:recu|enregistre|pris en compte)|bien (?:ete )?(?:recue?|enregistree?|transmise?|prise en compte)", 2),
        (r"accus\w+ (?:bonne )?(?:de )?reception|confirm\w+ (?:la )?(?:bonne )?reception", 2),
        (r"candidature (?:\w+ ){0,3}(?:en cours d'|sera (?:etudiee|examinee|traitee)|a ete (?:envoyee|transmise|recue|enregistree))", 2),
        (r"(?:etudier|examiner|analyser|lire)(?:ons)? (?:\w+ ){0,3}(?:votre|ta|avec) (?:\w+ )?(?:candidature|profil|dossier|attention)", 2),
        (r"merci (?:beaucoup |vivement )?(?:pour|de|d'avoir) (?:\w+ ){0,3}(?:candidature|postule|interet)", 1),
        (r"remerci\w+ (?:\w+ ){0,4}(?:candidature|interet|confiance)", 1),
        (r"(?:received|got) your application|application (?:has been |was )?(?:received|submitted|sent)|thank(?:s| you) for (?:applying|your (?:application|interest))", 2),
        (r"(?:will|going to) (?:\w+ )?(?:review|look (?:at|into)|get back to you|be in touch|contact you)", 1),
        (r"reviendrons? vers vous|recontacterons?|tiendrons? (?:au courant|informee?)", 1),
    ],
}
_PRIORITE = ["refus", "proposition", "test", "entretien", "infos", "accuse"]
_COMPILES = {c: [(re.compile(m), f) for m, f in liste] for c, liste in _MOTIFS.items()}

_CONDITION = re.compile(
    r"\b(?:si|s'il|au cas ou|dans le cas ou|en cas d[e']|lorsqu\w*|des lors qu\w*|a defaut|sans (?:reponse|retour|nouvelle\w*|contact|signe)|"
    r"en l'absence|passe ce delai|if|unless|in case|should (?:you|your|we|there)|whether|once we|when we)\b"
)
_ALERTE = re.compile(
    r"alertes? emploi|alertes? jobs?|job alerts?|nouvelles? offres? (?:d'emploi )?(?:correspond|pour vous|qui|de|disponible)|offres? (?:recommandees?|du jour|similaires)|"
    r"\d+ (?:nouvelles? offres?|new jobs?|offres?)|jobs? (?:you may|recommended|for you)|recommended jobs|newsletter|code de (?:verification|connexion)|verification code|mot de passe"
)
_EMPLOI = re.compile(r"candidatur|recrut|entretien|interview|application|applying|\bposte\b|\bposition\b|\bcv\b|resume|talent|embauche|hiring|opportunit|alternance|\bcdi\b")

DOMAINES_ATS = (
    "greenhouse.io", "greenhouse-mail.io", "lever.co", "ashbyhq.com", "smartrecruiters.com", "teamtailor-mail.com", "teamtailor.com", "welcomekit.co",
    "welcometothejungle.com", "workablemail.com", "workable.com", "recruitee.com", "flatchr.io", "taleez.com", "jobaffinity.fr", "talentview.io", "icims.com",
    "myworkday.com", "workday.com", "successfactors.com", "successfactors.eu", "avature.net", "beetween.com", "digitalrecruiters.com", "indeed.com",
    "indeedemail.com", "hellowork.com", "apec.fr", "linkedin.com", "jobteaser.com", "personio.de", "personio.com", "breezy.hr", "bamboohr.com", "softy.pro",
    "nicoka.com", "cegid.com", "talentsoft.com", "francetravail.fr", "francetravail.net", "pole-emploi.fr", "makipeople.com", "monster.fr", "cadremploi.fr",
)
DOMAINES_PERSO = ("gmail.com", "googlemail.com", "outlook.com", "outlook.fr", "hotmail.com", "hotmail.fr", "yahoo.fr", "yahoo.com", "icloud.com",
                  "orange.fr", "free.fr", "sfr.fr", "laposte.net", "protonmail.com", "proton.me", "live.fr", "wanadoo.fr")


@dataclass
class Lecture:
    categorie: str = "autre"
    confiance: int = 0
    indices: list[str] = field(default_factory=list)


def texte_utile(corps: str) -> str:
    """Retire le message cité (« Le 12 mars, X a écrit : ») et les lignes en >."""
    lignes = []
    for ligne in corps.replace("\r", "").split("\n"):
        plate = sans_accents(ligne).lower().strip()
        if re.match(r"^(?:le .{4,120} a ecrit ?:|on .{4,120} wrote:|-{2,} ?(?:message d'origine|original message|forwarded message)|de ?: .+@|from: .+@)", plate):
            break
        if plate.startswith(">"):
            continue
        lignes.append(ligne)
    return "\n".join(lignes).strip()


def _phrases(texte: str) -> list[tuple[str, str]]:
    texte = re.sub(r"(?<=[a-zà-ÿ,;])\n(?=[a-zà-ÿ])", " ", texte)  # lignes coupées par la messagerie
    brutes = [p.strip() for p in re.split(r"(?<=[.!?])\s+|\n+", texte) if p.strip()]
    return [(p, re.sub(r"\s+", " ", sans_accents(p).lower())) for p in brutes]


def classer(sujet: str, corps: str) -> Lecture:
    """Catégorie de la réponse, confiance (0-100) et passages qui la justifient."""
    points: dict[str, int] = {}
    preuves: dict[str, list[str]] = {}
    phrases = _phrases(texte_utile(corps))
    lignes = [(sujet, re.sub(r"\s+", " ", sans_accents(sujet).lower()), True)] + [(b, p, False) for b, p in phrases]
    for brute, plate, est_sujet in lignes:
        conditionnel = bool(_CONDITION.search(plate))
        for categorie, motifs in _COMPILES.items():
            if conditionnel and categorie != "accuse":
                # « Si besoin, voici mes disponibilités » : on garde seulement les questions directes.
                if not (categorie in ("entretien", "infos") and plate.endswith("?")):
                    continue
            force = max((f for m, f in motifs if m.search(plate)), default=0)
            if force:
                if est_sujet:
                    force = min(force, 1) if categorie != "refus" else force
                points[categorie] = points.get(categorie, 0) + force
                preuves.setdefault(categorie, []).append(brute[:180])
    for categorie in _PRIORITE:
        p = points.get(categorie, 0)
        fort = p >= 2
        if not fort:
            continue
        # Une phrase de politesse type refus dans un mail d'entretien ne doit pas l'emporter.
        concurrents = [points.get(c, 0) for c in _PRIORITE if c != categorie and c != "accuse"]
        confiance = min(97, 78 + 6 * p) - (12 if max(concurrents, default=0) >= 2 else 0)
        return Lecture(categorie, confiance, preuves[categorie][:3])
    if points.get("refus"):
        return Lecture("refus", 55, preuves["refus"][:3])
    if points.get("accuse"):
        return Lecture("accuse", 65, preuves["accuse"][:3])
    if points.get("entretien"):
        return Lecture("entretien", 50, preuves["entretien"][:3])
    return Lecture()


_MOIS = {m: i for i, noms in enumerate((
    "janvier|janv|january|jan", "fevrier|fevr|fev|february|feb", "mars|march|mar", "avril|avr|april|apr", "mai|may", "juin|june|jun", "juillet|juil|july|jul",
    "aout|august|aug", "septembre|september|sept|sep", "octobre|october|oct", "novembre|november|nov", "decembre|december|dec"), 1) for m in noms.split("|")}
_NOM_MOIS = "|".join(sorted(_MOIS, key=len, reverse=True))
_SEMAINE = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_WEEK = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
_DATES = [re.compile(m) for m in (
    rf"\b(?P<j>\d{{1,2}})(?:er|st|nd|rd|th)?(?: of)? (?P<m>{_NOM_MOIS})\b\.?(?: (?P<a>20\d\d)\b)?",
    rf"\b(?P<m>{_NOM_MOIS})\.? (?P<j>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (?P<a>20\d\d)\b)?",
    r"\b(?P<j>\d{1,2})/(?P<m>\d{1,2})(?:/(?P<a>(?:20)?\d\d))?\b(?! ?%)",
)]
_HEURE = re.compile(r"\b(?P<h>[01]?\d|2[0-3]) ?(?:(?:h|heures?)\b ?(?P<n>[0-5]\d)?|h(?P<n2>[0-5]\d)|:(?P<n3>[0-5]\d)(?: ?(?P<ap3>am|pm))?|(?P<ap>am|pm))\b")
_VISIO = re.compile(r"https?://[^\s<>\"')]*(?:teams\.(?:microsoft|live)|zoom\.us|meet\.google|webex|whereby)[^\s<>\"')]*", re.I)


def _heure(texte: str) -> tuple[int, int] | None:
    """Première heure de bureau du passage. « 2 heures d'entretien » n'en est pas une."""
    for m in _HEURE.finditer(texte):
        h, minutes, moitie = int(m["h"]), int(m["n"] or m["n2"] or m["n3"] or 0), m["ap"] or m["ap3"]
        h += 12 if moitie == "pm" and h < 12 else 0
        if 7 <= h <= 21:
            return h, minutes
    return None


def rendez_vous(sujet: str, corps: str, recu_le: datetime) -> dict | None:
    """Rendez-vous proposé dans un message : date, durée, format, lien de visio. À relire avant de l'enregistrer."""
    brut = texte_utile(corps)
    plat = re.sub(r"\s+", " ", sans_accents(f"{sujet} . {brut}").lower())
    recu = recu_le.replace(tzinfo=UTC).astimezone(FUSEAU)
    trouves: list[tuple[datetime, bool]] = []

    def garder(jour: date, debut: int, fin: int) -> None:
        if not recu.date() <= jour <= recu.date() + timedelta(days=120):
            return
        h = _heure(plat[fin:fin + 45]) or _heure(plat[max(0, debut - 22):debut])
        moment = datetime(jour.year, jour.month, jour.day, *(h or (10, 0)), tzinfo=FUSEAU)
        if moment > recu:
            trouves.append((moment, h is not None))

    for motif in _DATES:
        for m in motif.finditer(plat):
            mois = _MOIS.get(m["m"]) or (int(m["m"]) if m["m"].isdigit() else 0)
            annee = int(m["a"]) % 100 + 2000 if m["a"] else recu.year
            for a in ([annee] if m["a"] else [annee, annee + 1]):
                try:
                    garder(date(a, mois, int(m["j"])), m.start(), m.end())
                except ValueError:
                    continue
    if not trouves:
        for noms in (_SEMAINE, _WEEK):
            for m in re.finditer(rf"\b({'|'.join(noms)})\b", plat):
                if _heure(plat[m.end():m.end() + 45]):  # un jour seul ne suffit pas : « du lundi au vendredi »
                    garder(recu.date() + timedelta(days=(noms.index(m[1]) - recu.weekday() - 1) % 7 + 1), m.start(), m.end())
        for m in re.finditer(r"\b(?:demain|tomorrow)\b", plat):
            if _heure(plat[m.end():m.end() + 45]):
                garder(recu.date() + timedelta(days=1), m.start(), m.end())
    if not trouves:
        return None
    moment, sure = min(trouves, key=lambda x: (not x[1], x[0]))
    duree = re.search(r"\b(\d{2,3}) ?(?:min|mn|minutes)\b", plat)
    lien = _VISIO.search(brut)
    if lien or re.search(r"\b(?:visio\w*|teams|zoom|google meet|video)\b", plat):
        genre = "visio"
    elif re.search(r"\b(?:nos (?:locaux|bureaux)|sur place|sur site|on-?site|our offices?)\b", plat):
        genre = "sur_place"
    else:
        genre = "telephone" if re.search(r"\b(?:telephon\w*|appel\w*|phone|call)\b", plat) else "visio"
    return {"debut": moment.astimezone(UTC).replace(tzinfo=None), "heure_sure": sure, "type": genre, "lieu": lien[0].rstrip(".,;") if lien else "",
            "duree_min": int(duree[1]) if duree and 10 <= int(duree[1]) <= 240 else 45}


def est_alerte(sujet: str, corps: str = "") -> bool:
    """Lettre d'information ou alerte emploi : à ignorer."""
    return bool(_ALERTE.search(sans_accents(f"{sujet}\n{corps[:300]}").lower()))


def parle_emploi(texte: str) -> bool:
    return bool(_EMPLOI.search(sans_accents(texte).lower()))


def domaine(adresse: str) -> str:
    return adresse.rsplit("@", 1)[-1].lower().strip("> ")


def _dans(domaine_: str, liste: tuple[str, ...]) -> bool:
    return any(domaine_ == d or domaine_.endswith("." + d) for d in liste)


def vient_d_un_ats(adresse: str) -> bool:
    return _dans(domaine(adresse), DOMAINES_ATS)


# ------------------------------------------------------------ rattachement


@dataclass
class Rapprochement:
    candidature_id: int | None = None
    points: int = 0
    raisons: list[str] = field(default_factory=list)
    autres: list[int] = field(default_factory=list)


def _noms_entreprise(nom: str) -> list[str]:
    simple = re.sub(r"\b(?:sas|sa|sarl|group|groupe|france|inc|ltd|technology|technologies|partners)\b", "", cle(nom)).strip()
    return [n for n in dict.fromkeys((cle(nom), simple)) if len(n) >= 3]


def rapprocher(de_nom: str, de_adresse: str, sujet: str, corps: str, quand: datetime, references: list[str],
               candidatures: list[Candidature], envoyes: dict[str, int]) -> Rapprochement:
    """Retrouve la candidature visée. `envoyes` : Message-ID de nos e-mails -> candidature."""
    for ref in references:
        if ref in envoyes:
            return Rapprochement(envoyes[ref], 100, ["Réponse à ton e-mail"])
    dom = domaine(de_adresse)
    racine = cle(dom.rsplit(".", 1)[0]).replace(" ", "")
    propre = not _dans(dom, DOMAINES_ATS) and not _dans(dom, DOMAINES_PERSO)
    entete, contenu = f" {cle(f'{de_nom} {sujet}')} ", texte_utile(corps)
    notes: list[tuple[int, int, list[str]]] = []
    for c in candidatures:
        debut = c.envoyee_le or c.creee_le
        if debut and quand < debut - timedelta(days=1):
            continue
        points, raisons = 0, []
        if c.email_contact and c.email_contact.lower() == de_adresse.lower():
            points += 60
            raisons.append("Adresse du contact")
        if any(k.email and k.email.lower() == de_adresse.lower() for k in c.contacts):
            points += 60
            raisons.append("Contact enregistré")
        noms = _noms_entreprise(c.entreprise)
        if propre and any(n.replace(" ", "") in racine for n in noms):
            points += 50
            raisons.append(f"Domaine {dom}")
        if any(f" {n} " in entete for n in noms):
            points += 42
            raisons.append("Entreprise citée dans l'en-tête")
        elif re.search(rf"\b{re.escape(c.entreprise)}\b", contenu):  # casse exacte : « Alan », pas « alan »
            points += 28
            raisons.append("Entreprise citée dans le message")
        poste = cle(re.sub(r"\(.*?\)", "", c.poste))
        if points and len(poste) > 6 and fuzz.partial_ratio(poste, f"{entete} {cle(contenu[:1500])}") >= 92:
            points += 25
            raisons.append("Intitulé du poste")
        if points:
            notes.append((points, c.id, raisons))
    if not notes:
        return Rapprochement()
    notes.sort(key=lambda n: (-n[0], -n[1]))
    points, ident, raisons = notes[0]
    proches = [i for p, i, _ in notes[1:] if points - p < 15]
    if points < 40 or proches:
        return Rapprochement(None, points, raisons, [ident, *proches][:4])
    return Rapprochement(ident, min(points, 99), raisons)
