"""Alertes emploi reçues par mail. Messages inventés, bâtis sur la forme de ceux des sites."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

import pytest
from fastapi.testclient import TestClient
from faux_serveurs import MDP, UTILISATEUR, FauxImap
from sqlalchemy import delete, select

from app import collecte, profil, reglages
from app.courriel import alertes, boite, traitement
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature, Cible, Courriel, Document, Entretien, Notification, Offre, Reglage
from app.sources.base import OffreBrute


def _lk(ident, place="jobcard_body"):
    return f"https://www.linkedin.com/comm/jobs/view/{ident}/?trackingId=abc%3D%3D&refId=xyz&midToken=SECRET&trk=eml-email_job_alert_digest_01-job_card-0-{place}&eid=moi"


def _carte(ident, titre, ligne, plus=""):
    return f"""<table><tr><td><a href="{_lk(ident, 'company_logo')}"><img alt="Logo" src="x"></a></td><td>
      <a href="{_lk(ident)}">{titre}</a><p>{ligne}</p>{plus}</td></tr></table>"""


LINKEDIN = f"""<html><head><title>Alerte</title><style>.a{{color:red}}</style></head><body>
<div style="display:none">Data Analyst chez Nordwave et 3 autres offres</div>
<p>Votre alerte Emploi pour <a href="https://www.linkedin.com/comm/jobs/search?keywords=data%20analyst">data analyst</a></p>
<p>30+ nouveaux postes dans Île-de-France correspondent à vos préférences.</p>
{_carte(4100000001, "Data Analyst H/F", "Nordwave · Paris (Hybride)", "<p>Recrutement actif</p><p>Candidature simplifiée</p>")}
{_carte(4100000002, "Consultant&middot;e Power BI", "Orange · Issy-les-Moulineaux, Île-de-France, France (Sur site)", "<p>12 relations</p>")}
{_carte(4100000003, "Boulanger", "Le Fournil · Paris")}
{_carte(4100000004, "BI Analyst", "Maison Lumen · Lille (À distance)")}
<p><a href="https://www.linkedin.com/comm/jobs/search?savedSearchId=1">Voir toutes les offres</a></p>
<p>Vous recevez cet e-mail car vous avez créé une alerte Emploi.</p></body></html>"""

LINKEDIN_TEXTE = f"""Your job alert for data analyst in Paris
2 new jobs match your preferences.

Data Analyst
Nordwave
Paris, Île-de-France, France
View job: {_lk(4100000001)}

---------------------------------------------------------

Analytics Engineer
Maison Lumen
Greater Paris Metropolitan Region
View job: {_lk(4100000009)}

---------------------------------------------------------
"""

INDEED = """<html><body><h1>30 nouvelles offres d'emploi data analyst à Paris (75)</h1>
<a href="https://fr.indeed.com/rc/clk/dl?jk=0a1b2c3d4e5f6071&from=ja&alid=99">
  <h2>Data Analyst Power BI (H/F)</h2><div><span>Atelier Méridien</span> - <span>Paris (75)</span></div><div>38 000 € - 45 000 € par an</div>
  <div>Vous construisez les tableaux de bord Power BI de la direction financière et vous animez les ateliers de recueil du besoin.</div><div>il y a 2 jours</div></a>
