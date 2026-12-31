"""Entreprises suivies, programmes, candidatures spontanées et messages prêts à relire."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app import cibles, config, db, profil, registre, reglages, stats, suivi
from app.config import maintenant
from app.cv import lettre, messages
from app.cv.adaptation import Options
from app.main import app
from app.modeles import Candidature, Cible, Notification, Offre
from app.sources import base


@pytest.fixture(autouse=True)
def base_vide():
    with db.ouvrir() as s:
        for table in (Cible, Candidature, Offre, Notification):
            s.execute(delete(table))


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


def _offre(s, entreprise, titre="Data Analyst", score=70, **k):
    n = f"{entreprise}-{titre}-{score}"
    o = Offre(source="test", ref_externe=n, titre=titre, entreprise=entreprise, famille="data_analyst", contrat="CDI", region="11", pays="FR", ville="Paris", score=score,
              cle_doublon=f"{profil.cle_entreprise(entreprise)}|{profil.cle(titre)}|paris", **k)
    s.add(o)
    s.flush()
    return o


# ---------------------------------------------------------------- entreprises


@pytest.mark.parametrize(("nom", "attendu"), [("Groupe SII SAS", "sii"), ("SII", "sii"), ("Lagardère", "lagardere"), ("fifty-five", "fifty five"), ("Groupe", "groupe")])
def test_cle_entreprise(nom, attendu):
    assert profil.cle_entreprise(nom) == attendu


def test_suggestions(s):
    for score in (90, 85, 80):
        _offre(s, "Nuage Data", f"Data Analyst {score}", score)
    _offre(s, "Petit Studio", score=60)
    _offre(s, "Jobgether", score=99)
    _offre(s, "Déjà Suivie", score=95)
    _offre(s, "Fermée", score=95, active=False)
    cibles.creer(s, "Deja suivie")
    suivi.creer(s, _offre(s, "En Cours", score=95))
    noms = [x["nom"] for x in cibles.suggestions(s)]
    assert noms.index("Nuage Data") < noms.index("Petit Studio")
    assert not {"Jobgether", "Déjà Suivie", "Fermée", "En Cours"} & set(noms)
    nuage = next(x for x in cibles.suggestions(s) if x["nom"] == "Nuage Data")
    assert nuage["offres"] == 3 and nuage["score"] == 90 and nuage["metiers"] == ["Data analyst"] and nuage["ville"] == "Paris"


def test_suivre_une_fois(api):
    a = api.post("/api/cibles", json={"nom": "Groupe Nuage"}).json()
    b = api.post("/api/cibles", json={"nom": "nuage", "site": "nuage.test/emploi"}).json()
    assert a["id"] == b["id"] and b["site"] == "https://nuage.test/emploi" and b["etat"] == "a_contacter"
    assert api.post("/api/cibles", json={"nom": "   "}).status_code == 422
    autre = api.post("/api/cibles", json={"nom": "Autre"}).json()
    assert api.patch(f"/api/cibles/{autre['id']}", json={"nom": "Nuage SAS"}).status_code == 409


def test_page_carrieres_connue(s):
    reglages.ecrire(s, "entreprises", [{"nom": "Nuage", "type": "teamtailor", "slug": "nuage", "actif": True}])
    assert cibles.creer(s, "Nuage").site == "https://nuage.teamtailor.com"


def test_vie_d_une_entreprise(api):
    with db.ouvrir() as s:
        _offre(s, "Nuage", "Data Analyst Senior", 40)
        _offre(s, "Nuage", "Data Analyst", 82)
    e = api.post("/api/cibles", json={"nom": "Nuage"}).json()
    assert [o["score"] for o in e["offres_liste"]] == [82, 40] and e["dans_criteres"] == 2 and e["score"] == 82
    adresse = f"/api/cibles/{e['id']}"

    e = api.patch(adresse, json={"etat": "contactee"}).json()
    assert e["journal"][0]["texte"] == "Contactée" and e["action"] and e["relance_le"] and not e["echue"]
    e = api.patch(adresse, json={"contacts": [{"nom": "Claire Morel", "role": "Recrutement", "email": "claire@nuage.test"}], "notes": "Vue au forum"}).json()
    assert e["contacts_liste"][0]["nom"] == "Claire Morel" and e["contacts"] == 1 and e["notes"] == "Vue au forum"
    e = api.post(adresse + "/journal", json={"texte": "Appel de dix minutes"}).json()
    assert [j["texte"] for j in e["journal"]] == ["Appel de dix minutes", "Contactée", "Entreprise suivie"]
    assert api.patch(adresse, json={"relance_le": "bientôt"}).status_code == 422

    e = api.patch(adresse, json={"etat": "ecartee"}).json()
    assert e["relance_le"] is None and e["action"] == ""
    assert api.post("/api/cibles", json={"nom": "NUAGE"}).json()["etat"] == "a_contacter"
    assert api.delete(adresse).json() == {"ok": True} and api.get(adresse).status_code == 404


def test_rappel_a_la_date(s):
    e = cibles.creer(s, "Nuage")
    e.action, e.relance_le = "Envoyer mon CV à Claire", maintenant() - timedelta(hours=1)
    ecartee = cibles.creer(s, "Brume")
    ecartee.etat, ecartee.relance_le = "ecartee", maintenant() - timedelta(hours=1)
    s.flush()
    assert suivi.verifier_echeances(s)["entreprises"] == 1
    suivi.verifier_echeances(s)
    rappels = list(s.scalars(select(Notification).where(Notification.cle.like("cible:%"))))
    assert len(rappels) == 1 and "Nuage" in rappels[0].titre and rappels[0].texte == "Envoyer mon CV à Claire"  # une seule fois
    tache = next(x for x in stats.tableau_de_bord(s)["a_faire"] if x["type"] == "entreprise")
    assert tache["titre"] == "Nuage" and tache["detail"] == "Envoyer mon CV à Claire" and tache["lien"] == f"/entreprises/{e.id}"


def test_agenda_et_liens_croises(api):
    with db.ouvrir() as s:
        o = _offre(s, "Nuage").id
    assert api.get(f"/api/offres/{o}").json()["cible"] is None
    e = api.post("/api/cibles", json={"nom": "Nuage"}).json()
    api.patch(f"/api/cibles/{e['id']}", json={"action": "Appeler", "relance_le": "2027-03-01T09:00:00Z"})
    assert api.get("/api/agenda").json()["entreprises"] == [{"id": e["id"], "nom": "Nuage", "action": "Appeler", "relance_le": "2027-03-01T09:00:00Z"}]
    assert api.get(f"/api/offres/{o}").json()["cible"] == e["id"]
    c = api.post("/api/candidatures", json={"offre_id": o}).json()
    assert c["cible"] == e["id"] and c["spontanee"] is False
    assert api.get("/api/cibles").json()["cibles"][0]["candidatures"] == 1


# ----------------------------------------------------------------- programmes


def test_reperes_complets():
    """Chaque programme a une adresse officielle, des dates lisibles et une mise en garde."""
    d = json.loads((config.SEED / "programmes.json").read_text(encoding="utf-8"))
    assert date.fromisoformat(d["releve_le"])
    assert len({p["id"] for p in d["programmes"]}) == len(d["programmes"])
    for p in d["programmes"]:
        assert p["url"].startswith("https://") and p["attention"] and p["conditions"] and p["etapes"]
        assert not (p["ouvre"] and p["ferme"]) or p["ouvre"] < p["ferme"]
    for x in d["a_surveiller"]:
        assert x["url"].startswith("https://") and x["entreprise"] and x["note"]


@pytest.mark.parametrize(("jour", "etat", "jours"), [("2027-01-10", "bientot", 8), ("2027-01-18", "ouvert", 56), ("2027-03-15", "ouvert", 0), ("2027-03-16", "ferme", None)])
def test_etat_d_un_programme(s, jour, etat, jours):
    orange = next(p for p in cibles.programmes(s, date.fromisoformat(jour)) if p["entreprise"] == "Orange")
    assert (orange["etat"], orange["jours"]) == (etat, jours)


def test_suivre_un_programme(s, monkeypatch):
    fixe = [{"id": "x", "entreprise": "Nuage", "nom": "Graduate", "url": "https://nuage.test", "ouvre": None, "ferme": None}]
    jour = datetime.now(config.FUSEAU).date()

    def programme(**dates):
        monkeypatch.setattr(cibles, "_reperes", lambda: {"programmes": [fixe[0] | {k: v.isoformat() for k, v in dates.items()}]})
        return cibles.suivre_programme(s, "x")

    e = programme(ouvre=jour + timedelta(days=20), ferme=jour + timedelta(days=60))
    assert "ouverture" in e.action and e.relance_le.date() == jour + timedelta(days=20)
    e = programme(ouvre=jour - timedelta(days=5), ferme=jour + timedelta(days=30))
    assert "avant le" in e.action and e.relance_le.date() == jour + timedelta(days=25)
    e = programme(ouvre=jour - timedelta(days=5), ferme=jour + timedelta(days=2))
    assert e.relance_le.date() == jour + timedelta(days=1)  # jamais un rappel déjà passé
    assert programme().relance_le.date() == jour + timedelta(days=30)
    assert s.query(Cible).filter_by(cle="nuage").count() == 1
    assert cibles.suivre_programme(s, "inconnu") is None


# ------------------------------------------------------------ registre public

REPONSE = {"results": [
    {"siren": "111111111", "nom_complet": "NUAGE CONSEIL", "siege": {"libelle_commune": "ISSY-LES-MOULINEAUX", "code_postal": "92130", "adresse": "1 RUE DU TEST"}, "activite_principale": "62.02A",
     "categorie_entreprise": "PME", "tranche_effectif_salarie": "12", "date_creation": "2015-03-01", "etat_administratif": "A", "finances": {"2023": {"ca": 100}, "2024": {"ca": 250}}},
    {"siren": "222222222", "nom_complet": "NUAGE", "siege": {"libelle_commune": "PARIS 9"}, "activite_principale": "70.10Z", "categorie_entreprise": "GE", "tranche_effectif_salarie": "51",
     "date_creation": "1990-01-01", "etat_administratif": "A", "finances": None},
    {"siren": "333333333", "nom_complet": "NUAGE FERMEE", "siege": {}, "etat_administratif": "C"},
]}


def test_registre(monkeypatch):
    appels = []
    monkeypatch.setattr(base, "json_de", lambda c, url, **p: appels.append((url, p)) or REPONSE)
    grande, petite = registre.chercher("nuage")
    assert (grande["siren"], grande["ville"], grande["effectif"], grande["categorie"], grande["ca"]) == ("222222222", "Paris", "2\u202f000 à 4\u202f999 salariés", "Grande entreprise", None)
    assert (petite["ville"], petite["activite"], petite["creation"], petite["ca"]) == ("Issy-les-Moulineaux", "Conseil et programmation informatiques", "2015", {"annee": "2024", "montant": 250})
    assert appels == [(registre.ADRESSE, {"q": "nuage", "page": 1, "per_page": 10})]  # le nom, rien d'autre
    assert registre.lire("111111111")["nom"] == "NUAGE CONSEIL"
    for mauvais in ("999999999", "12", "abcdefghi"):
        with pytest.raises(base.ErreurSource):
            registre.lire(mauvais)
    with pytest.raises(base.ErreurSource):
        registre.chercher("ab")


def test_rattacher_au_registre(api, monkeypatch):
    monkeypatch.setattr(base, "json_de", lambda c, url, **p: REPONSE)
    e = api.post("/api/cibles", json={"nom": "Nuage"}).json()
    assert [x["siren"] for x in api.get(f"/api/cibles/{e['id']}/registre").json()] == ["222222222", "111111111"]
    e = api.put(f"/api/cibles/{e['id']}/registre", json={"siren": "111111111"}).json()
    assert e["fiche"]["nom"] == "NUAGE CONSEIL" and e["ville"] == "Issy-les-Moulineaux" and any(x["nom"] == "Fiche officielle" for x in e["liens"])
    assert api.put(f"/api/cibles/{e['id']}/registre", json={"siren": "1"}).status_code == 422
    assert api.put(f"/api/cibles/{e['id']}/registre", json={"siren": "999999999"}).status_code == 409


def test_activites_completes():
    """Les 88 divisions officielles, sans trou."""
    absentes = {"04", "34", "40", "44", "48", "54", "57", "67", "76", "83", "89"}
    assert set(registre.ACTIVITES) == {f"{i:02d}" for i in range(1, 100)} - absentes


# --------------------------------------------------- candidature spontanée


def test_candidature_spontanee(api):
    e = api.post("/api/cibles", json={"nom": "Nuage"}).json()
    api.patch(f"/api/cibles/{e['id']}", json={"contacts": [{"nom": "Claire Morel", "email": "claire@nuage.test"}]})
    c = api.post(f"/api/cibles/{e['id']}/spontanee", json={"poste": "Data Analyst"}).json()
    assert c["spontanee"] and c["statut"] == "a_preparer" and c["envoyee_le"] is None and c["email_contact"] == "claire@nuage.test" and c["cible"] == e["id"]
    assert api.post(f"/api/cibles/{e['id']}/spontanee", json={"poste": "data analyst"}).json()["id"] == c["id"]
    assert api.post(f"/api/cibles/{e['id']}/spontanee", json={"poste": "Développeur BI"}).json()["id"] != c["id"]

    c = api.post(f"/api/candidatures/{c['id']}/preparer", json={}).json()
    d = api.get(f"/api/documents/{c['lettre_id']}").json()
    assert d["contenu"]["objet"] == "Objet : candidature spontanée, Data Analyst"
    assert "candidature spontanée pour un poste de Data Analyst chez Nuage" in d["contenu"]["blocs"][0]["texte"] and "Votre offre" not in json.dumps(d["contenu"], ensure_ascii=False)
    assert c["message"]["sujet"].startswith("Candidature spontanée Data Analyst") and "Votre offre" not in c["message"]["corps"]
    relance = api.get(f"/api/candidatures/{c['id']}/message", params={"type": "relance"}).json()["corps"]
    assert "candidature spontanée" in relance and "recrutement est toujours en cours" not in relance


def test_lettre_ordinaire_inchangee(exemple):
    o = Offre(titre="Data Analyst", entreprise="Nuage", langue="fr", famille="data_analyst", competences=[], description="")
    assert lettre.lettre(exemple, o, Options())["objet"] == "Objet : candidature au poste de Data Analyst"
    assert "spontanée" not in json.dumps(lettre.lettre(exemple, o, Options()), ensure_ascii=False)


# ------------------------------------------------------------------- messages


@pytest.mark.parametrize("langue", ["fr", "en"])
@pytest.mark.parametrize("genre", list(messages.GENRES))
def test_tous_les_messages(exemple, genre, langue):
    x = messages.Sujet("Nuage", "Data Analyst (H/F)", datetime(2027, 1, 12, 9), "2027-02", (datetime(2027, 1, 14, 9, 30), "visio"), 42000, date(2027, 1, 5))
    m = messages.rediger(exemple, genre, x, langue)
    texte = m["sujet"] + "\n" + m["corps"]
    assert "Nuage" in texte or "Data Analyst" in texte
    assert not re.search(r"None|\{|\}|  |\(H/F\)|—|’", texte) and len(m["corps"]) > 60
    assert m["limite"] is None or len(m["corps"]) <= m["limite"]


@pytest.mark.parametrize("entreprise", ["Nuage", "Unibail-Rodamco-Westfield", "Direction interministérielle du numérique et des données publiques", "X" * 150])
@pytest.mark.parametrize("postule", [None, datetime(2027, 1, 12, 9)])
@pytest.mark.parametrize("langue", ["fr", "en"])
def test_invitation_tient_dans_linkedin(exemple, entreprise, postule, langue):
    m = messages.rediger(exemple, "invitation", messages.Sujet(entreprise, "Consultant Data et Business Intelligence", postule), langue)
    assert len(m["corps"]) <= messages.LIMITE_INVITATION or entreprise.startswith("X" * 100)
    if not postule and langue == "fr":
        assert len(m["corps"]) <= messages.LIMITE_INVITATION


def test_message_selon_le_contexte(exemple):
    exemple = exemple.model_copy(deep=True)
    next(r for r in exemple.reponses if r.id == "disponibilite").reponse = "Septembre 2027"
    x = messages.Sujet("Nuage", "Data Analyst", None, "2027-02", (datetime(2027, 1, 14, 9, 30), "visio"), 42000, date(2027, 1, 5))
    assert "un début en février 2027. Je suis disponible à partir de septembre 2027" in messages.rediger(exemple, "debut", x)["corps"]
    assert "jeudi 14 janvier à 10 h 30, en visio" in messages.rediger(exemple, "confirmation", x)["corps"]  # heure de Paris
    assert "42 000 €" in messages.rediger(exemple, "negociation", x)["corps"]
    assert "mardi 12 janvier" in messages.rediger(exemple, "delai", x)["corps"]
    x.aujourd_hui = date(2027, 1, 9)  # un samedi : une semaine plus tard tombe un samedi, on dit lundi
    assert "lundi 18 janvier" in messages.rediger(exemple, "delai", x)["corps"]
    x.salaire_cible, x.entretien = 0, None
    assert "[le montant que tu vises]" in messages.rediger(exemple, "negociation", x)["corps"]
    assert "[jour et heure]" in messages.rediger(exemple, "confirmation", x)["corps"]


def test_messages_proposes_selon_le_statut(api):
    assert set(messages.PAR_STATUT) == set(suivi.STATUTS)
    c = api.post("/api/candidatures", json={"entreprise": "Nuage", "poste": "Data Analyst"}).json()
    assert [m["genre"] for m in c["modeles"]][:2] == ["debut", "invitation"]
    c = api.post(f"/api/candidatures/{c['id']}/statut", json={"statut": "proposition"}).json()
    assert [m["genre"] for m in c["modeles"]] == ["delai", "negociation", "acceptation", "decliner"]
    for m in c["modeles"]:
        assert api.get(f"/api/candidatures/{c['id']}/message", params={"type": m["genre"]}).json()["corps"]
    assert api.get(f"/api/candidatures/{c['id']}/message", params={"type": "poeme"}).status_code == 422


def test_noter_un_message_envoye_ailleurs(api):
    c = api.post("/api/candidatures", json={"entreprise": "Nuage", "poste": "Data Analyst"}).json()
    c = api.post(f"/api/candidatures/{c['id']}/journal", json={"titre": "Invitation LinkedIn envoyée", "detail": "À Claire Morel"}).json()
    assert (c["evenements"][0]["titre"], c["evenements"][0]["detail"]) == ("Invitation LinkedIn envoyée", "À Claire Morel") and c["statut"] == "a_preparer"


def test_message_depuis_une_entreprise(api):
    e = api.post("/api/cibles", json={"nom": "Nuage"}).json()
    assert [m["genre"] for m in e["messages"]] == ["invitation", "recruteur", "equipe", "cooptation"]
    m = api.get(f"/api/cibles/{e['id']}/message", params={"genre": "invitation"}).json()
    assert "Nuage" in m["corps"] and "j'ai postulé" not in m["corps"] and m["limite"] == 200
    c = api.post(f"/api/cibles/{e['id']}/spontanee", json={"poste": "Data Analyst"}).json()
    api.post(f"/api/candidatures/{c['id']}/statut", json={"statut": "envoyee"})
    assert "j'ai postulé au poste de Data Analyst" in api.get(f"/api/cibles/{e['id']}/message", params={"genre": "invitation"}).json()["corps"]
