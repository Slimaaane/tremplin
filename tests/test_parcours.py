"""Parcours complet par l'API : offre, dossier, envoi, réponse, relance, exports."""

import io
import re
import zipfile
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import pytest
from fastapi.testclient import TestClient
from faux_serveurs import MDP, UTILISATEUR, FauxImap, FauxSmtp

from app import profil, reglages, suivi
from app.config import maintenant
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature

ANNONCE = """Data Analyst Power BI (H/F)
Entreprise : Maison Lumen
Lieu : Paris 9e

Maison Lumen recherche un data analyst en CDI pour son équipe BI.
Vos missions : construire des tableaux de bord Power BI, écrire des mesures DAX, interroger PostgreSQL en SQL,
fiabiliser la qualité des données avec les métiers et suivre les KPI de vente.
Profil : 2 ans d'expérience, SQL, Power BI, DAX, Python apprécié. La connaissance de Snowflake est un plus.
Télétravail 2 jours par semaine. Salaire : 40 000 à 46 000 € brut par an.
Contact : recrutement@maisonlumen.test
"""


@pytest.fixture(scope="module")
def api():
    with TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"}) as c:
        yield c


@pytest.fixture(scope="module")
def boites(api):
    imap, smtp = FauxImap(), FauxSmtp()
    r = api.patch("/api/reglages/courriel", json={
        "actif": True, "adresse": UTILISATEUR, "securite": "aucune", "imap_hote": "127.0.0.1", "imap_port": imap.port, "smtp_hote": "127.0.0.1", "smtp_port": smtp.port})
    assert r.status_code == 200, r.text
    assert api.put("/api/secrets/courriel_mdp", json={"valeur": MDP}).json()["courriel_mdp"] is True
    yield imap, smtp
    smtp.fermer()
    imap.shutdown()


@pytest.fixture(scope="module")
def offre(api):
    r = api.post("/api/offres/import", json={"texte": ANNONCE})
    assert r.status_code == 201, r.text
    return r.json()