<a href="https://fr.indeed.com/pagead/clk?mo=r&ad=XYZ"><h2>Chargé d'études statistiques</h2><div>Institut Boréal</div><div>Télétravail partiel à Montrouge (92)</div><div>CDD</div></a>
</body></html>"""

HELLOWORK = """<html><body><p>Bonjour, voici les offres du jour</p>
<table><tr><td><a href="https://clic.emails.hellowork.com/f/a/AbC~~/xyz~">Data Analyst H/F</a></td></tr><tr><td>Groupe Hémisphère</td></tr><tr><td>Paris - 75</td></tr><tr><td>CDI</td></tr><tr><td>40 000 - 45 000 € / an</td></tr>
<tr><td><a href="https://clic.emails.hellowork.com/f/a/AbC~~/xyz~">Voir l'offre</a></td></tr></table>
<table><tr><td>Consultant BI H/F</td></tr><tr><td>Alten - Boulogne-Billancourt (92)</td></tr><tr><td>CDI - Télétravail partiel</td></tr>
<tr><td><a href="https://clic.emails.hellowork.com/f/a/DeF~~/uvw~">Voir l'offre</a></td></tr></table>
<p><a href="https://clic.emails.hellowork.com/toutes">Voir toutes les offres de Data Analyst</a></p></body></html>"""

RESEAU = """<html><body><p>Vous connaissez peut-être</p><a href="https://www.linkedin.com/comm/in/claire-martin">Claire Martin</a><p>Data Analyst chez Nordwave</p>
<a href="https://www.linkedin.com/comm/mynetwork/">Se connecter</a></body></html>"""


# ----------------------------------------------------------------- lecture


def test_linkedin_html():
    x = {a.titre: a for a in alertes.annonces(LINKEDIN, sure=True, origine="linkedin")}
    assert list(x) == ["Data Analyst H/F", "Consultant·e Power BI", "BI Analyst"]  # ni l'en-tête, ni le boulanger, ni l'aperçu caché
    a, b, c = x.values()
    assert (a.entreprise, a.lieu, a.teletravail, a.ref) == ("Nordwave", "Paris", "hybride", "4100000001")
    assert (b.entreprise, b.lieu) == ("Orange", "Issy-les-Moulineaux, Île-de-France, France")  # Orange est aussi une ville
    assert (c.entreprise, c.lieu, c.teletravail) == ("Maison Lumen", "Lille", "total")
    assert a.lien == "https://www.linkedin.com/jobs/view/4100000001/"  # sans les jetons qui te reconnaissent
    assert not a.extrait and not b.extrait


def test_linkedin_texte():
    x = alertes.annonces("", LINKEDIN_TEXTE, sure=True)
    assert [(a.titre, a.entreprise, a.lieu, a.ref) for a in x] == [
        ("Data Analyst", "Nordwave", "Paris, Île-de-France, France", "4100000001"), ("Analytics Engineer", "Maison Lumen", "Greater Paris Metropolitan Region", "4100000009")]


def test_indeed():
    a, b = alertes.annonces(INDEED, sure=True, origine="indeed")
    assert (a.titre, a.entreprise, a.lieu, a.salaire) == ("Data Analyst Power BI (H/F)", "Atelier Méridien", "Paris (75)", "38 000 € - 45 000 € par an")
    assert a.lien == "https://fr.indeed.com/viewjob?jk=0a1b2c3d4e5f6071" and "ateliers de recueil" in a.extrait[0]
    assert (b.titre, b.entreprise, b.contrat, b.teletravail) == ("Chargé d'études statistiques", "Institut Boréal", "CDD", "hybride") and "Montrouge" in b.lieu
    assert b.lien.startswith("https://fr.indeed.com/pagead/") and len(b.ref) == 24


def test_liens_de_redirection():
    a, b = alertes.annonces(HELLOWORK, sure=True, origine="hellowork")
    assert (a.titre, a.entreprise, a.lieu, a.contrat, a.salaire) == ("Data Analyst H/F", "Groupe Hémisphère", "Paris - 75", "CDI", "40 000 - 45 000 € / an")
    assert (b.titre, b.entreprise, b.lieu, b.contrat, b.teletravail) == ("Consultant BI H/F", "Alten", "Boulogne-Billancourt (92)", "CDI", "hybride")
    assert b.lien.endswith("/DeF~~/uvw~")
    assert alertes.annonces(HELLOWORK, sure=False) == []  # message non reconnu comme alerte : un lien opaque ne prouve rien


def _une(*lignes, lien="https://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/178123456W"):
    page = f"<a href='{lien}'>{lignes[0]}</a>" + "".join(f"<p>{x}</p>" for x in lignes[1:])
    a, = alertes.annonces(page, sure=True, origine="apec")
    return a.titre, a.entreprise, a.lieu


@pytest.mark.parametrize(("lignes", "attendu"), [
    (("Data Analyst F/H", "Entreprise : Nordwave", "Localisation : Paris 09 - 75", "Contrat : CDI"), ("Data Analyst F/H", "Nordwave", "Paris 09 - 75")),
    (("Data Analyst", "Nordwave 3,8", "Paris (75)"), ("Data Analyst", "Nordwave", "Paris (75)")),
    (("Nordwave recrute un·e Data Analyst", "Paris"), ("Data Analyst", "Nordwave", "Paris")),
    (("Data Analyst chez Nordwave", "Paris, France"), ("Data Analyst", "Nordwave", "Paris, France")),
    (("DATA ANALYST (H/F)", "75 - PARIS 09", "Nordwave"), ("DATA ANALYST (H/F)", "Nordwave", "PARIS 09")),
    (("Data Analyst", "Sopra Steria - I2S", "Nantes (44)"), ("Data Analyst", "Sopra Steria - I2S", "Nantes (44)")),
    (("Data Analyst", "Nouveau", "Confidentiel", "Île-de-France"), ("Data Analyst", "Confidentiel", "Île-de-France")),
])
def test_autres_presentations(lignes, attendu):
    assert _une(*lignes) == attendu


def test_un_contact_n_est_pas_une_offre():
    assert alertes.annonces(RESEAU, sure=True, origine="linkedin") == [] or all("/in/" not in a.lien for a in alertes.annonces(RESEAU, sure=True))
    assert alertes.annonces(RESEAU, sure=False) == []


@pytest.mark.parametrize(("url", "attendu"), [
    (_lk(4100000001), ("linkedin", "4100000001")),
    ("https://www.linkedin.com/jobs/view/data-analyst-at-nordwave-4100000001?x=1", ("linkedin", "4100000001")),
    ("https://fr.indeed.com/viewjob?from=ja&jk=0a1b2c3d4e5f6071", ("indeed", "0a1b2c3d4e5f6071")),
    ("https://www.hellowork.com/fr-fr/emplois/61234567.html?utm=1", ("hellowork", "61234567")),
    ("https://www.apec.fr/candidat/recherche-emploi.html/emploi/detail-offre/178123456W?selectedIndex=0", ("apec", "178123456W")),
    ("https://www.welcometothejungle.com/fr/companies/nordwave/jobs/data-analyst_paris", ("wttj", "nordwave/data-analyst_paris")),
    ("https://candidat.francetravail.fr/offres/recherche/detail/201ABCD", ("france_travail", "201ABCD")),
    ("https://clic.example.test/r?u=https%3A%2F%2Fwww.apec.fr%2Fcandidat%2Frecherche-emploi.html%2Femploi%2Fdetail-offre%2F178123456W", ("apec", "178123456W")),
    ("https://www.linkedin.com/comm/jobs/search?keywords=data", None), ("https://www.linkedin.com/in/claire-martin", None), ("pas une adresse", None), ("", None), (None, None),
])
def test_identifier_un_lien(url, attendu):
    x = alertes.identifier(url)
    assert (x[:2] if x else None) == attendu


@pytest.mark.parametrize(("adresse", "nom"), [("jobalerts-noreply@linkedin.com", "LinkedIn"), ("a@emails.hellowork.com", "HelloWork"), ("x@fauxlinkedin.com", None), ("x@linkedin.com.pirate.test", None), ("", None)])
def test_site_qui_ecrit(adresse, nom):
    assert alertes.site(adresse) == nom


@pytest.mark.parametrize("page", ["", "<html>", "<table>" * 3000 + "Data Analyst", "<a href='https://www.linkedin.com/jobs/view/4100000001/'>" + "Data Analyst " * 400 + "</a>", "<p>Data Analyst</p>"])
def test_message_abime(page):
    assert alertes.annonces(page, sure=True) == []


# ----------------------------------------------------------- enregistrement


@pytest.fixture(autouse=True)
def base_vide():
    with ouvrir() as s:
        for table in (Entretien, Cible, Document, Courriel, Candidature, Offre, Notification):
            s.execute(delete(table))
        s.execute(delete(Reglage).where(Reglage.cle.in_(["imap_etat", "imap_bilan"])))


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


def _message(page, de="jobalerts-noreply@linkedin.com", jours=0):
    m = boite.Message(1, "<a@x>", "Alertes LinkedIn Job", de, "", "Data Analyst chez Nordwave", datetime.now(UTC).replace(tzinfo=None) - timedelta(days=jours))
    m.page, m.site = page, alertes.site(de)
    return m


def test_ranger_dans_les_offres(s):
    neuves = alertes.ranger(s, _message(LINKEDIN), True)
    o = s.scalars(select(Offre).where(Offre.id.in_(neuves)).order_by(Offre.id)).all()
    assert [(x.entreprise, x.ville, x.famille, x.source) for x in o] == [
        ("Nordwave", "Paris", "data_analyst", "alerte:linkedin"), ("Orange", "Issy-les-Moulineaux", "bi", "alerte:linkedin"), ("Maison Lumen", "Lille", "bi", "alerte:linkedin")]
    assert o[0].score > 60 and o[0].publiee_le and o[0].contrat is None
    assert alertes.ranger(s, _message(LINKEDIN), True) == []  # la même alerte le lendemain n'ajoute rien
    assert alertes.ranger(s, _message(INDEED, "alert@indeed.com", jours=40), True) == []  # trop vieille


def test_l_annonce_entiere_remplace_le_resume(s):
    neuves = alertes.ranger(s, _message(LINKEDIN), True)
    resume = s.get(Offre, neuves[0])
    resume.etat = "favorite"
    niveaux, recherche = profil.lire(s).niveaux(), reglages.lire(s, "recherche")
    entiere, _ = collecte.enregistrer(s, OffreBrute("greenhouse:nordwave", "7", "Data Analyst (H/F)", "Nordwave", "https://x", "CDI. Power BI, SQL et DAX au quotidien.", lieux=["Paris"]), recherche, niveaux)
    assert resume.doublon_de == entiere.id and entiere.doublon_de is None and entiere.etat == "favorite"
    encore, _ = collecte.enregistrer(s, OffreBrute("alerte:indeed", "0a1b", "Data Analyst", "Nordwave", "https://y", lieux=["Paris (75)"]), recherche, niveaux)
    assert encore.doublon_de == entiere.id  # et une alerte de plus ne la remplace pas


def test_les_doublons_suivent_l_annonce_entiere(s):
    niveaux, recherche = profil.lire(s).niveaux(), reglages.lire(s, "recherche")
    a, _ = collecte.enregistrer(s, OffreBrute("alerte:linkedin", "1", "Data Analyst", "Nordwave", "https://a", lieux=["Paris"]), recherche, niveaux)
    b, _ = collecte.enregistrer(s, OffreBrute("alerte:indeed", "2", "Data Analyst", "Nordwave", "https://b", lieux=["Paris"]), recherche, niveaux)
    assert b.doublon_de == a.id
    c, _ = collecte.enregistrer(s, OffreBrute("lever:nordwave", "3", "Data Analyst", "Nordwave", "https://c", "Power BI et SQL, en CDI.", lieux=["Paris"]), recherche, niveaux)
    s.expire_all()
    assert (a.doublon_de, b.doublon_de, c.doublon_de) == (c.id, c.id, None)


def test_un_resume_ne_vaut_pas_une_annonce_lue(s):
    """« Consultant Power BI » : un seul mot connu, et trouvé. La note reste près du seuil des offres fortes."""
    neuves = alertes.ranger(s, _message(LINKEDIN), True)
    o = s.get(Offre, neuves[1])
    assert o.score <= 80 and o.score_detail["plafond"]["raison"] == "seul le résumé est connu"


def test_completer_une_offre_recue(api):
    with ouvrir() as s:
        ident = alertes.ranger(s, _message(LINKEDIN), True)[0]
    avant = api.get(f"/api/offres/{ident}").json()
    assert avant["incomplete"] and avant["source"] == "Alerte LinkedIn" and not avant["competences"]
    assert api.get("/api/offres", params={"etat": "alertes"}).json()["total"] == 3
    texte = "Data Analyst en CDI à Paris. Tu construis des tableaux de bord Power BI, tu écris du SQL et du DAX. Deux ans d'expérience demandés. Snowflake est un plus."
    apres = api.patch(f"/api/offres/{ident}", json={"texte": texte}).json()
    assert not apres["incomplete"] and {"Power BI", "SQL", "DAX"} <= set(apres["acquises"]) and apres["contrat"] == "CDI" and apres["experience_min"] == 2
    assert apres["titre"] == avant["titre"] and apres["entreprise"] == "Nordwave" and apres["url"] == avant["url"]
    assert api.patch(f"/api/offres/{ident}", json={"texte": "trop court"}).status_code == 422
    # Le salaire donné par l'alerte reste, même si le texte collé n'en parle pas.
    with ouvrir() as s:
        autre = alertes.ranger(s, _message(INDEED, "alert@indeed.com"), True)[0]
    apres = api.patch(f"/api/offres/{autre}", json={"texte": texte}).json()
    assert (apres["salaire_min"], apres["salaire_max"], apres["contrat"]) == (38000, 45000, "CDI") and apres["publiee_le"]
    # L'alerte du lendemain ne défait pas ce travail.
    with ouvrir() as s:
        alertes.ranger(s, _message(LINKEDIN), True)
    assert not api.get(f"/api/offres/{ident}").json()["incomplete"]


def test_le_favori_complete_l_offre_recue(api):
    with ouvrir() as s:
        ident = alertes.ranger(s, _message(LINKEDIN), True)[1]
    r = api.post("/api/offres/import", json={"url": "https://www.linkedin.com/jobs/view/4100000002/?trk=abc", "titre": "Consultant Power BI", "entreprise": "Orange", "lieu": "Issy-les-Moulineaux",
                                             "texte": "Consultant Power BI en CDI chez Orange. Modélisation, DAX, SQL, ateliers avec les métiers et formation des utilisateurs."}).json()
    assert r["id"] == ident and not r["nouvelle"]
    assert api.get("/api/offres", params={"q": "orange"}).json()["total"] == 1


# --------------------------------------------------------- toute la chaîne


def _deposer(imap, de, sujet, page, texte="Version texte", masse=True):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Date"], m["Message-ID"] = de, UTILISATEUR, sujet, format_datetime(datetime.now(UTC)), f"<m{len(imap.messages)}@x.test>"
    if masse:
        m["List-Unsubscribe"] = "<https://x.test>"
    m.set_content(texte)
    m.add_alternative(page, subtype="html")
    imap.messages[len(imap.messages) + 1] = m.as_bytes()


@pytest.fixture
def imap(api):
    x = FauxImap()
    api.patch("/api/reglages/courriel", json={"actif": True, "adresse": UTILISATEUR, "securite": "aucune", "imap_hote": "127.0.0.1", "imap_port": x.port, "alertes": True})
    api.put("/api/secrets/courriel_mdp", json={"valeur": MDP})
    yield x
    api.patch("/api/reglages/courriel", json={"actif": False, "alertes": True})
    x.shutdown()


def test_de_la_boite_aux_offres(api, imap):
    _deposer(imap, "Alertes LinkedIn Job <jobalerts-noreply@linkedin.com>", "Data Analyst chez Nordwave et 3 autres postes", LINKEDIN)
    _deposer(imap, "Indeed <alert@indeed.com>", "30 nouvelles offres d'emploi data analyst", INDEED)
    _deposer(imap, "LinkedIn <messages-noreply@linkedin.com>", "Vous connaissez peut-être Claire Martin", RESEAU)
    _deposer(imap, "Une boutique <promo@boutique.test>", "Soldes", "<p>Data Analyst</p><a href='https://www.linkedin.com/jobs/view/4100000077/'>Data Analyst</a>")
    r = api.post("/api/courriels/relever").json()
    assert (r["ok"], r["gardes"], r["offres"]) == (True, 0, 5), r
    assert "5 offres reçues par tes alertes" in r["message"]
    assert api.get("/api/courriels").json()["courriels"] == []  # une alerte n'est pas une réponse
    with ouvrir() as s:
        assert {o.entreprise for o in s.scalars(select(Offre))} == {"Nordwave", "Orange", "Maison Lumen", "Atelier Méridien", "Institut Boréal"}
        assert len(s.scalars(select(Notification).where(Notification.genre == "offre")).all()) == 1  # un seul mot pour tout
    assert api.post("/api/courriels/relever").json()["offres"] == 0


def test_alertes_coupees(api, imap):
    api.patch("/api/reglages/courriel", json={"alertes": False})
    _deposer(imap, "Alertes LinkedIn Job <jobalerts-noreply@linkedin.com>", "Alerte emploi : data analyst", LINKEDIN)
    assert api.post("/api/courriels/relever").json()["offres"] == 0


def test_une_reponse_reste_une_reponse(api, imap):
    """Un site d'emploi transmet aussi les réponses : elles passent avant la lecture des alertes."""
    with ouvrir() as s:
        c = Candidature(entreprise="Nordwave", poste="Data Analyst", statut="envoyee", envoyee_le=datetime.now(UTC).replace(tzinfo=None) - timedelta(days=5))
        s.add(c)
        s.flush()
        ident = c.id
    _deposer(imap, "Nordwave via Indeed <reponse@indeedemail.com>", "Votre candidature chez Nordwave", "<p>x</p>",
             "Bonjour, après étude de votre candidature au poste de Data Analyst, nous avons le regret de ne pas y donner suite. Nordwave")
    r = api.post("/api/courriels/relever").json()
    assert (r["gardes"], r["offres"]) == (1, 0)
    assert api.get(f"/api/candidatures/{ident}").json()["courriels"][0]["categorie"] == "refus"


