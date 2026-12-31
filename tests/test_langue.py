"""Langue du dossier : français par défaut, anglais au choix, et rien de perdu en passant de l'une à l'autre."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.analyse import intitule
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature, Document, Offre


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


@pytest.fixture
def anglaise(api):
    """Une annonce en anglais, et sa candidature encore vide."""
    texte = "As a BI Engineer, you will build Power BI dashboards, write SQL and DAX, and work with our business teams. " * 6
    with ouvrir() as s:
        o = Offre(source="test", ref_externe="langue-en", url="", titre="BI Engineer", entreprise="Brightwave", etat="nouvelle", active=True, score=80, langue="en", famille="bi",
                  description=texte, description_html="", competences=[{"nom": n, "poids": 1, "categorie": k} for n, k in (("Power BI", "BI"), ("SQL", "Langages"), ("DAX", "BI"))], score_detail={})
        s.add(o)
        s.flush()
        ident = o.id
    c = api.post("/api/candidatures", json={"offre_id": ident}).json()
    yield c["id"], ident
    api.patch("/api/reglages/cv", json={"langue": "fr"})
    with ouvrir() as s:
        s.execute(delete(Document).where(Document.offre_id == ident))
        s.delete(s.get(Candidature, c["id"]))
        s.flush()
        s.execute(delete(Offre).where(Offre.id == ident))


def _pieces(c: dict) -> dict:
    return {d["type"]: d for d in c["documents"] if d["id"] in (c["cv_id"], c["lettre_id"])}


def test_francais_meme_pour_une_annonce_en_anglais(api, anglaise):
    c = api.post(f"/api/candidatures/{anglaise[0]}/preparer", json={}).json()
    assert c["langue"] == "fr" and {d["langue"] for d in _pieces(c).values()} == {"fr"} and c["offre"]["langue"] == "en"
    assert "Bonjour" in c["message"]["corps"]
    lettre = api.get(f"/api/documents/{c['lettre_id']}").json()["contenu"]
    assert lettre["salutation"] == "Madame, Monsieur," and lettre["blocs"][0]["texte"].startswith("Votre offre")
    assert "Bonjour" in api.get(f"/api/candidatures/{c['id']}/message", params={"type": "relance"}).json()["corps"]


def test_changer_la_langue_sans_rien_perdre(api, anglaise):
    ident = anglaise[0]
    fr = api.post(f"/api/candidatures/{ident}/preparer", json={}).json()
    api.patch(f"/api/candidatures/{ident}", json={"message": {"sujet": "Mon objet", "corps": "Bonjour, un mot à moi."}})
    en = api.post(f"/api/candidatures/{ident}/langue", json={"langue": "en"}).json()
    assert en["langue"] == "en" and {d["langue"] for d in _pieces(en).values()} == {"en"} and "Bonjour" not in en["message"]["corps"]
    assert "Dear" in api.get(f"/api/documents/{en['lettre_id']}").json()["contenu"]["salutation"]
    assert any("un mot à moi" in e["detail"] for e in en["evenements"])  # ton message retouché reste dans le journal
    refait = api.post(f"/api/candidatures/{ident}/preparer", json={"lettre": False}).json()
    assert _pieces(refait)["cv"]["langue"] == "en"  # refaire garde la langue choisie
    retour = api.post(f"/api/candidatures/{ident}/langue", json={"langue": "fr"}).json()
    assert (retour["cv_id"], retour["lettre_id"]) == (fr["cv_id"], fr["lettre_id"])  # la version déjà faite est reprise, pas refaite
    encore = api.post(f"/api/candidatures/{ident}/langue", json={"langue": "fr"}).json()
    assert len(encore["documents"]) == len(retour["documents"]) and len(encore["evenements"]) == len(retour["evenements"])
    assert api.post(f"/api/candidatures/{ident}/langue", json={"langue": "de"}).status_code == 422


def test_reglage_suivre_l_annonce(api, anglaise):
    assert api.patch("/api/reglages/cv", json={"langue": "de"}).status_code == 422
    assert api.patch("/api/reglages/cv", json={"langue": "offre"}).json()["langue"] == "offre"
    assert api.post(f"/api/candidatures/{anglaise[0]}/preparer", json={}).json()["langue"] == "en"
    assert api.post("/api/documents/cv", json={"offre_id": anglaise[1], "langue": "fr"}).json()["langue"] == "fr"  # un choix explicite passe avant
    assert api.post("/api/documents/cv", json={}).json()["langue"] == "fr"  # le CV de base reste en français


def test_parenthese_coupee_dans_l_intitule():
    assert intitule("LLM Engineer — Post-Training (Remote - France)") == "LLM Engineer — Post-Training"
    assert intitule("Data Analyst (Power BI)") == "Data Analyst (Power BI)"
