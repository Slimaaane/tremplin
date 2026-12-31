"""Le plan mois par mois : dates, étapes comptées toutes seules, étapes cochées à la main."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app import cibles, coffre, plan, profil, reglages, suivi
from app.config import maintenant
from app.db import ouvrir
from app.main import app
from app.modeles import Candidature, Cible, Document, Entretien, Histoire, Notification, Offre, Reglage


@pytest.fixture(autouse=True)
def base_vide():
    with ouvrir() as s:
        for table in (Entretien, Cible, Histoire, Document, Candidature, Offre, Notification):
            s.execute(delete(table))
        s.execute(delete(Reglage).where(Reglage.cle.in_(["plan", "simulations", "presentation", "profil"])))
        _dispo(s, "Septembre 2027")


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


def _dispo(s, texte):
    p = profil.lire(s)
    next(r for r in p.reponses if r.id == "disponibilite").reponse = texte
    profil.ecrire(s, p)


def _tache(p, ident):
    return next(t for ph in p["phases"] for t in ph["taches"] if t["id"] == ident)


# ------------------------------------------------------------------- dates


def test_les_phases_jusqu_a_septembre():
    dates = [(p.cle, a.isoformat(), b.isoformat()) for p, a, b in plan.periodes(date(2026, 12, 29), date(2027, 9, 1))]
    assert dates == [("bases", "2026-12-29", "2027-01-31"), ("reseau", "2027-02-01", "2027-03-31"), ("vague", "2027-04-01", "2027-06-30"), ("signer", "2027-07-01", "2027-08-31")]


@pytest.mark.parametrize("mois", range(1, 15))
def test_les_phases_se_suivent_toujours(mois):
    depart = date(2026, 12, 29)
    fin = plan._mois_avant(depart, -mois)
    dates = plan.periodes(depart, fin)
    assert len(dates) == 4 and dates[0][1] == depart and dates[-1][2] == max(fin - timedelta(days=1), dates[-1][1])
    for (_, a, b), (_, c, _d) in zip(dates, dates[1:], strict=False):
        assert a <= b <= c <= b + timedelta(days=1)


@pytest.mark.parametrize(("jour", "phase"), [("2026-12-29", "bases"), ("2027-02-01", "reseau"), ("2027-04-15", "vague"), ("2027-08-31", "signer"), ("2027-10-02", "signer")])
def test_la_phase_du_jour(s, jour, phase):
    plan._ecrire(s, plan._garde(s) | {"depart": "2026-12-29"})
    p = plan.construire(s, date.fromisoformat(jour))
    # Une fois la date passée, « septembre 2027 » est derrière nous : le plan vise les trois mois qui viennent.
    if jour < "2027-09":
        assert p["phase"] == phase and p["disponible"]["dire"] == "septembre 2027"


@pytest.mark.parametrize(("texte", "attendu", "dite"), [("Septembre 2027", "2027-09-01", True), ("Immédiatement", "2027-03-01", True), ("", "2027-09-01", False), ("à discuter", "2027-09-01", False)])
def test_la_date_visee(s, texte, attendu, dite):
    _dispo(s, texte)
    fin, venue = plan.cible_date(s, date(2026, 12, 29))
    assert (fin.isoformat(), venue) == (attendu, dite)


def test_un_programme_se_range_ou_il_ferme(s):
    p = plan.construire(s, date(2026, 12, 29))
    par_phase = {t["id"]: ph["cle"] for ph in p["phases"] for t in ph["taches"] if t["id"].startswith("programme-")}
    assert par_phase == {"programme-louis-vuitton-horizons-2027": "bases", "programme-orange-graduate-2027": "reseau"}
    assert p["prochaines"][0]["id"] == "programme-louis-vuitton-horizons-2027"  # la première échéance passe devant
    assert "programme-louis-vuitton-horizons-2027" not in {t["id"] for ph in plan.construire(s, date(2027, 1, 20))["phases"] for t in ph["taches"]}


# ----------------------------------------------------------------- comptage


def test_ce_que_tremplin_compte_seul(s):
    p = plan.construire(s, date(2026, 12, 29))
    assert not _tache(p, "courriel")["fait"] and _tache(p, "entreprises")["n"] == 0 and _tache(p, "envois")["n"] == 0
    assert _tache(p, "linkedin")["auto"] is False and "septembre 2027" in _tache(p, "linkedin")["detail"]
    reglages.modifier(s, "courriel", {"actif": True})
    coffre.ecrire("ft_id", "x")
    coffre.ecrire("ft_secret", "y")
    for i in range(11):
        cibles.creer(s, f"Entreprise {i}")
    cibles.changer_etat(cibles.trouver(s, "Entreprise 3"), "contactee")
    cibles.changer_etat(cibles.trouver(s, "Entreprise 4"), "ecartee")
    c, _ = suivi.creer(s, entreprise="Entreprise 3", poste="Data Analyst", spontanee=True)
    suivi.changer_statut(s, c, "envoyee")
    p = plan.construire(s)
    try:
        assert _tache(p, "courriel")["fait"] and (_tache(p, "sources")["n"], _tache(p, "sources")["fait"]) == (1, False)
        assert _tache(p, "entreprises")["fait"] and _tache(p, "contacts")["n"] == 1 and _tache(p, "spontanees")["n"] == 1 and _tache(p, "envois")["n"] == 1
        assert [(m["cle"], m["fait"]) for m in p["semaine"]["mesures"]][:2] == [("candidatures", 1), ("contacts", 1)]
        assert _tache(p, "relances")["fait"]
        c.relance_le = maintenant() - timedelta(days=1)
        t = _tache(plan.construire(s), "relances")
        assert not t["fait"] and t["detail"].startswith("1 à faire")
    finally:
        reglages.modifier(s, "courriel", {"actif": False})
        coffre.effacer("ft_id")
        coffre.effacer("ft_secret")


def test_une_candidature_tranche_le_programme(s):
    c, _ = suivi.creer(s, entreprise="Orange SA", poste="Graduate Program")
    suivi.changer_statut(s, c, "envoyee")
    assert _tache(plan.construire(s, date(2027, 2, 1)), "programme-orange-graduate-2027")["fait"]


# ----------------------------------------------------------------- à la main


def test_cocher_ecarter_ajouter(api):
    p = api.get("/api/plan").json()
    avant = p["total"]
    assert p["disponible"]["dire"] == "septembre 2027" and not _tache(p, "linkedin")["fait"]
    p = api.put("/api/plan/taches/linkedin", json={"etat": "fait"}).json()
    assert _tache(p, "linkedin")["fait"] and p["faites"] >= 1
    p = api.put("/api/plan/taches/pl300", json={"etat": "ecartee"}).json()
    assert _tache(p, "pl300")["ecartee"] and p["total"] == avant - 1 and "pl300" not in {t["id"] for t in p["prochaines"]}
    p = api.put("/api/plan/taches/pl300", json={"etat": ""}).json()
    assert not _tache(p, "pl300")["ecartee"] and p["total"] == avant
    p = api.post("/api/plan/taches", json={"phase": "reseau", "titre": " Aller au salon Data & IA "}).json()
    mienne = next(t for ph in p["phases"] for t in ph["taches"] if t["perso"])
    assert mienne["titre"] == "Aller au salon Data & IA" and mienne["phase"] == "reseau"
    api.put(f"/api/plan/taches/{mienne['id']}", json={"etat": "fait"})
    p = api.delete(f"/api/plan/taches/{mienne['id']}").json()
    assert p["total"] == avant and not any(t["perso"] for ph in p["phases"] for t in ph["taches"])
    assert api.delete("/api/plan/taches/linkedin").status_code == 404
    assert api.put("/api/plan/taches/inconnue", json={"etat": "fait"}).status_code == 404
    assert api.post("/api/plan/taches", json={"phase": "reseau", "titre": "  "}).status_code == 422


def test_la_premiere_phase_garde_son_depart(s):
    plan._ecrire(s, plan._garde(s) | {"depart": "2026-12-29"})
    assert plan.construire(s, date(2027, 1, 20))["phases"][0]["debut"] == "2026-12-29"


def test_l_accueil_montre_la_prochaine_etape(api):
    r = api.get("/api/tableau").json()["plan"]
    assert r["phase"] and r["total"] > r["faites"] and len(r["prochaines"]) == 3 and r["disponible"] == "septembre 2027"


def test_les_rappels_du_plan(s):
    assert plan.prevenir(s, date(2027, 1, 13)) == 0  # jamais ouvert : silence
    plan._ecrire(s, plan._garde(s) | {"depart": "2026-12-29"})
    assert plan.prevenir(s, date(2027, 1, 5)) == 0
    assert plan.prevenir(s, date(2027, 1, 13)) == 1 and plan.prevenir(s, date(2027, 1, 14)) == 0  # une seule fois
    assert plan.prevenir(s, date(2027, 2, 1)) == 1
    titres = list(s.scalars(select(Notification.titre).order_by(Notification.id)))
    assert titres == ["Décider pour le programme Louis Vuitton", "Ton plan : te faire connaître"]


def test_un_programme_ecarte_ne_rappelle_pas(s):
    plan._ecrire(s, plan._garde(s) | {"depart": "2026-12-29"})
    plan.marquer(s, "programme-louis-vuitton-horizons-2027", "ecartee")
    assert plan.prevenir(s, date(2027, 1, 13)) == 0
