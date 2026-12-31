"""Messages prêts à relire : prise de contact, entretien, proposition, refus. C'est toi qui les envoies.

Ils ne citent que ton profil. Ce que Tremplin ne peut pas savoir reste entre crochets, à compléter avant l'envoi."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .. import calendrier, config
from ..analyse import de, intitule
from ..profil import Profil
from .lettre import _enumerer, outils_du_poste

MOIS = calendrier.MOIS
JOURS = {"fr": "lundi mardi mercredi jeudi vendredi samedi dimanche".split(), "en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split()}
LIMITE_INVITATION = 200  # compte LinkedIn gratuit

# genre -> (nom affiché, à quoi il sert, canal)
GENRES: dict[str, tuple[str, str, str]] = {
    "invitation": ("Invitation LinkedIn", "Pour ajouter une personne du recrutement ou de l'équipe.", "linkedin"),
    "recruteur": ("Message au recrutement", "Une question courte, qui appelle une réponse.", "linkedin"),
    "equipe": ("Message à l'équipe data", "Demande quinze minutes d'échange, pas un poste.", "linkedin"),
    "cooptation": ("Demander une recommandation", "À une connaissance qui travaille dans l'entreprise.", "linkedin"),
    "debut": ("Demander si la date est souple", "Avant de préparer un dossier pour un poste qui commence trop tôt.", "email"),
    "confirmation": ("Confirmer l'entretien", "Le jour même où tu reçois l'invitation.", "email"),
    "creneaux": ("Proposer d'autres créneaux", "Quand l'horaire proposé ne te convient pas.", "email"),
    "delai": ("Demander un délai", "Pour réfléchir à une proposition et obtenir les conditions par écrit.", "email"),
    "negociation": ("Négocier le salaire", "Après la proposition, avant d'accepter.", "email"),
    "acceptation": ("Accepter la proposition", "Une fois les conditions reçues par écrit.", "email"),
    "decliner": ("Décliner la proposition", "Court et cordial : le monde de la data est petit.", "email"),
    "retour": ("Demander un retour", "Après un refus, pour savoir quoi améliorer.", "email"),
    "retrait": ("Retirer ma candidature", "Quand le poste ne t'intéresse plus.", "email"),
}
POUR_ENTREPRISE = ("invitation", "recruteur", "equipe", "cooptation")
_CONTACT = ("invitation", "recruteur", "equipe", "cooptation")
PAR_STATUT: dict[str, tuple[str, ...]] = {
    "a_preparer": ("debut", *_CONTACT), "envoyee": (*_CONTACT, "retrait"), "relancee": (*_CONTACT, "retrait"), "entretien": ("confirmation", "creneaux", "invitation", "retrait"),
    "proposition": ("delai", "negociation", "acceptation", "decliner"), "refusee": ("retour",), "sans_reponse": ("recruteur", "equipe"), "acceptee": (), "retiree": (),
}


@dataclass
class Sujet:
    """De quoi parle le message : l'entreprise, le poste et ce qui est déjà connu de l'échange."""

    entreprise: str
    poste: str = ""
    postule_le: datetime | None = None
    debut: str | None = None  # début annoncé par l'offre : « 2027-02 » ou « des_que_possible »
    entretien: tuple[datetime, str] | None = None  # date UTC, forme (visio, telephone…)
    salaire_cible: int = 0
    aujourd_hui: date = field(default_factory=lambda: datetime.now(config.FUSEAU).date())


def _jour(d: date, lg: str, semaine: bool = False) -> str:
    if lg == "en":
        return f"{JOURS['en'][d.weekday()] + ', ' if semaine else ''}{MOIS['en'][d.month - 1]} {d.day}"
    return f"{JOURS['fr'][d.weekday()] + ' ' if semaine else ''}{'1er' if d.day == 1 else d.day} {MOIS['fr'][d.month - 1]}"


def _dispo(p: Profil, x: Sujet, lg: str) -> str:
    """« septembre 2027 », ou rien quand tu peux commencer tout de suite."""
    d = calendrier.disponible_le(p.reponse("disponibilite"), x.aujourd_hui)
    return f"{MOIS[lg][d.month - 1]} {d.year}" if d and d > x.aujourd_hui else ""


def _metier(p: Profil, lg: str) -> str:
    """« data analyst en alternance » : ta situation, sans l'employeur ni les dates."""
    situation = re.split(r" chez | depuis |, | at | since | alongside ", p.dire_situation(lg))[0].strip()
    return situation if 0 < len(situation) <= 60 else ""


