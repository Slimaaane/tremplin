"""Lettres et messages : rédigés à partir du profil et de l'offre, sans formule creuse."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from .. import config
from ..analyse import de, famille, intitule
from ..modeles import Candidature, Offre
from ..profil import Point, Profil
from . import latex
from .adaptation import MOIS, SOCLE, Options, Plan, contacts, dire_disponibilite, dire_outil, poids_offre

# Savoir-faire formulés pour une phrase. Ce qui n'y figure pas est un outil, cité tel quel.
_NOMS_FR = {
    "Tableaux de bord": "les tableaux de bord", "KPI": "le suivi d'indicateurs", "Qualité des données": "la qualité des données",
    "Modélisation de données": "la modélisation de données", "Schéma en étoile": "le modèle en étoile", "Pipelines de données": "les pipelines de données",
    "ETL / ELT": "les flux ETL", "Data visualisation": "la data visualisation", "Statistiques": "les statistiques", "API REST": "les API REST",
    "Automatisation": "l'automatisation", "Data Warehouse": "l'entrepôt de données", "Data Lake": "le data lake", "Machine Learning": "le machine learning",
    "Deep Learning": "le deep learning", "NLP": "le NLP", "IA générative / LLM": "l'IA générative", "Orchestration": "l'orchestration",
    "Streaming temps réel": "le temps réel", "Prévision": "la prévision", "Segmentation": "la segmentation", "A/B testing": "les tests A/B",
    "NoSQL": "les bases NoSQL", "CI/CD": "l'intégration continue", "MLflow / MLOps": "le MLOps", "Données RH": "les données RH",
    "Données financières": "les données financières", "Reporting": "le reporting", "Business Intelligence": "la BI",
}
_NOMS_EN = {
    "Tableaux de bord": "dashboards", "KPI": "KPI tracking", "Qualité des données": "data quality", "Modélisation de données": "data modelling",
    "Schéma en étoile": "star schemas", "Pipelines de données": "data pipelines", "ETL / ELT": "ETL", "Data visualisation": "data visualisation",
    "Statistiques": "statistics", "API REST": "REST APIs", "Automatisation": "automation", "Data Warehouse": "data warehousing", "Data Lake": "data lakes",
    "Machine Learning": "machine learning", "Deep Learning": "deep learning", "NLP": "NLP", "IA générative / LLM": "generative AI", "Orchestration": "orchestration",
    "Streaming temps réel": "real-time streaming", "Prévision": "forecasting", "Segmentation": "segmentation", "A/B testing": "A/B testing",
    "NoSQL": "NoSQL databases", "CI/CD": "CI/CD", "MLflow / MLOps": "MLOps", "Données RH": "HR data", "Données financières": "financial data",
    "Reporting": "reporting", "Business Intelligence": "BI",
}
_VAGUES = ("Reporting", "Business Intelligence")  # déjà dit par Power BI et les tableaux de bord

def aujourd_hui(langue: str, ville: str) -> str:
    d = datetime.now(config.FUSEAU)
    lieu = ville.split("(")[0].strip()
    if langue == "en":
        return f"{lieu}, {MOIS['en'][d.month - 1]} {d.day}, {d.year}"
    return f"{lieu}, le {'1er' if d.day == 1 else d.day} {MOIS['fr'][d.month - 1]} {d.year}"


_METIER = re.compile(r"\b(?:analyst\w*|consultant\w*|engineer|ing[ée]nieur\w*|d[ée]veloppeu\w*|manager|responsable|charg[ée]\w*|chef\w*|lead|specialist|sp[ée]cialiste|architecte?|scientist|statisticien\w*|assistant\w*)\b", re.I)


def _poste_court(poste: str) -> str:
    """« BETC - Consultant Data – Luxe, Retail » -> « Consultant Data » : l'intitulé complet reste dans l'objet."""
    bouts = [b.strip(" )") for b in re.split(r"\s+[–—|-]\s+|\s*\(", poste)]
    return next((b for b in bouts if _METIER.search(b) and famille(b)), None) or (bouts[0] if bouts[0] and famille(bouts[0]) else poste)


def _enumerer(mots: list[str], langue: str) -> str:
    if len(mots) < 2:
        return "".join(mots)
    return ", ".join(mots[:-1]) + (" et " if langue == "fr" else " and ") + mots[-1]


def _demandees(plan: Plan, nb: int = 3) -> tuple[list[str], list[str]]:
    """Ce que l'annonce demande et que tu pratiques, formulé pour une phrase : (en entreprise, en projet)."""
    noms = [c["nom"] for c in (plan.offre.competences if plan.offre else []) if plan.niveaux.get(c["nom"], 0) >= 0.8 and c["categorie"] != "Méthode"]
    table = _NOMS_EN if plan.o.langue == "en" else _NOMS_FR
    outils = [n for n in noms if n not in table]
    savoirs = sorted((n for n in noms if n in table), key=lambda n: n in _VAGUES)
    choix = sorted((outils + savoirs)[:nb], key=lambda n: plan.niveaux[n] < 1)
    dire = {n: table.get(n) or dire_outil(n, plan.o.langue, plan.offre) for n in choix}
    if len(choix) == 1 and choix[0] in table and plan.niveaux[choix[0]] < 1:  # un seul mot général, vu en projet : trop mince pour ouvrir une lettre
        return [], []
    return [dire[n] for n in choix if plan.niveaux[n] >= 1], [dire[n] for n in choix if plan.niveaux[n] < 1]


