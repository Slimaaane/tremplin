"""Simulation d'entretien, histoires à raconter et cartes de révision."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import entretien, histoires, profil
from app.competences import PAR_NOM
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature, Histoire, Offre, Reglage, Revision


@pytest.fixture(autouse=True)
def base_vide():
    with ouvrir() as s:
        for table in (Histoire, Revision, Candidature, Offre):
            s.execute(delete(table))
        s.execute(delete(Reglage).where(Reglage.cle.in_(["simulations", "presentation"])))


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


# ------------------------------------------------------------------ cartes


def test_les_cartes_sont_bien_formees():
    q = entretien.questions()
    assert len({x["id"] for x in q}) == len(q) >= 85
    for x in q:
        assert x["question"].strip() and 40 < len(x["reponse"]) < 600 and x["niveau"] in (1, 2, 3), x["id"]
        assert "—" not in x["question"] + x["reponse"], x["id"]
        assert all(t in PAR_NOM for t in x["tags"]), x["id"]
    assert {"Étude de cas", "Excel", "Métier et comportement"} <= {x["theme"] for x in q}


# -------------------------------------------------------------- simulation


@pytest.mark.parametrize(("genre", "nombre"), [("complet", 8), ("rh", 7), ("technique", 6), ("cas", 3)])
def test_une_serie_complete_et_sans_doublon(api, genre, nombre):
    r = api.get(f"/api/simulation?genre={genre}").json()
    ids = [q["id"] for q in r["questions"]]
    assert len(ids) == len(set(ids)) == nombre and r["pour"] is None
    assert all(q["duree_s"] in (90, 120, 300) for q in r["questions"])
    if genre in ("complet", "rh"):
        assert ids[0] == "com_presentation" and ids[-1] == "com_questions"
    if genre == "cas":
        assert {q["theme"] for q in r["questions"]} == {"Étude de cas"}


def test_une_serie_technique_varie_les_themes():
    with ouvrir() as s:
        for graine in range(15):
            q = entretien.simulation(s, "technique", graine=graine)["questions"]
            themes = [x["theme"] for x in q]
            assert max(themes.count(t) for t in themes) <= 2 and "Étude de cas" not in themes and "Métier et comportement" not in themes


def test_la_serie_suit_l_offre(api):
    with ouvrir() as s:
        o = Offre(source="test", ref_externe="sim1", cle_doublon="sim1", titre="Data analyst Excel", entreprise="Tableurs SA", competences=[{"nom": "Excel"}, {"nom": "A/B testing"}])
        s.add(o)
        s.flush()
        c = Candidature(offre_id=o.id, entreprise="Tableurs SA", poste="Data analyst Excel (H/F)")
        s.add(c)
        s.flush()
        ident = c.id
    r = api.get(f"/api/simulation?genre=technique&candidature={ident}").json()
    par_id = {q["id"]: q for q in entretien.questions()}
    utiles = [q for q in r["questions"] if {"Excel", "A/B testing"} & set(par_id[q["id"]]["tags"])]
    assert len(utiles) >= 3 and r["pour"] == {"id": ident, "poste": "Data analyst Excel", "entreprise": "Tableurs SA"}
    r = api.get(f"/api/simulation?genre=rh&candidature={ident}").json()
    assert r["questions"][1]["question"] == "Pourquoi Tableurs SA ?"
    assert api.get("/api/simulation?candidature=99999").status_code == 404


def test_le_bilan_nourrit_les_revisions(api):
    r = api.post("/api/simulations", json={"genre": "technique", "duree_s": 410, "notes": {"sql_joins": 2, "dax_all": 0, "sql_union": 1}, "pour": "Data analyst, Nuage"}).json()
    assert {k: r[0][k] for k in ("total", "bien", "correct", "faible", "duree_s", "pour")} == {"total": 3, "bien": 1, "correct": 1, "faible": 1, "duree_s": 410, "pour": "Data analyst, Nuage"}
    with ouvrir() as s:
        assert s.get(Revision, "sql_joins").niveau == 1 and s.get(Revision, "dax_all").niveau == 0 and s.get(Revision, "sql_union") is None
    api.post("/api/simulations", json={"genre": "cas", "duree_s": 60, "notes": {"cas_turnover": 2}})
    assert [x["genre"] for x in api.get("/api/simulations").json()] == ["cas", "technique"]


def test_un_bilan_faux_est_refuse(api):
    assert api.post("/api/simulations", json={"genre": "cas", "notes": {"inventee": 2}}).status_code == 422
    assert api.post("/api/simulations", json={"genre": "cas", "notes": {}}).status_code == 422
    assert api.post("/api/simulations", json={"genre": "cas", "notes": {"cas_turnover": 3}}).status_code == 422


# --------------------------------------------------------------- histoires


def test_mesurer():
    assert histoires.mesurer("") == {"mots": 0, "duree_s": 0}
    assert histoires.mesurer("J'ai livré 12 rapports, aujourd'hui.")["mots"] == 5
    assert histoires.mesurer("mot " * 300)["duree_s"] == 120


@pytest.mark.parametrize(("texte", "titre"), [
    ("Suivi d'indicateurs clés dans Power BI : absentéisme, turnover", "Suivi d'indicateurs clés dans Power BI"),
    ("Développement d'une application (Django, PostgreSQL) : 4 rôles", "Développement d'une application"),
    ("Recueil du besoin, formation des utilisateurs", "Recueil du besoin"),
    ("Une ligne simple.", "Une ligne simple"),
])
def test_titre_tire_du_cv(texte, titre):
    assert histoires._titre(texte) == titre


def test_les_propositions_viennent_du_profil(api):
    r = api.get("/api/histoires").json()
    corpus = profil.par_defaut().corpus()
    assert r["histoires"] == [] and r["pretes"] == 0 and r["propositions"]
    for x in r["propositions"]:
        assert all(ligne in corpus for ligne in x["action"].split("\n")), x["titre"]


def test_une_histoire_de_bout_en_bout(api):
    source = api.get("/api/histoires").json()["propositions"][0]
    r = api.post("/api/histoires", json={"titre": source["titre"], "source": source["source"], "action": source["action"], "themes": ["reussite", "inconnu"]}).json()
    h = r["histoires"][0]
    assert h["manque"] == ["situation", "tache", "resultat"] and h["themes"] == ["reussite"] and r["pretes"] == 0 and r["id"] == h["id"]
    assert source["source"] not in {x["source"] for x in r["propositions"]}
    assert next(t for t in r["themes"] if t["cle"] == "reussite")["n"] == 0  # incomplète : pas encore comptée
    corps = {"titre": "Le tableau des absences", "source": h["source"], "situation": "Un client perdait une journée par mois.", "tache": "Je devais automatiser le suivi.", "action": "J'ai modélisé les absences.", "resultat": "Le suivi se met à jour seul.", "themes": ["client", "reussite"]}
    r = api.put(f"/api/histoires/{h['id']}", json=corps).json()
    assert r["histoires"][0]["manque"] == [] and r["pretes"] == 1 and r["histoires"][0]["themes"] == ["reussite", "client"]
    assert [t["cle"] for t in r["themes"] if t["n"]] == ["reussite", "client"]
    assert api.delete(f"/api/histoires/{h['id']}").json()["histoires"] == []
    assert api.put("/api/histoires/9999", json=corps).status_code == 404
    assert api.post("/api/histoires", json={"titre": "  "}).status_code == 422


def test_la_presentation_part_du_profil_puis_devient_la_tienne(api):
    p = api.get("/api/histoires").json()["presentation"]
    assert p["a_ecrire"] and p["texte"] == profil.par_defaut().reponse("presentation")
    p = api.put("/api/histoires/presentation", json={"texte": " Bonjour, je m'appelle Camille. "}).json()["presentation"]
    assert not p["a_ecrire"] and p["texte"] == "Bonjour, je m'appelle Camille." and p["mots"] == 4
    assert api.put("/api/histoires/presentation", json={"texte": ""}).json()["presentation"]["a_ecrire"]


def test_la_fiche_commence_par_la_presentation(api):
    c = api.post("/api/candidatures", json={"entreprise": "Nuage", "poste": "Data Analyst"}).json()
    questions = api.post(f"/api/candidatures/{c['id']}/fiche", json={"ia": False}).json()["questions"]
    assert [q["id"] for q in questions[:2]] == ["com_presentation", "com_pourquoi_nous"]


def test_exercices_dax_coherents(api):
    """Aucune colonne ni mesure inventée : chaque référence existe dans le modèle affiché à côté de l'énoncé."""
    d = api.get("/api/dax").json()
    modele = {t["nom"]: set(t["colonnes"]) for t in d["tables"]}
    ids = [e["id"] for e in d["exercices"]]
    assert ids[0] == "ca" and len(ids) == len(set(ids)) >= 12
    assert [e["niveau"] for e in d["exercices"]] == sorted(e["niveau"] for e in d["exercices"])
    for e in d["exercices"]:
        code = e["solution"]
        assert re.match(r"[^\n=]+ =", code) and code.count("(") == code.count(")") and code.count("[") == code.count("]"), e["id"]
        for table, colonne in re.findall(r"(\w+)\[(\w+)\]", code):
            assert colonne in modele[table], (e["id"], table, colonne)
        assert set(re.findall(r"(?<!\w)\[([^\]]+)\]", code)) <= {"CA"}, e["id"]
        for table in re.findall(r"\b(?:ALL|SUMX|COUNTROWS)\((?:\s*)(\w+)[,)]", code):
            assert table in modele, (e["id"], table)
        assert all(e[k].strip() for k in ("titre", "enonce", "indice", "pourquoi"))