def _maj(t: str) -> str:
    return t[:1].upper() + t[1:]


def invitation(p: Profil, x: Sujet, lg: str) -> str:
    """La plus complète des versions qui tiennent dans la limite de LinkedIn."""
    metier, dispo, outils = _metier(p, lg), _dispo(p, x, lg), outils_du_poste(p, "data_analyst")
    ent = x.entreprise
    if lg == "en":
        role = re.sub(r"^an? ", "", metier)
        pour = f" from {dispo}" if dispo else ""
        entree = f"Hello, I applied for the {x.poste} role at {ent}." if x.postule_le and x.poste else f"Hello, I am looking for a data role{pour} and {ent} interests me."
        versions = [f"{entree} I am {metier} ({', '.join(outils[:n])}). I would be glad to connect." for n in (3, 2, 1) if role and len(outils) >= n]
        return _tient([*versions, f"{entree} I would be glad to connect.", f"Hello, I am interested in data roles at {ent} and would be glad to connect."])
    pour = f" pour {dispo}" if dispo else ""
    if x.postule_le and x.poste:
        entree = f"Bonjour, j'ai postulé au poste {de(x.poste)} chez {ent}."
        fin = f"j'aimerais échanger avec vous{f' : je suis disponible en {dispo}' if dispo else ''}."
        versions = [f"{entree} {_maj(metier)} ({', '.join(outils[:n])}), {fin}" for n in (3, 2, 1) if metier and len(outils) >= n]
        versions += [f"{entree} {_maj(metier)}, j'aimerais échanger avec vous." if metier else "", f"{entree} J'aimerais échanger avec vous."]
    else:
        versions = [f"Bonjour, {metier} ({', '.join(outils[:n])}), je cherche un CDI{pour}. Les métiers de la data chez {ent} m'intéressent : j'aimerais échanger avec vous." for n in (3, 2, 1) if metier and len(outils) >= n]
        versions += [f"Bonjour, {metier}, je cherche un CDI{pour} et {ent} m'intéresse. J'aimerais échanger avec vous." if metier else "", f"Bonjour, je cherche un CDI en data{pour} et {ent} m'intéresse. J'aimerais échanger avec vous."]
    return _tient([*versions, "Bonjour, je cherche un CDI en data et votre entreprise m'intéresse. J'aimerais échanger avec vous."])


def _tient(versions: list[str]) -> str:
    propres = [v for v in versions if v]
    return next((v for v in propres if len(v) <= LIMITE_INVITATION), propres[-1])


def _debut_offre(debut: str | None, lg: str) -> str:
    if debut == calendrier.VITE:
        return "as soon as possible" if lg == "en" else "dès que possible"
    if not debut:
        return ""
    an, mois = debut.split("-")
    return f"{'in' if lg == 'en' else 'en'} {MOIS[lg][int(mois) - 1]} {an}"