def _meilleures(plan: Plan, nb: int) -> list[Point]:
    xp = plan.profil.experiences[0] if plan.profil.experiences else None
    return plan.points[xp.id][:nb] if xp else []


def outils_du_poste(profil: Profil, metier: str, nb: int = 3) -> list[str]:
    """Les outils du métier que tu utilises déjà dans ton poste actuel, du plus important au moins important."""
    niveaux = profil.niveaux()
    noms = [n for n in SOCLE.get(metier) or SOCLE["data_analyst"] if n not in _NOMS_FR and niveaux.get(n, 0) >= 1]
    return [dire_outil(n, "fr") for n in noms[:nb]] if profil.en_poste() else []


def _spontanee(plan: Plan, poste: str, entreprise: str, je_suis: str) -> str:
    """Sans annonce, on dit ce qu'on cherche et avec quoi on travaille."""
    outils = _enumerer(outils_du_poste(plan.profil, plan.famille), plan.o.langue)
    if plan.o.langue == "en":
        phrases = [f"I am writing to ask whether {entreprise or 'your team'} has an opening for {_article(poste)}.{je_suis}", f"At work, I use {outils}." if outils else ""]
    else:
        phrases = [f"Je vous adresse ma candidature spontanée pour un poste {de(poste)}{f' chez {entreprise}' if entreprise else ''}.{je_suis}",
                   f"En entreprise, je travaille avec {outils}." if outils else ""]
    return " ".join(x for x in phrases if x)


def _article(poste: str) -> str:
    return f"{'an' if poste[:1].lower() in set('aeiou') else 'a'} {poste}"


def _ouverture(plan: Plan, poste: str, entreprise: str) -> str:
    """Premier paragraphe : ce que demande l'annonce, où tu le pratiques, ta situation. Rien de plus que le profil."""
    lg, fr = plan.o.langue, plan.o.langue == "fr"
    travail, projets = _demandees(plan)
    situation = plan.profil.dire_situation(lg)
    je_suis = (f" Je suis {situation}." if fr else f" I am {situation}.") if situation else ""
    if plan.o.spontanee:
        return _spontanee(plan, poste, entreprise, je_suis)
    if not travail and not projets:  # lettre type, ou annonce sans outil reconnu
        if fr and not plan.offre:
            return f"Je vous adresse ma candidature spontanée pour un poste {de(poste)}.{je_suis}"
        if fr:
            return f"Je vous adresse ma candidature au poste {de(poste)}{f' chez {entreprise}' if entreprise else ''}.{je_suis}"
        return f"I am applying for the {poste} position{f' at {entreprise}' if entreprise else ''}.{je_suis}"
    if fr:
        debut = f"Votre offre {de(_poste_court(poste))} demande {_enumerer(travail + projets, lg)}."
        if not projets:
            return debut + (f" C'est ce que je pratique comme {situation}." if situation else " C'est ce que je pratique en entreprise.")
        if not travail:
            return f"{debut} J'ai travaillé sur {'ces sujets' if len(projets) > 1 else 'ce sujet'} dans mes projets.{je_suis}"
        return f"{debut} Je travaille sur {_enumerer(travail, lg)} en entreprise, et sur {_enumerer(projets, lg)} dans mes projets.{je_suis}"
    debut = f"Your {_poste_court(poste)} position calls for {_enumerer(travail + projets, lg)}."
    if not projets:
        return debut + (f" That is what I work with as {situation}." if situation else " That is what I work with in my job.")
    if not travail:
        return f"{debut} I have worked with {'them' if len(projets) > 1 else 'it'} in my projects.{je_suis}"
    return f"{debut} I work with {_enumerer(travail, lg)} in my job, and with {_enumerer(projets, lg)} in my projects.{je_suis}"


