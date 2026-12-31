"""Premier lancement chez quelqu'un d'autre : la personne fictive se repère, se remplace, et un profil vide ne casse rien."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import profil
from app.db import ouvrir
from app.main import app
from app.modeles import Document, Reglage

PAGES = ["/tableau", "/offres", "/plan", "/cibles", "/candidatures", "/documents", "/revision", "/simulation", "/histoires", "/marche", "/profil", "/reglages", "/questionnaire", "/vitrine/linkedin", "/vitrine/portfolio"]


@pytest.fixture
def api():
    with ouvrir() as s:
        profil.ecrire(s, profil.exemple())
    yield TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})
    with ouvrir() as s:
        s.execute(delete(Document))
        s.execute(delete(Reglage).where(Reglage.cle == "profil"))


def test_la_personne_fictive_se_voit(api):
    assert api.get("/api/profil").json()["exemple"] is True
    assert api.get("/api/tableau").json()["a_faire"][0]["lien"] == "/profil"


def test_partir_d_un_profil_vide(api):
    d = api.post("/api/profil/vierge").json()
    p = d["profil"]
    assert d["exemple"] is False and not any(p["identite"].values()) and not (p["experiences"] or p["projets"] or p["formations"] or p["competences"])
    assert p["groupes"] and p["reponses"] and not any(r["reponse"] for r in p["reponses"])
    assert "Camille" not in str(p) and "Orbite" not in str(p)
    accueil = api.get("/api/tableau").json()
    assert accueil["a_faire"][0]["titre"] == "Remplir ton profil" and accueil["plan"]["dite"] is False
    for page in PAGES:
        assert api.get(f"/api{page}").status_code == 200, page
    for piece in ("cv", "lettre"):
        r = api.post(f"/api/documents/{piece}", json={})
        assert r.status_code == 201 and r.json()["pages"] == 1, (piece, r.text[:200])


def test_un_vrai_profil_n_est_jamais_vide_par_erreur(api):
    p = api.get("/api/profil").json()["profil"]
    p["identite"] |= {"prenom": "Lou", "nom": "Martin", "email": "lou@martin.test"}
    assert api.put("/api/profil", json=p).json()["exemple"] is False
    assert api.post("/api/profil/vierge").status_code == 409
    assert api.get("/api/profil").json()["profil"]["experiences"]