def _corps_fr(p: Profil, genre: str, x: Sujet) -> tuple[str, list[str]]:
    poste, ent, nom, dispo = x.poste, x.entreprise, p.nom_complet(), _dispo(p, x, "fr")
    situation, outils = p.dire_situation("fr"), _enumerer(outils_du_poste(p, "data_analyst"), "fr")
    alternance = ", à la fin de mon alternance" if "alternance" in situation else ""
    je_suis = f"Je suis {situation}." if situation else ""
    avec = f"Je travaille avec {outils}." if outils else ""
    au_poste, chez = (f"au poste {de(poste)}" if poste else "à un poste data"), (f" chez {ent}" if ent else "")
    match genre:
        case "recruteur":
            if x.postule_le:
                return f"Ma candidature {poste}, {nom}", [f"J'ai postulé {au_poste}{chez} le {_jour(x.postule_le.date(), 'fr')}.", " ".join(t for t in (je_suis, avec) if t),
                                                         "Avez-vous besoin d'un complément pour étudier ma candidature ? Je suis disponible pour un court appel."]
            return f"Vos recrutements data, {nom}", [f"Je cherche un CDI {de(poste) if poste else 'en data'}{f' à partir de {dispo}' if dispo else ''}, et {ent} fait partie des entreprises que je vise.",
                                                    " ".join(t for t in (je_suis, avec) if t), "Recrutez-vous ce type de profil, et à quel moment de l'année ? Je peux vous envoyer mon CV."]
        case "equipe":
            return f"Votre équipe data chez {ent}", [f"Votre parcours chez {ent} m'intéresse. {je_suis} Je cherche un CDI en data{f' pour {dispo}' if dispo else ''}.",
                                                    "Auriez-vous quinze minutes pour me parler de votre quotidien : les outils de l'équipe, la place de la BI, ce qu'on attend d'un profil junior ? Un appel ou quelques lignes ici, comme vous préférez."]
        case "cooptation":
            deux_lignes = " ".join(t for t in (f"{_maj(situation)}." if situation else "", avec) if t)
            return f"Un coup de pouce pour {ent} ?", [f"Je cherche un CDI en data{f' pour {dispo}' if dispo else ''} et je vois que tu travailles chez {ent}. Est-ce que ton entreprise a un programme de cooptation, et accepterais-tu de transmettre mon CV{f' pour le poste {de(poste)}' if poste else ''} ?",
                                                     f"Si tu veux deux lignes à copier : « {deux_lignes} »"]
        case "debut":
            quand = _debut_offre(x.debut, "fr")
            question = " ".join(t for t in (f"L'annonce indique un début {quand}." if quand else "", f"Je suis disponible à partir de {dispo}{alternance}." if dispo else "") if t) or "Je voudrais vérifier la date de début."
            return f"Date de début, poste {de(poste)}", [f"Votre offre {de(poste)} m'intéresse vraiment. {question}",
                                                        "La date de début est-elle souple, ou prévoyez-vous d'autres recrutements de ce type d'ici là ? Selon votre réponse, je vous adresse ma candidature tout de suite.", " ".join(t for t in (je_suis, avec) if t)]
        case "confirmation":
            if x.entretien:
                d = x.entretien[0].replace(tzinfo=UTC).astimezone(config.FUSEAU)
                forme = {"visio": ", en visio", "telephone": ", par téléphone", "sur_place": ", dans vos locaux"}.get(x.entretien[1], "")
                quand = f"du {_jour(d.date(), 'fr', True)} à {d.hour} h{f' {d.minute:02d}' if d.minute else ''}{forme}"
            else:
                quand = "du [jour et heure]"
            return f"Confirmation de notre entretien, poste {de(poste)}", [f"Je vous confirme ma présence à l'entretien {quand}, pour le poste {de(poste)}.",
                                                                          "Avec qui vais-je échanger, et dois-je préparer quelque chose en particulier (cas pratique, démonstration) ?"]
        case "creneaux":
            return f"Entretien pour le poste {de(poste)}, autres créneaux", [f"Merci pour votre proposition d'entretien au sujet du poste {de(poste)}. Je ne suis pas disponible à cet horaire, mais je peux :",
                                                                            "- [jour et heure]\n- [jour et heure]\n- [jour et heure]", "Si aucun ne vous convient, dites-moi ce qui vous arrange et je m'organiserai."]
        case "delai":
            limite = x.aujourd_hui + timedelta(days=7)
            limite += timedelta(days=(7 - limite.weekday()) % 7 if limite.weekday() > 4 else 0)
            return f"Votre proposition, poste {de(poste)}", ["Merci pour votre proposition. Elle m'intéresse, et je veux y répondre sérieusement.",
                                                            f"Pouvez-vous me laisser jusqu'au {_jour(limite, 'fr', True)} ? Il me serait aussi utile de recevoir par écrit le salaire fixe, la part variable, le nombre de jours de télétravail, la période d'essai et la date de début."]
        case "negociation":
            cible = f"{x.salaire_cible:,} €".replace(",", " ") if x.salaire_cible else "[le montant que tu vises]"
            appui = f"Mon expérience en entreprise avec {outils}" if outils else "Mon expérience en entreprise"
            envie = f", et j'ai envie de rejoindre {ent}" if ent else ""
            return f"Votre proposition, poste {de(poste)}", [f"Merci pour votre proposition. Le poste et l'équipe me plaisent{envie}.",
                                                            f"Vous proposez [le montant annoncé] brut par an. {appui} me rendra utile rapidement, et je visais plutôt {cible}. Pouvez-vous vous en approcher, sur le fixe ou avec une part variable ?",
                                                            "Je suis disponible pour en parler de vive voix."]
        case "acceptation":
            return f"J'accepte votre proposition, poste {de(poste)}", [f"J'accepte avec plaisir votre proposition pour le poste {de(poste)}{chez}.",
                                                                      "Pouvez-vous m'envoyer le contrat ou la promesse d'embauche, avec le salaire et la date de début convenus : [salaire et date] ?", "Merci pour votre confiance. J'ai hâte de commencer."]
        case "decliner":
            return f"Votre proposition, poste {de(poste)}", ["Merci pour votre proposition et pour le temps que vous m'avez consacré. Après réflexion, je ne donnerai pas suite : [une raison courte, si tu le souhaites].",
                                                            f"Nos échanges m'ont donné une bonne image {de(ent)}, et j'espère que nous nous recroiserons."]
        case "retour":
            return f"Votre réponse, poste {de(poste)}", [f"Merci d'avoir pris le temps de me répondre au sujet du poste {de(poste)}.",
                                                        "Un retour m'aiderait beaucoup : qu'est-ce qui a fait la différence, et quel point devrais-je renforcer en premier ?",
                                                        f"Si un autre poste data s'ouvre chez vous{f' pour {dispo}' if dispo else ''}, je serai à l'écoute."]
        case _:
            return f"Ma candidature, poste {de(poste)}", [f"Je souhaite retirer ma candidature {au_poste}{chez}.", "Merci pour le temps que vous y avez consacré."]