def lettre(profil: Profil, offre: Offre | None, options: Options) -> dict[str, Any]:
    """Contenu de la lettre par règles. Modifiable ensuite, bloc par bloc."""
    plan = Plan(profil, offre, options)
    lg, fr = options.langue, options.langue == "fr"
    accroche = profil.accroche(plan.famille)
    poste = intitule(offre.titre) if offre else (accroche.titre.dans(lg) if accroche else "Data Analyst")
    entreprise = offre.entreprise if offre else ""
    xp = profil.experiences[0] if profil.experiences else None
    points = [plan._texte(p).rstrip(".") for p in _meilleures(plan, 3)]
    projet = plan.projets[0] if plan.projets else None
    details = plan._texte(sorted(projet.points, key=lambda p: -sum(poids_offre(offre, plan.famille).get(t, 0) for t in p.tags))[0]).rstrip(".") if projet else ""

    blocs: list[dict[str, Any]] = [{"texte": _ouverture(plan, poste, entreprise)}]
    if points and xp:
        if fr:
            blocs.append({"texte": f"Ce que j'ai fait chez {xp.entreprise} :" if xp.fin else "Ce que je fais aujourd'hui en entreprise :"})
        else:
            blocs.append({"texte": f"What I did at {xp.entreprise}:" if xp.fin else "What I do at work today:"})
        blocs.append({"liste": points})
    if fr:
        if projet:
            blocs.append({"texte": f"Mes projets complètent cette expérience côté données. Dans « {projet.nom.fr} », {_minuscule(details)}."
                          if details.startswith("J'ai") else f"Mes projets complètent cette expérience côté données. Un exemple, « {projet.nom.fr} » : {_minuscule(details)}."})
        fin = f"J'aimerais vous montrer ces réalisations et parler de vos besoins{f' chez {entreprise}' if entreprise else ''}."
        objet = f"Objet : candidature au poste {de(poste)}" if offre and not options.spontanee else f"Objet : candidature spontanée, {poste}"
        salutation, politesse = "Madame, Monsieur,", "Je vous prie d'agréer, Madame, Monsieur, mes salutations distinguées."
    else:
        if projet:
            blocs.append({"texte": f"My projects add the data engineering side. One example, “{projet.nom.en or projet.nom.fr}”: {_minuscule(details)}."})
        fin = f"I would be glad to walk you through this work and discuss your needs{f' at {entreprise}' if entreprise else ''}."
        objet = f"Speculative application, {poste}" if options.spontanee else f"Application for the {poste} position"
        salutation, politesse = "Dear Hiring Manager,", "Kind regards,"
    if (profil.motivation.fr if fr else profil.motivation.en).strip():  # tes mots, jamais traduits à ta place
        blocs.append({"texte": (profil.motivation.fr if fr else profil.motivation.en).strip()})
    blocs.append({"texte": f"{fin} {dire_disponibilite(options.disponibilite, lg, phrase=True)}".strip()})
    destinataire = [x for x in (entreprise, "Service recrutement" if fr else "Hiring team", offre.ville if offre else "") if x] if entreprise else []
    return {"destinataire": destinataire, "lieu_date": aujourd_hui(lg, profil.identite.ville), "objet": objet, "salutation": salutation,
            "blocs": blocs, "politesse": politesse}


def _minuscule(t: str) -> str:
    """Baisse la première lettre, sauf pour un nom propre ou un sigle."""
    if t.startswith("J'ai") or (len(t) > 1 and t[0].isupper() and t[1].islower() and t.split(" ")[0] not in ("Binance", "Airflow", "Redis", "Kafka", "Power", "Bronze/Silver/Gold")):
        return t[0].lower() + t[1:]
    return t