def test_protection_contre_les_autres_sites(api):
    assert api.get("/api/tableau", headers={"Host": "pirate.example"}).status_code == 403
    assert api.get("/api/tableau", headers={"Origin": "https://pirate.example"}).status_code == 403
    assert api.post("/api/offres/collecte", headers={"X-Tremplin": ""}).status_code == 403
    assert api.post("/api/offres/collecte", headers={"Origin": "null"}).status_code == 403
    assert api.get("/api/tableau", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    r = api.get("/api/tableau", headers={"Origin": "http://localhost:8420"})
    assert r.status_code == 200 and "frame-ancestors 'self'" in r.headers["content-security-policy"]


def test_pas_de_lecture_hors_de_l_interface(api):
    for chemin in ("/../app/config.py", "/%2e%2e/%2e%2e/pyproject.toml", "/..%2f..%2fpyproject.toml"):
        assert "tremplin\"" not in api.get(chemin).text


def test_import_par_texte(api, offre):
    d = api.get(f"/api/offres/{offre['id']}").json()
    assert (d["titre"], d["entreprise"], d["ville"], d["contrat"]) == ("Data Analyst Power BI", "Maison Lumen", "Paris", "CDI")
    assert d["salaire_min"] == 40000 and d["experience_min"] == 2 and d["teletravail"] == "hybride"
    assert d["email_contact"] == "recrutement@maisonlumen.test"
    assert d["score"] >= 85 and "Snowflake" in d["manquantes"]
    assert api.get("/api/offres", params={"q": "lumen power", "etat": "importees"}).json()["total"] == 1


def test_parcours_complet(api, boites, offre):
    imap, smtp = boites
    c = api.post("/api/candidatures", json={"offre_id": offre["id"]}).json()
    assert api.post("/api/candidatures", json={"offre_id": offre["id"]}).json()["id"] == c["id"]  # jamais deux fois

    c = api.post(f"/api/candidatures/{c['id']}/preparer", json={}).json()
    assert c["cv_id"] and c["lettre_id"] and "Maison Lumen" in c["message"]["corps"]
    cv = api.get(f"/api/documents/{c['cv_id']}").json()
    assert cv["pages"] == 1 and re.fullmatch(r"CV_[A-Z]+_\w+_Data_Analyst_Power_BI_Maison_Lumen\.pdf", cv["fichier"])
    assert cv["analyse"]["couverture"] == cv["analyse"]["atteignable"] and [x["nom"] for x in cv["analyse"]["absentes"]] == ["Snowflake"]
    assert "Snowflake" not in cv["latex"]
    assert api.get(f"/api/documents/{c['cv_id']}/fichier.pdf").content.startswith(b"%PDF")
    assert api.get(f"/api/documents/{c['cv_id']}/apercu.png", params={"largeur": 300}).content.startswith(b"\x89PNG")

    r = api.post(f"/api/candidatures/{c['id']}/envoyer", json={"type": "candidature", "a": "recrutement@maisonlumen.test", **c["message"], "pieces": [c["cv_id"], c["lettre_id"]]})
    assert r.status_code == 200, r.text
    c, parti = r.json(), smtp.recus[-1]
    assert c["statut"] == "envoyee" and c["canal"] == "email" and c["relance_le"]
    assert [p.get_filename() for p in parti.walk() if p.get_filename()] == [cv["fichier"], cv["fichier"].replace("CV_", "Lettre_", 1)]

    date = format_datetime(datetime.now(UTC))
    imap.deposer("Claire Morel <claire.morel@maisonlumen.test>", "Re: votre message", "Bonjour,\nSeriez-vous disponible mardi pour un échange téléphonique de 30 minutes ?\nClaire", date, parti["Message-ID"])
    imap.deposer("Offres du jour <alertes@jobs.example>", "Alerte emploi : 12 nouvelles offres", "Data analyst à Paris", date, List_Unsubscribe="<https://x>")
    imap.deposer("Maman <maman@example.test>", "Dimanche", "On mange à midi, bisous", date)
    r = api.post("/api/courriels/relever")
    assert r.status_code == 200 and r.json()["gardes"] == 1, r.text
    assert not any("STORE" in x.upper() or x.upper().startswith("SELECT") for x in imap.commandes)  # lecture seule
    m = api.get("/api/courriels").json()["courriels"][0]
    assert m["categorie"] == "entretien" and m["statut_propose"] == "entretien" and m["candidature"]["id"] == c["id"] and not m["traite"]
    assert api.get(f"/api/candidatures/{c['id']}").json()["statut"] == "envoyee"  # rien ne change sans validation
    api.post(f"/api/courriels/{m['id']}/decision", json={})
    c = api.get(f"/api/candidatures/{c['id']}").json()
    assert c["statut"] == "entretien" and c["premiere_reponse_le"] and c["relance_le"] is None
    assert api.post("/api/courriels/relever").json()["gardes"] == 0  # pas de doublon au passage suivant
    titres = [n["titre"] for n in api.get("/api/notifications").json()["notifications"]]
    assert "Maison Lumen te propose un échange" in titres

    demain = (datetime.now(UTC) + timedelta(hours=20)).isoformat()
    c = api.post(f"/api/candidatures/{c['id']}/entretiens", json={"debut": demain, "type": "telephone", "lieu": "06 00 00 00 00"}).json()
    assert len(c["entretiens"]) == 1
    ics = api.get("/api/agenda/tremplin.ics").text
    assert "SUMMARY:Appel Maison Lumen\\, Data Analyst Power BI" in ics and all(len(x.encode()) <= 75 for x in ics.split("\r\n"))
    f = api.post(f"/api/candidatures/{c['id']}/fiche", json={}).json()
    assert f["preuves"] and any(e["nom"] == "Snowflake" and e["proche"] == "PostgreSQL" for e in f["ecarts"]) and len(f["questions"]) >= 8


def test_reponse_collee_et_refus(api):
    c = api.post("/api/candidatures", json={"entreprise": "Atelier Nova", "poste": "Analyste BI", "statut": "envoyee", "canal": "linkedin"}).json()
    m = api.post("/api/courriels/coller", json={"de": "rh@ateliernova.test", "sujet": "Votre candidature", "corps": "Bonjour, nous ne donnerons pas suite à votre candidature. Cordialement."}).json()
    assert m["categorie"] == "refus" and m["candidature"]["id"] == c["id"]
    api.post(f"/api/courriels/{m['id']}/decision", json={"statut": "refusee"})
    assert api.get(f"/api/candidatures/{c['id']}").json()["statut"] == "refusee"


def test_mauvais_mot_de_passe_explique(api, boites):
    api.put("/api/secrets/courriel_mdp", json={"valeur": "faux"})
    r = api.post("/api/courriels/tester").json()
    api.put("/api/secrets/courriel_mdp", json={"valeur": MDP})
    assert not r["ok"] and "refusé" in r["lecture"] and "refusé" in r["envoi"]
    assert api.post("/api/courriels/tester").json()["ok"]


def test_relances_et_silence(api):
    a = api.post("/api/candidatures", json={"entreprise": "Alpha", "poste": "Data Analyst", "statut": "envoyee"}).json()
    b = api.post("/api/candidatures", json={"entreprise": "Beta", "poste": "Data Analyst", "statut": "envoyee"}).json()
    with ouvrir() as s:
        for ident, jours in ((a["id"], 8), (b["id"], 40)):
            c = s.get(Candidature, ident)
            c.envoyee_le = c.creee_le = maintenant() - timedelta(days=jours)
            c.relance_le = c.envoyee_le + timedelta(days=7)
    with ouvrir() as s:
        bilan = suivi.verifier_echeances(s)
    assert bilan["relances"] == 1 and bilan["sans_reponse"] == 1
    with ouvrir() as s:
        suivi.verifier_echeances(s)
    notifs = [n["titre"] for n in api.get("/api/notifications").json()["notifications"]]
    assert notifs.count("Relance à faire : Alpha") == 1  # une seule fois
    assert api.get(f"/api/candidatures/{b['id']}").json()["statut"] == "sans_reponse"
    m = api.get(f"/api/candidatures/{a['id']}/message", params={"type": "relance"}).json()
    assert "Relance candidature Data Analyst" in m["sujet"]
    assert api.post(f"/api/candidatures/{a['id']}/relancee", json={"detail": "LinkedIn"}).json()["statut"] == "relancee"


def test_annuler_un_changement(api):
    c = api.post("/api/candidatures", json={"entreprise": "Omicron", "poste": "Analyste BI", "statut": "envoyee"}).json()
    refusee = api.post(f"/api/candidatures/{c['id']}/statut", json={"statut": "refusee"}).json()
    assert refusee["close_le"] and refusee["relance_le"] is None
    retour = api.post(f"/api/candidatures/{c['id']}/annuler").json()
    assert (retour["statut"], retour["envoyee_le"], retour["relance_le"], retour["close_le"], retour["premiere_reponse_le"]) == ("envoyee", c["envoyee_le"], c["relance_le"], None, None)
    assert "Refusée" not in [e["titre"] for e in retour["evenements"]]
    api.delete(f"/api/candidatures/{c['id']}")


def test_relances_groupees_et_reponse_en_attente(api):
    ids = [api.post("/api/candidatures", json={"entreprise": n, "poste": "Analyste BI", "statut": "envoyee"}).json()["id"] for n in ("Gamma", "Delta", "Epsilon", "Zeta")]
    with ouvrir() as s:
        for ident in ids:
            c = s.get(Candidature, ident)
            c.envoyee_le = c.creee_le = maintenant() - timedelta(days=9)
            c.relance_le = c.envoyee_le + timedelta(days=7)
    refus = api.post("/api/courriels/coller", json={"corps": "Bonjour, nous ne donnerons pas suite à votre candidature. Cordialement", "candidature_id": ids[3]}).json()
    assert refus["categorie"] == "refus" and not refus["traite"]
    assert [c["id"] for c in api.get("/api/candidatures").json() if c["a_lire"]] == [ids[3]]
    a_relancer = {c["id"] for c in api.get("/api/agenda").json()["relances"]}
    assert set(ids[:3]) <= a_relancer and ids[3] not in a_relancer  # une réponse à lire suspend la relance
    with ouvrir() as s:
        suivi.verifier_echeances(s)
    with ouvrir() as s:
        suivi.verifier_echeances(s)
    titres = [n["titre"] for n in api.get("/api/notifications").json()["notifications"]]
    assert titres.count("3 relances à faire") == 1 and not any("Gamma" in t for t in titres)
    for ident in ids:
        api.delete(f"/api/candidatures/{ident}")


def test_tableau_et_exports(api):
    t = api.get("/api/tableau").json()
    assert t["compteurs"]["envoyees"] >= 4 and t["compteurs"]["entretiens"] == 1 and t["entonnoir"][0]["nb"] >= t["entonnoir"][1]["nb"] >= t["entonnoir"][2]["nb"]
    z = zipfile.ZipFile(io.BytesIO(api.get("/api/export/powerbi.zip").content))
    faits = z.read("tremplin_powerbi/fait_candidatures.csv").decode("utf-8-sig").splitlines()
    assert len(faits) == t["compteurs"]["envoyees"] + 1
    entreprises = {x.split(";")[0] for x in z.read("tremplin_powerbi/dim_entreprise.csv").decode("utf-8-sig").splitlines()[1:]}
    assert {x.split(";")[2] for x in faits[1:]} <= entreprises  # aucune clé orpheline
    assert "Maison Lumen" in api.get("/api/export/candidatures.csv").text
    assert api.get("/api/marche", params={"region": False}).json()["total"] >= 1


def test_secrets_jamais_renvoyes(api):
    assert MDP not in api.get("/api/reglages").text
    assert api.put("/api/secrets/autre_chose", json={"valeur": "x"}).status_code == 404


def test_domicile_repris_du_profil(s):
    p = profil.lire(s)
    for ville in ("Lyon (69)", "Lille (59)"):  # il suit le profil, même après un autre changement de réglage
        p.identite.ville = ville
        profil.ecrire(s, p)
        assert reglages.lire(s, "recherche")["domicile"] == ville[:-5]
        reglages.modifier(s, "recherche", {"seuil_alerte": 80})
    assert reglages.modifier(s, "recherche", {"domicile": "Nantes"})["domicile"] == "Nantes"


def test_reglages_controles(api):
    assert api.patch("/api/reglages/collecte", json={"intervalle_h": "six"}).status_code == 422
    assert api.patch("/api/reglages/notifications", json={"heure_resume": "25:99"}).status_code == 422
    assert api.patch("/api/reglages/recherche", json={"domicile": "Atlantide"}).status_code == 422
    assert api.patch("/api/reglages/suivi", json={"relance_jours": 5, "inconnu": 1}).json()["relance_jours"] == 5


def test_modification_du_cv(api, offre):
    d = api.post("/api/documents/cv", json={"offre_id": offre["id"], "gabarit": "sobre"}).json()
    contenu = {**d["contenu"], "titre": "Data Analyst & BI : 100 % SQL_"}
    d2 = api.patch(f"/api/documents/{d['id']}", json={"contenu": contenu}).json()
    assert r"100~\%" in d2["latex"] and d2["pages"] == 1
    r = api.patch(f"/api/documents/{d['id']}", json={"latex": d2["latex"].replace(r"\begin{document}", r"\begin{document}\commandeinconnue")})
    assert r.status_code == 422 and r.json()["ligne"]
    assert api.get(f"/api/documents/{d['id']}").json()["latex"] == d2["latex"]  # l'erreur n'a rien abîmé
    assert api.delete(f"/api/documents/{d['id']}").json()["ok"]


def test_refaire_garde_le_style(api):
    c = api.post("/api/candidatures", json={"entreprise": "Atelier Rive", "poste": "Data Analyst"}).json()
    premier = api.post(f"/api/candidatures/{c['id']}/preparer", json={"gabarit": "sobre", "lettre": False}).json()["cv_id"]
    second = api.post(f"/api/candidatures/{c['id']}/preparer", json={"lettre": False}).json()["cv_id"]
    d = api.get(f"/api/documents/{second}").json()
    assert second != premier and d["gabarit"] == "sobre" and d["analyse"]["options"]["disponibilite"] is True


def test_import_par_lien_d_un_outil_connu(api, monkeypatch):
    """Greenhouse n'affiche rien sans JavaScript : l'offre vient de son API, et reste dans « Ajoutées par moi »."""
    from app.sources import ats

    fiche = {"id": 123, "title": "Data Analyst Power BI", "absolute_url": "https://job-boards.greenhouse.io/lumen/jobs/123", "location": {"name": "Paris, France"},
             "content": "&lt;p&gt;Power BI, SQL et DAX pour une équipe de six personnes.&lt;/p&gt;", "first_published": "2026-12-20T10:00:00Z"}
    monkeypatch.setattr(ats, "json_de", lambda c, url, **p: {"jobs": [fiche]})
    r = api.post("/api/offres/import", json={"url": "https://job-boards.greenhouse.io/lumen/jobs/123?utm_source=x"}).json()
    assert r["nouvelle"] and (r["titre"], r["entreprise"]) == ("Data Analyst Power BI", "Lumen")
    assert api.post("/api/offres/import", json={"url": "https://job-boards.greenhouse.io/lumen/jobs/123"}).json() == r | {"nouvelle": False}
    assert r["id"] in [o["id"] for o in api.get("/api/offres?etat=importees").json()["offres"]]
    assert api.delete(f"/api/offres/{r['id']}").status_code == 409  # elle reviendrait à la collecte suivante : on la masque


def test_corriger_une_offre(api, offre):
    """La correction change le score et suit dans la candidature déjà ouverte."""
    c = api.post("/api/candidatures", json={"offre_id": offre["id"]}).json()
    avant = api.get(f"/api/offres/{offre['id']}").json()
    d = api.patch(f"/api/offres/{offre['id']}", json={"titre": "Analyste BI", "entreprise": "Atelier Nord", "lieu": "Lille", "contrat": "CDI"}).json()
    assert (d["titre"], d["entreprise"], d["ville"]) == ("Analyste BI", "Atelier Nord", "Lille")
    assert d["score"] < avant["score"]  # Lille est hors de la région choisie
    c = api.get(f"/api/candidatures/{c['id']}").json()
    assert (c["poste"], c["entreprise"]) == ("Analyste BI", "Atelier Nord")


def test_mise_a_niveau_de_la_base(api):
    """Une base créée par une version précédente reçoit les nouvelles colonnes, données gardées."""
    from sqlalchemy import text

    from app import db

    with db.moteur.begin() as c:
        c.execute(text("ALTER TABLE offres DROP COLUMN manuelle"))
        avant = c.execute(text("SELECT count(*) FROM offres")).scalar()
    db.creer_tables()
    with db.moteur.begin() as c:
        assert c.execute(text("SELECT count(*), sum(manuelle) FROM offres")).one() == (avant, 0)


def test_offres_jeunes_diplomes_et_debut(api):
    """Une annonce qui vise les jeunes diplômés et donne une date : pastilles, comparaison et filtres."""
    with ouvrir() as s:
        p = profil.lire(s)
        avant = p.reponse("disponibilite")
        next(r for r in p.reponses if r.id == "disponibilite").reponse = "Septembre 2099"
        profil.ecrire(s, p)
    texte = """Data Analyst BI (H/F)\nEntreprise : Atelier Boréal\nLieu : Paris\n\nCDI. Jeunes diplômés acceptés, on vous forme à notre modèle de données et à Power BI.
Vos missions : tableaux de bord Power BI, requêtes SQL, suivi des indicateurs avec les métiers.\nPrise de poste : février 2099."""
    x = api.post("/api/offres/import", json={"texte": texte}).json()
    o = api.get(f"/api/offres/{x['id']}").json()
    assert o["debut"] == {"dire": "Février 2099", "vite": False, "etat": "tot"} and o["disponible"] == "septembre 2099"
    assert o["jeunes"].startswith("Jeunes diplômés acceptés")
    ids = lambda **f: [y["id"] for y in api.get("/api/offres", params={"q": "boreal", **f}).json()["offres"]]  # noqa: E731
    assert ids(jeunes=True) == [x["id"]] and ids(compatible=True) == [] and ids() == [x["id"]]
    api.delete(f"/api/offres/{x['id']}")
    with ouvrir() as s:
        p = profil.lire(s)
        next(r for r in p.reponses if r.id == "disponibilite").reponse = avant
        profil.ecrire(s, p)


def test_relecture_des_offres_en_base(api):
    """Mise à jour de Tremplin : les offres lues avec d'anciennes règles sont relues une fois, sans toucher au reste."""
    from app import collecte
    from app.modeles import Offre

    x = api.post("/api/offres/import", json={"texte": "Data Analyst (H/F)\nEntreprise : Relecture\nLieu : Paris\n\nCDI. Poste ouvert aux jeunes diplômés. Power BI et SQL.\nPrise de poste : mars 2099."}).json()
    with ouvrir() as s:
        o = s.get(Offre, x["id"])
        o.version, o.debut, o.jeunes, o.etat, o.competences = 0, None, None, "favorite", []
    assert collecte.reanalyser(lot=2) >= 1
    assert collecte.reanalyser() == 0  # une seule fois
    with ouvrir() as s:
        o = s.get(Offre, x["id"])
        assert (o.debut, o.etat, o.version) == ("2099-03", "favorite", collecte.VERSION) and "jeunes diplômés" in o.jeunes
        assert {"Power BI", "SQL"} <= {k["nom"] for k in o.competences}
        s.delete(o)


def test_teamtailor():
    """Flux public d'un site carrières Teamtailor : lieu, salaire annuel, stage, et lien vers le formulaire."""
    import httpx

    from app.sources import ats

    def annonce(ident, titre, **fiche):
        return {"id": f"u-{ident}", "title": titre, "url": f"https://acme.teamtailor.com/jobs/{ident}-x", "date_published": "2026-12-08T17:35:10+01:00", "content_html": "<p>Power BI et SQL</p>",
                "_jobposting": {"identifier": {"value": str(ident)}, "employmentType": "FULL_TIME", "jobLocation": [{"address": {"addressLocality": "Paris", "addressCountry": "FR"}}]} | fiche}

    paie = {"currency": "EUR", "value": {"unitText": "YEAR", "minValue": "38000", "maxValue": "42000"}}
    flux = {"items": [annonce(11, "Data Analyst (H/F)", baseSalary=paie), annonce(12, "Stage Data Analyst", employmentType="INTERN", jobLocation=[]), annonce(13, "Comptable"),
                      annonce(14, "Data Engineer", baseSalary={"currency": "EUR", "value": {"unitText": "DAY", "minValue": "300"}}, jobLocationType="TELECOMMUTE")]}
    vues = []
    c = httpx.Client(transport=httpx.MockTransport(lambda r: vues.append(str(r.url)) or httpx.Response(200, json=flux)))
    lues, offres = ats.lire(c, {"type": "teamtailor", "slug": "acme", "nom": "Acme"}, set(), {})
    assert vues == ["https://acme.teamtailor.com/jobs.json"] and lues == 4 and [o.ref for o in offres] == ["11", "12", "14"]
    a, b, d = offres
    assert (a.salaire_min, a.salaire_max, a.lieux, a.pays, a.contrat, a.source) == (38000, 42000, ["Paris"], "FR", "", "teamtailor:acme") and a.url_postuler.endswith("/11-x/applications/new")
    assert b.contrat == "stage" and b.pays is None and (d.salaire_min, d.teletravail) == (None, "remote")
    assert ats.reconnaitre_adresse("https://acme.teamtailor.com/jobs/11-x") == ("teamtailor", "acme") and ats.reconnaitre_adresse("https://app.teamtailor.com/login") is None