def _corps_en(p: Profil, genre: str, x: Sujet) -> tuple[str, list[str]]:
    poste, ent, nom, dispo = x.poste, x.entreprise, p.nom_complet(), _dispo(p, x, "en")
    situation, outils = p.dire_situation("en"), _enumerer(outils_du_poste(p, "data_analyst"), "en")
    je_suis = f"I am {situation}." if situation else ""
    avec = f"At work, I use {outils}." if outils else ""
    qui, chez = " ".join(t for t in (je_suis, avec) if t), (f" at {ent}" if ent else "")
    match genre:
        case "recruteur":
            if x.postule_le:
                return f"My application: {poste}, {nom}", [f"I applied for the {poste} role{chez} on {_jour(x.postule_le.date(), 'en')}.", qui, "Do you need anything else to review my application? I am available for a short call."]
            return f"Data roles at {ent}, {nom}", [f"I am looking for a permanent data role{f' from {dispo}' if dispo else ''}, and {ent} is one of the companies I am targeting.", qui, "Do you hire this kind of profile, and at what time of the year? I can send you my CV."]
        case "equipe":
            return f"Your data team at {ent}", [f"Your work at {ent} caught my interest. {je_suis} I am looking for a data role{f' from {dispo}' if dispo else ''}.",
                                               "Would you have fifteen minutes to tell me about your day-to-day: the team's tools, the place of BI, what is expected from a junior? A call or a few lines here, whichever suits you."]
        case "cooptation":
            return f"A quick favour about {ent}?", [f"I am looking for a data role{f' from {dispo}' if dispo else ''} and I see you work at {ent}. Does your company have a referral programme, and would you be willing to pass on my CV{f' for the {poste} role' if poste else ''}?", f"Two lines you can copy: “{qui}”"]
        case "debut":
            quand = _debut_offre(x.debut, "en")
            question = " ".join(t for t in (f"The ad mentions a start {quand}." if quand else "", f"I am available from {dispo}." if dispo else "") if t) or "I would like to check the start date."
            return f"Start date, {poste}", [f"I am very interested in your {poste} role. {question}", "Is the start date flexible, or do you plan similar openings by then? If so, I will send my application right away.", qui]
        case "confirmation":
            if x.entretien:
                d = x.entretien[0].replace(tzinfo=UTC).astimezone(config.FUSEAU)
                quand = f"on {_jour(d.date(), 'en', True)} at {d:%H:%M} (Paris time)"
            else:
                quand = "on [day and time]"
            return f"Interview confirmation, {poste}", [f"I confirm that I will attend the interview for the {poste} role {quand}.", "Who will I be speaking with, and is there anything I should prepare (case study, demo)?"]
        case "creneaux":
            return f"Interview for the {poste} role, other times", [f"Thank you for offering an interview for the {poste} role. I am not available at that time, but I could do:", "- [day and time]\n- [day and time]\n- [day and time]", "If none of these work, tell me what suits you and I will make it work."]
        case "delai":
            limite = x.aujourd_hui + timedelta(days=7)
            limite += timedelta(days=(7 - limite.weekday()) % 7 if limite.weekday() > 4 else 0)
            return f"Your offer, {poste}", ["Thank you for your offer. I am interested, and I want to give you a considered answer.", f"Could you give me until {_jour(limite, 'en', True)}? It would also help to receive in writing the base salary, bonus, remote days, probation period and start date."]
        case "negociation":
            cible = f"€{x.salaire_cible:,}" if x.salaire_cible else "[the amount you are aiming for]"
            appui = f"My experience at work with {outils}" if outils else "My work experience"
            return f"Your offer, {poste}", [f"Thank you for your offer. I like the role and the team{f', and I would like to join {ent}' if ent else ''}.", f"You are offering [the amount offered] gross per year. {appui} will make me useful quickly, and I was aiming for {cible}. Could you come closer to it, on the base salary or with a bonus?", "I am available to discuss it by phone."]
        case "acceptation":
            return f"I accept your offer, {poste}", [f"I am pleased to accept your offer for the {poste} role{chez}.", "Could you send me the contract or offer letter with the agreed salary and start date: [salary and date]?", "Thank you for your trust. I look forward to starting."]
        case "decliner":
            return f"Your offer, {poste}", ["Thank you for your offer and for the time you gave me. After careful thought, I will not be taking it further: [a short reason, if you wish].", f"I leave our conversations with a good impression of {ent}, and I hope our paths cross again."]
        case "retour":
            return f"Your answer, {poste}", [f"Thank you for getting back to me about the {poste} role.", "Your feedback would help me a lot: what made the difference, and what should I strengthen first?", f"If another data role opens{f' for {dispo}' if dispo else ''}, I would be glad to hear about it."]
        case _:
            return f"My application, {poste}", [f"I would like to withdraw my application for the {poste} role{chez}.", "Thank you for the time you spent on it."]