def lettre_latex(contenu: dict[str, Any], profil: Profil, options: Options) -> tuple[str, latex.Resultat]:
    """Compile la lettre ; réduit légèrement le corps si elle dépasse une page."""
    def e(t: Any) -> latex.Latex:
        return latex.Latex(latex.echapper(t, options.langue))

    couleur = options.couleur.lstrip("#").upper()
    sobre = options.gabarit == "sobre"
    dernier = None
    for taille in (10.5, 10, 9.5, 9):
        source = latex.rendre(
            "lettre", langue=options.langue, taille=f"{taille:g}", interligne=f"{taille * 1.42:.2f}", espace="0",
            marges={"cote": 2.1, "haut": 1.8, "bas": 1.6},
            couleurs={"principale": "000000" if sobre else couleur, "secondaire": "444444" if sobre else latex.nuance(couleur, 0.28), "texte": "1F252E"},
            meta={"titre": e(contenu["objet"]), "auteur": e(profil.nom_complet()), "mots": e("lettre de motivation")},
            lettre={
                "prenom": e(profil.identite.prenom), "nom": e(profil.identite.nom),
                "contacts": [[{**c, "texte": e(c["texte"])} for c in ligne] for ligne in contacts(profil)],
                "destinataire": [e(x) for x in contenu.get("destinataire") or []], "lieu_date": e(contenu["lieu_date"]), "objet": e(contenu["objet"]),
                "salutation": e(contenu["salutation"]), "politesse": e(contenu["politesse"]),
                "blocs": [{"texte": e(b.get("texte", "")), "liste": [e(x) for x in b.get("liste") or [] if x.strip()]} for b in contenu["blocs"] if b.get("texte") or b.get("liste")],
            },
        )
        resultat = latex.compiler(source)
        dernier = (source, resultat)
        if resultat.pages == 1:
            break
    return dernier


# ----------------------------------------------------------------- messages


def _message_spontane(profil: Profil, poste: str, entreprise: str, langue: str, pj: str, situation: str, signature: str) -> dict[str, str]:
    """Personne n'attend ce message : le poste visé et la date de disponibilité viennent d'abord."""
    dispo = dire_disponibilite(profil.reponse("disponibilite"), langue, phrase=True)
    if langue == "en":
        lignes = ["Hello,", f"I am writing to ask whether {entreprise or 'your team'} has an opening for {_article(poste)}. Please find {pj} attached.",
                  " ".join(x for x in (f"I am {situation}." if situation else "", dispo) if x), "I would be happy to discuss it by phone or video call.", f"Best regards,\n{signature}"]
        return {"sujet": f"Speculative application: {poste}, {profil.nom_complet()}", "corps": "\n\n".join(x for x in lignes if x)}
    lignes = ["Bonjour,", f"Je vous adresse ma candidature spontanée pour un poste {de(poste)}{f' chez {entreprise}' if entreprise else ''}. Vous trouverez {pj} en pièce jointe.",
              " ".join(x for x in (f"Je suis {situation}." if situation else "", dispo) if x), "Nous pouvons en parler dès maintenant par téléphone ou en visio.", f"Cordialement,\n{signature}"]
    return {"sujet": f"Candidature spontanée {poste}, {profil.nom_complet()}", "corps": "\n\n".join(x for x in lignes if x)}


def message_candidature(profil: Profil, offre: Offre | None, poste: str, entreprise: str, langue: str, avec_lettre: bool, spontanee: bool = False) -> dict[str, str]:
    travail, projets = _demandees(Plan(profil, offre, Options(langue=langue)))
    communs, poste, situation = _enumerer(travail + projets, langue), intitule(poste), profil.dire_situation(langue)
    signature = "\n".join(x for x in (profil.nom_complet(), profil.identite.telephone, profil.identite.linkedin) if x)
    if spontanee:
        pj = ("my CV and cover letter" if avec_lettre else "my CV") if langue == "en" else ("mon CV et ma lettre" if avec_lettre else "mon CV")
        return _message_spontane(profil, poste, entreprise, langue, pj, situation, signature)
    if langue == "en":
        pj = "my CV and cover letter" if avec_lettre else "my CV"
        milieu = " ".join(x for x in (f"I am {situation}." if situation else "", f"Your offer mentions {communs}, which I already use." if communs else "") if x)
        paragraphes = ["Hello,", f"I am applying for the {poste} position{f' at {entreprise}' if entreprise else ''}. Please find {pj} attached.", milieu,
                       "I would be happy to discuss it by phone or video call.", f"Best regards,\n{signature}"]
        return {"sujet": f"Application: {poste}, {profil.nom_complet()}", "corps": "\n\n".join(x for x in paragraphes if x)}
    pj = "mon CV et ma lettre" if avec_lettre else "mon CV"
    milieu = " ".join(x for x in (f"Je suis {situation}." if situation else "", f"Votre offre cite {communs} : je travaille déjà avec." if communs else "") if x)
    paragraphes = ["Bonjour,", f"Je vous adresse ma candidature au poste {de(poste)}{f' chez {entreprise}' if entreprise else ''}. Vous trouverez {pj} en pièce jointe.", milieu,
                   "Je suis disponible pour en parler par téléphone ou en visio.", f"Cordialement,\n{signature}"]
    return {"sujet": f"Candidature {poste}, {profil.nom_complet()}", "corps": "\n\n".join(x for x in paragraphes if x)}


