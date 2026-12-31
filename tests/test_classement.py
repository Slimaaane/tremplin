from datetime import UTC, datetime

import pytest

from app.config import FUSEAU
from app.courriel import classement as cl
from app.modeles import Candidature

CAS = [
    ("refus", "Votre candidature", "Bonjour, Nous vous remercions de l'intérêt que vous portez à notre entreprise. Après étude attentive, nous ne pouvons malheureusement pas donner une suite favorable à votre candidature. Nous vous souhaitons une bonne continuation dans vos recherches."),
    ("refus", "Suite à votre candidature Data Analyst", "Bonjour Camille,\nVotre profil n'a pas été retenu pour ce poste. Nous conservons votre CV."),
    ("refus", "Your application to Datadog", "Hi Camille, Thank you for your interest. Unfortunately, we have decided to move forward with other candidates whose experience more closely matches our needs. We wish you all the best."),
    ("refus", "Candidature Data Analyst", "Bonjour, le poste a été pourvu en interne. Cordialement"),
    ("refus", "Update on your application", "We won't be moving forward with your application at this time."),
    ("refus", "Retour candidature", "Nous avons choisi de poursuivre le processus avec d'autres candidats dont l'expérience est plus proche du poste."),
    ("refus", "Votre candidature chez Alan", "Après échange avec l'équipe, ton profil ne correspond malheureusement pas à ce que nous cherchons aujourd'hui."),
    ("entretien", "Votre candidature", "Bonjour Camille, votre profil a retenu notre attention. Seriez-vous disponible jeudi ou vendredi pour un échange téléphonique de 30 minutes ?"),
    ("entretien", "Data Analyst position", "Hi Camille, we'd love to schedule a call with you to discuss the role. Please pick a time slot here: https://calendly.com/x"),
    ("entretien", "Entretien Data Analyst", "Bonjour, je vous propose un entretien en visio mardi 12 janvier à 14h. Pouvez-vous me confirmer votre présence ?"),
    ("entretien", "Suite de votre candidature", "Bonjour, nous souhaiterions vous rencontrer dans nos locaux. Merci de nous indiquer vos disponibilités pour la semaine prochaine."),
    ("test", "Prochaine étape", "Merci pour notre échange. La suite du processus est un test technique SQL à réaliser en ligne sous 5 jours."),
    ("test", "Next step", "Please complete the online assessment on HackerRank before Friday."),
    ("proposition", "Bonne nouvelle", "Bonjour Camille, nous avons le plaisir de vous proposer le poste de Data Analyst en CDI. Vous trouverez la promesse d'embauche en pièce jointe."),
    ("proposition", "Offer", "We are delighted to offer you the position of Data Analyst."),
    ("infos", "Votre candidature", "Bonjour, pourriez-vous nous préciser vos prétentions salariales et votre date de disponibilité ? Merci."),
    ("accuse", "Confirmation de votre candidature", "Bonjour, nous avons bien reçu votre candidature et nous vous en remercions. Si votre profil correspond à nos attentes, nous vous contacterons pour un entretien. Sans réponse de notre part sous 3 semaines, veuillez considérer que votre candidature n'a pas été retenue."),
    ("accuse", "Thank you for applying to Dataiku", "Thanks for applying! We have received your application and will review it. If your experience matches, we will reach out to schedule an interview."),
    ("accuse", "Candidature envoyée", "Votre candidature a été transmise à l'entreprise Veepee."),
    ("accuse", "Merci", "Bonjour, merci pour votre candidature au poste de Data Analyst. Nous étudierons votre dossier avec attention. En cas de réponse négative, vous serez informé par mail."),
    ("autre", "Facture décembre", "Votre facture est disponible dans votre espace client."),
    ("autre", "Repas de famille", "Coucou, on se voit dimanche midi à la maison, tu ramènes le dessert."),
]


@pytest.mark.parametrize("attendu,sujet,corps", CAS)
def test_categorie(attendu, sujet, corps):
    lecture = cl.classer(sujet, corps)
    assert lecture.categorie == attendu, lecture


def test_message_cite_ignore():
    corps = "Bonjour, avez-vous des nouvelles ?\n\nLe 12 mars 2026 à 10:02, RH <rh@x.fr> a écrit :\n> votre candidature n'a pas été retenue"
    assert cl.classer("Re: candidature", corps).categorie != "refus"


def test_alertes_emploi_ecartees():
    assert cl.est_alerte("Alerte emploi : 12 nouvelles offres pour Data Analyst")
    assert cl.est_alerte("30 new jobs for you in Paris")
    assert not cl.est_alerte("Votre candidature au poste de Data Analyst", "Nous avons bien reçu votre candidature")