def rediger(p: Profil, genre: str, x: Sujet, langue: str = "fr") -> dict[str, Any]:
    """Un message complet : objet, texte, canal conseillé et limite de longueur éventuelle."""
    lg = "en" if langue == "en" else "fr"
    x.poste = intitule(x.poste) if x.poste else ""
    nom, aide, canal = GENRES[genre]
    base = {"genre": genre, "nom": nom, "aide": aide, "canal": canal, "limite": None}
    if genre == "invitation":
        return base | {"sujet": "", "corps": invitation(p, x, lg), "limite": LIMITE_INVITATION}
    sujet, paragraphes = (_corps_en if lg == "en" else _corps_fr)(p, genre, x)
    proche = genre in ("equipe", "cooptation")
    if lg == "en":
        salut, fin = ("Hi [first name]," if proche else "Hello,"), ("Thank you," if proche else "Best regards,")
    else:
        salut = "Salut [prénom]," if genre == "cooptation" else "Bonjour [prénom]," if genre == "equipe" else "Bonjour,"
        fin = "Merci beaucoup," if genre == "cooptation" else "Merci," if genre == "equipe" else "Cordialement,"
    signature = p.identite.prenom if proche else "\n".join(t for t in (p.nom_complet(), p.identite.telephone if canal == "email" else "") if t)
    return base | {"sujet": sujet, "corps": "\n\n".join([salut, *(t for t in paragraphes if t), f"{fin}\n{signature}"])}


def decrire(genres: tuple[str, ...]) -> list[dict[str, str]]:
    return [{"genre": g, "nom": GENRES[g][0], "aide": GENRES[g][1], "canal": GENRES[g][2]} for g in genres]


def pour_statut(statut: str) -> list[dict[str, str]]:
    return decrire(PAR_STATUT.get(statut, ()))