def test_une_alerte_qui_cite_une_entreprise_suivie_reste_une_alerte(api, imap):
    with ouvrir() as s:
        c = Candidature(entreprise="Nordwave", poste="Data Analyst", statut="envoyee", envoyee_le=datetime.now(UTC).replace(tzinfo=None) - timedelta(days=5))
        s.add(c)
        s.flush()
        ident = c.id
    _deposer(imap, "LinkedIn <jobs-noreply@linkedin.com>", "Data Analyst chez Nordwave et 3 autres postes", LINKEDIN, "Data Analyst chez Nordwave, Paris")
    assert (r := api.post("/api/courriels/relever").json())["gardes"] == 0 and r["offres"] == 3
    assert api.get(f"/api/candidatures/{ident}").json()["courriels"] == []


def test_une_confirmation_n_est_pas_une_offre(api, imap):
    page = "<p>Votre candidature est envoyée</p><a href='https://www.linkedin.com/comm/jobs/view/4100000055/'>Data Analyst</a><p>Nordwave</p><p>Paris, France</p>"
    _deposer(imap, "LinkedIn <jobs-noreply@linkedin.com>", "Votre candidature a été envoyée à Nordwave", page)
    _deposer(imap, "Emploi HelloWork <no-reply@hellowork.com>", "Ta candidature chez Nordwave est bien partie", page)
    assert api.post("/api/courriels/relever").json()["offres"] == 0


def test_pages_pour_creer_une_alerte():
    x = alertes.recherches(["data analyst", "power bi"])
    assert {r["site"] for r in x} >= {"LinkedIn", "Indeed", "HelloWork", "Apec"} and all(len(r["liens"]) == 2 and "{" not in r["liens"][0]["url"] for r in x)


def test_le_filtre_ne_telecharge_que_l_utile():
    garder = traitement._filtre([], {}, UTILISATEUR)
    m = _message("", "jobalerts-noreply@linkedin.com")
    m.masse = True
    assert garder(m) and m.site == "LinkedIn"
    vieux = _message("", "jobalerts-noreply@linkedin.com", jours=60)
    vieux.masse, vieux.sujet = True, "Alerte emploi"
    assert not garder(vieux)