def _c(i, entreprise, poste, email=None):
    c = Candidature(id=i, entreprise=entreprise, poste=poste, email_contact=email, envoyee_le=datetime(2026, 12, 1), creee_le=datetime(2026, 12, 1), statut="envoyee")
    c.contacts = []
    return c


CANDIDATURES = [_c(1, "Veepee", "Data Analyst (F/H/X) - CDI"), _c(2, "Alan", "Data Analyst"), _c(3, "Sopra Steria", "Consultant BI"), _c(4, "Sopra Steria", "Data Engineer")]
QUAND = datetime(2026, 12, 10)


def test_rattachement():
    r = cl.rapprocher("Marie", "marie@veepee.com", "Bonjour", "On se parle ?", QUAND, [], CANDIDATURES, {})
    assert r.candidature_id == 1
    r = cl.rapprocher("Veepee Recrutement", "no-reply@smartrecruiters.com", "Votre candidature", "", QUAND, [], CANDIDATURES, {})
    assert r.candidature_id == 1
    r = cl.rapprocher("X", "x@y.fr", "Re: Candidature", "ok", QUAND, ["<abc@tremplin>"], CANDIDATURES, {"<abc@tremplin>": 3})
    assert r.candidature_id == 3 and r.points == 100


def test_rattachement_ambigu_ou_absent():
    r = cl.rapprocher("Sopra Steria", "rh@soprasteria.com", "Votre candidature", "Bonjour", QUAND, [], CANDIDATURES, {})
    assert r.candidature_id is None and set(r.autres) == {3, 4}
    r = cl.rapprocher("Sopra Steria", "rh@soprasteria.com", "Votre candidature Consultant BI", "Bonjour", QUAND, [], CANDIDATURES, {})
    assert r.candidature_id == 3
    r = cl.rapprocher("Alan Dupont", "alan.dupont@gmail.com", "Vacances", "salut, c'est alan", datetime(2026, 11, 1), [], CANDIDATURES, {})
    assert r.candidature_id is None


@pytest.mark.parametrize("texte,attendu,genre,duree", [
    ("Êtes-vous disponible le jeudi 7 janvier à 10h30 pour un échange téléphonique de 30 minutes ?", "2027-01-07 10:30", "telephone", 30),
    ("Je vous propose un entretien en visio le 07/01 de 14h à 15h.", "2027-01-07 14:00", "visio", 45),
    ("Entretien dans nos locaux le 12 janvier 2027, à 9 heures 15.", "2027-01-12 09:15", "sur_place", 45),
    ("Could we have a call on January 8th at 3:30 pm? It takes 45 minutes.", "2027-01-08 15:30", "telephone", 45),
    ("Seriez-vous libre jeudi à 11h ?", "2026-12-31 11:00", "visio", 45),
    ("Disponible demain à 16h ?", "2026-12-30 16:00", "visio", 45),
    ("Rendez-vous à 14h le 15 janvier sur https://meet.google.com/abc-defg-hij.", "2027-01-15 14:00", "visio", 45),
])
def test_rendez_vous_repere(texte, attendu, genre, duree):
    r = cl.rendez_vous("Votre candidature", f"Bonjour,\n\nMerci pour votre candidature du 20 décembre.\n{texte}\n\nBien à vous", datetime(2026, 12, 29, 9, 0))
    assert r and r["heure_sure"]
    assert r["debut"].replace(tzinfo=UTC).astimezone(FUSEAU).strftime("%Y-%m-%d %H:%M") == attendu
    assert (r["type"], r["duree_min"]) == (genre, duree)
    assert r["lieu"] == ("https://meet.google.com/abc-defg-hij" if "meet." in texte else "")


@pytest.mark.parametrize("texte", [
    "Merci pour votre candidature du 20 décembre, nous revenons vers vous sous 3 semaines.",
    "Notre équipe travaille du lundi au vendredi, avec 2 jours de télétravail.",
    "L'entretien dure 2 heures et le poste est à pourvoir dès que possible.",
    "Nous avons 12/20 de moyenne et 24/7 de support.",
])
def test_pas_de_rendez_vous(texte):
    assert cl.rendez_vous("", texte, datetime(2026, 12, 29, 9, 0)) is None


def test_rendez_vous_sans_heure():
    r = cl.rendez_vous("", "Nous vous attendons le 14 janvier dans nos bureaux.", datetime(2026, 12, 29, 9, 0))
    assert r["heure_sure"] is False and r["type"] == "sur_place"