def _relance_spontanee(c: Candidature, poste: str, langue: str, d: datetime, nom: str, signature: str) -> dict[str, str]:
    """Rien n'est « en cours » : on demande si un besoin est prévu."""
    if langue == "en":
        return {"sujet": f"Following up: {poste}, {nom}",
                "corps": f"Hello,\n\nI sent you a speculative application for {_article(poste)} role on {MOIS['en'][d.month - 1]} {d.day}. Is a position of this kind planned in your teams?\n\n"
                         f"I would be glad to talk, even briefly, about what you are looking for.\n\nBest regards,\n{signature}"}
    return {"sujet": f"Relance candidature spontanée {poste}, {nom}",
            "corps": f"Bonjour,\n\nJe vous ai adressé une candidature spontanée pour un poste {de(poste)} le {'1er' if d.day == 1 else d.day} {MOIS['fr'][d.month - 1]}. Un besoin de ce type est-il prévu dans vos équipes ?\n\n"
                     f"Même sans poste ouvert aujourd'hui, un court échange sur vos besoins m'intéresse.\n\nCordialement,\n{signature}"}


def message_relance(profil: Profil, c: Candidature, langue: str, numero: int = 1) -> dict[str, str]:
    poste, signature = intitule(c.poste), "\n".join(x for x in (profil.nom_complet(), profil.identite.telephone) if x)
    d = (c.envoyee_le or c.creee_le).replace(tzinfo=config.ZoneInfo("UTC")).astimezone(config.FUSEAU)
    if c.spontanee:
        return _relance_spontanee(c, poste, langue, d, profil.nom_complet(), signature)
    if langue == "en":
        jour = f"{MOIS['en'][d.month - 1]} {d.day}"
        return {"sujet": f"Following up: {poste}, {profil.nom_complet()}",
                "corps": f"Hello,\n\nI applied for the {poste} position on {jour} and wanted to check whether the process is still open. I remain very interested in the role{f' at {c.entreprise}' if c.entreprise else ''}.\n\n"
                         f"I can send further details or examples of dashboards if useful.\n\nBest regards,\n{signature}"}
    jour = f"{'1er' if d.day == 1 else d.day} {MOIS['fr'][d.month - 1]}"
    if numero > 1:
        corps = (f"Bonjour,\n\nJe me permets un dernier message au sujet de ma candidature au poste {de(poste)}, envoyée le {jour}. "
                 f"Si le poste est pourvu, une courte réponse m'aiderait à avancer dans mes recherches. S'il est encore ouvert, je reste disponible pour un échange.\n\nCordialement,\n{signature}")
    else:
        corps = (f"Bonjour,\n\nJe vous ai adressé ma candidature au poste {de(poste)} le {jour}. Je souhaitais savoir si le recrutement est toujours en cours : le poste m'intéresse vraiment.\n\n"
                 f"Je peux vous envoyer des exemples de tableaux de bord si cela vous aide.\n\nCordialement,\n{signature}")
    return {"sujet": f"Relance candidature {poste}, {profil.nom_complet()}", "corps": corps}


def message_remerciement(profil: Profil, c: Candidature, langue: str) -> dict[str, str]:
    poste, signature = intitule(c.poste), "\n".join(x for x in (profil.nom_complet(), profil.identite.telephone) if x)
    if langue == "en":
        return {"sujet": f"Thank you, {poste} interview",
                "corps": f"Hello,\n\nThank you for your time today about the {poste} position. Our conversation confirmed my interest, especially [topic that mattered to you].\n\nI remain available for any further information.\n\nBest regards,\n{signature}"}
    return {"sujet": f"Merci pour notre échange, poste {de(poste)}",
            "corps": f"Bonjour,\n\nMerci pour le temps que vous m'avez accordé au sujet du poste {de(poste)}. Notre échange a confirmé mon intérêt, en particulier sur [le sujet qui t'a marqué].\n\nJe reste à votre disposition pour tout complément.\n\nCordialement,\n{signature}"}
