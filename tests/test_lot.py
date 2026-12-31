"""Dossiers de toutes les favorites : les bonnes offres, une erreur n'arrête rien, et rien n'est envoyé."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app import candidatures
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature, Document, Notification, Offre


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


@pytest.fixture
def offres():
    """Quatre favorites à traiter ou non, et une offre qui n'est pas favorite."""
    def une(nom: str, **c) -> Offre:
        return Offre(**({"source": "test", "ref_externe": f"lot-{nom}", "url": "", "titre": "Data Analyst H/F", "entreprise": nom, "etat": "favorite", "active": True, "score": 70, "langue": "fr",
                         "famille": "data_analyst", "description": "Vous maîtrisez Power BI et SQL. " * 30, "description_html": "", "competences": [], "score_detail": {}} | c))
    with ouvrir() as s:
        s.execute(delete(Notification))
        lot = [une("Nordwave", score=60), une("Lumen", score=90), une("Fermée", active=False), une("Reçue", source="alerte:LinkedIn", description="Data Analyst chez Reçue"), une("Simple", etat="vue")]
        s.add_all(lot)
        s.flush()
        ids = {o.entreprise: o.id for o in lot}
    yield ids
    with ouvrir() as s:
        for c in s.scalars(select(Candidature).where(Candidature.offre_id.in_(ids.values()))):
            s.delete(c)
        s.execute(delete(Document).where(Document.offre_id.in_(ids.values())))
        s.execute(delete(Offre).where(Offre.id.in_(ids.values())))
        s.execute(delete(Notification))


def test_quelles_favorites(offres):
    with ouvrir() as s:
        libres, resumes = candidatures.favorites_sans_dossier(s)
        assert [o.entreprise for o in libres] == ["Lumen", "Nordwave"] and resumes == 1  # la meilleure d'abord


def test_une_erreur_n_arrete_pas_les_suivantes(offres, monkeypatch):
    faits = []

    def faux(s, c, options):
        if c.entreprise == "Lumen":
            raise RuntimeError("LaTeX absent")
        faits.append(c.entreprise)

    monkeypatch.setattr(candidatures, "preparer", faux)
    with ouvrir() as s:
        ids = candidatures.reserver_lot(s)
        assert candidatures.reserver_lot(s) == []  # un seul lot à la fois
    candidatures.preparer_lot(ids)
    assert faits == ["Nordwave"] and candidatures.lot["echecs"] == ["Lumen"] and candidatures.lot["fait"] == 2 and not candidatures.lot["en_cours"]
    with ouvrir() as s:
        ouvertes = list(s.scalars(select(Candidature).where(Candidature.offre_id.in_(offres.values()))))
        assert [(c.entreprise, c.statut) for c in ouvertes] == [("Nordwave", "a_preparer")]  # rien d'à moitié fait pour Lumen, et rien d'envoyé
        assert s.scalar(select(Notification.titre)) == "Dossier prêt à relire : Nordwave"


def test_api_lot(api, offres, monkeypatch):
    monkeypatch.setattr(candidatures, "preparer", lambda s, c, options: None)
    monkeypatch.setattr("app.api.candidatures.threading.Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: target(*args)})())
    d = api.get("/api/candidatures/lot").json()
    assert (d["possibles"], d["resumes"], d["en_cours"]) == (2, 1, False)
    d = api.post("/api/candidatures/lot").json()
    assert (d["possibles"], d["fait"], d["total"], d["echecs"]) == (0, 2, 2, [])
    assert api.post("/api/candidatures/lot").json()["en_cours"] is False  # plus rien à faire


def test_les_favorites_hors_criteres_s_affichent(api, offres):
    with ouvrir() as s:
        s.get(Offre, offres["Nordwave"]).contrat = "Stage"
    vus = {o["entreprise"] for o in api.get("/api/offres", params={"etat": "favorites", "criteres": True}).json()["offres"]}
    assert {"Nordwave", "Lumen"} <= vus and "Simple" not in vus
