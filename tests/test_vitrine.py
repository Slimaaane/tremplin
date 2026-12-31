"""Textes LinkedIn et portfolio : rien d'inventé, rien de privé par défaut, rien de dangereux dans la page."""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import delete

from app import profil, reglages
from app.db import ouvrir
from app.main import app
from app.modeles import Reglage
from app.vitrine import adresse, disponibilite, linkedin, periode, portfolio


@pytest.fixture
def api():
    return TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"})


@pytest.fixture(autouse=True)
def propre():
    with ouvrir() as s:
        s.execute(delete(Reglage).where(Reglage.cle.in_(["portfolio", "profil"])))
    for f in (portfolio.dossier() / "images").glob("*"):
        f.unlink()


def _image(taille=(900, 500), forme="PNG", **options) -> bytes:
    t = io.BytesIO()
    Image.new("RGB", taille, "#257de0").save(t, forme, **options)
    return t.getvalue()


# ---------------------------------------------------------------- LinkedIn


@pytest.mark.parametrize("langue", ["fr", "en"])
def test_textes_linkedin(s, langue):
    p = profil.lire(s)
    d = linkedin.textes(s, p, langue)
    assert d["titres"] and all(20 < len(t) <= 220 for t in d["titres"]) and len(set(d["titres"])) == len(d["titres"])
    assert 300 < len(d["infos"]) <= 2600 and "None" not in d["infos"] and "\n\n\n" not in d["infos"]
    assert all(len(e["texte"]) <= 2000 and len(e["poste"]) <= 100 for e in d["experiences"])
    # Aucun chiffre qui ne soit pas dans le profil.
    corpus = p.corpus()
    for nombre in re.findall(r"\d[\d\u202f\u00a0 ,.]*\d|\d", " ".join([*d["titres"], d["infos"], *[e["texte"] for e in d["experiences"]]])):
        assert nombre.strip(" ,.") in corpus.replace("\\u202f", "\u202f").replace("\\u00a0", "\u00a0"), nombre
    assert p.identite.telephone not in d["infos"] or not p.identite.telephone


def test_les_notions_restent_de_cote(s):
    p = profil.lire(s)
    p.competences.append(profil.Competence(nom="Looker Studio", groupe="bi", niveau=1))
    d = linkedin.textes(s, p)
    assert "Looker Studio" not in d["competences"] and "Looker Studio" in d["notions"]
    niveaux = {c.nom: c.niveau for c in p.competences}
    rangs = [niveaux[n] for n in d["competences"]]
    assert rangs == sorted(rangs, reverse=True)  # d'abord ce qui sert en entreprise


def test_une_competence_de_projet_n_est_pas_prêtee_a_l_entreprise(s):
    p = profil.lire(s)
    p.experiences = [profil.Experience(id="x", poste=profil.Texte(fr="Data Analyst"), entreprise="Nordwave", debut="2025-09", points=[profil.Point(fr="Rapports", tags=["Power BI", "Data visualisation"])])]
    p.competences = [profil.Competence(nom="Power BI", groupe="bi", niveau=3), profil.Competence(nom="Plotly", groupe="bi", niveau=2, cles=["Data visualisation"])]
    assert linkedin.textes(s, p)["experiences"][0]["competences"] == ["Power BI"]


def test_e_mail_seulement_si_demande(s):
    p = profil.lire(s)
    p.identite.email = "prenom.nom@example.test"
    assert "example.test" not in linkedin.textes(s, p)["infos"]
    assert "ou prenom.nom@example.test" in linkedin.textes(s, p, email=True)["infos"]


def test_profil_presque_vide(s):
    d = linkedin.textes(s, profil.Profil())
    assert d["titres"] == [""] or all(len(t) <= 220 for t in d["titres"])
    assert d["experiences"] == [] and d["competences"] == []


@pytest.mark.parametrize(("reponse", "fr", "en"), [
    ("Septembre 2027", "Disponible en septembre 2027", "Available from September 2027"), ("en août 2027.", "Disponible en août 2027", "Available from August 2027"),
    ("Immédiate", "", ""), ("", "", ""), ("Septembre", "", ""), ("bientôt 2027", "", ""),
])
def test_disponibilite(reponse, fr, en):
    p = profil.Profil(reponses=[profil.Reponse(id="disponibilite", question="?", reponse=reponse)])
    assert (disponibilite(p, "fr"), disponibilite(p, "en")) == (fr, en)


@pytest.mark.parametrize(("debut", "fin", "attendu"), [("2024-06", "2024-08", "juin - août 2024"), ("2024-11", "2025-01", "nov. 2024 - janv. 2025"), ("2024", "2025", "2024 - 2025"), ("2024", "2024", "2024")])
def test_periode(debut, fin, attendu):
    assert periode(debut, fin, "fr") == attendu


@pytest.mark.parametrize(("lien", "attendu"), [
    ("github.com/x", "https://github.com/x"), ("https://x.test/a?b=1", "https://x.test/a?b=1"), ("javascript:alert(1)", ""), ("data:text/html,x", ""), ("mon site", ""), ("", ""), ("  www.x.fr ", "https://www.x.fr"),
])
def test_adresse(lien, attendu):
    assert adresse(lien) == attendu


# --------------------------------------------------------------- portfolio


def test_page_sans_rien_d_exterieur(s):
    h = portfolio.page(s)
    assert h.startswith("<!doctype html>") and "<script" not in h and "javascript:" not in h
    assert not re.findall(r"""(?:src|url)\s*[=(]\s*["']?(?:https?:)?//""", h)  # ni police, ni image, ni mouchard venus d'ailleurs
    p = profil.lire(s)
    assert p.nom_complet() in h and h.count("<article") >= 4
    for prive in (p.identite.telephone, p.identite.email, p.identite.ville):
        assert not prive or prive not in h


def test_page_echappe_le_profil(s):
    p = profil.lire(s)
    p.projets[0].nom.fr = "<img src=x onerror=alert(1)>"
    p.projets[0].lien = "javascript:alert(1)"
    p.projets[0].actif = True
    profil.ecrire(s, p)
    portfolio.ecrire(s, portfolio.Reglages(intro='"><script>alert(2)</script>', fiches=[portfolio.Fiche(id=p.projets[0].id, question="<b>gras</b>")]))
    h = portfolio.page(s)
    assert "<img src=x" not in h and "<script" not in h and "<b>gras" not in h and "&lt;b&gt;gras" in h and "javascript:" not in h


def test_ordre_langue_et_e_mail(s):
    p = profil.lire(s)
    p.identite.email = "prenom.nom@example.test"
    profil.ecrire(s, p)
    a, b = p.projets[0].id, p.projets[1].id
    portfolio.ecrire(s, portfolio.Reglages(langue="en", email=True, couleur="vert", fiches=[portfolio.Fiche(id=b), portfolio.Fiche(id=a), portfolio.Fiche(id=b), portfolio.Fiche(id="disparu")]))
    r = portfolio.lire(s)
    assert [f.id for f in r.fiches] == [b, a]  # ni doublon, ni projet supprimé
    h = portfolio.page(s)
    assert '<html lang="en">' in h and "mailto:prenom.nom@example.test" in h and portfolio.COULEURS["vert"][0] in h and "Projets</h2>" not in h
    assert h.index(p.projets[1].nom.en or p.projets[1].nom.fr) < h.rindex(p.projets[0].nom.en or p.projets[0].nom.fr)


def test_frise_sans_debordement(s):
    p = profil.lire(s)
    f = portfolio.frise(p, "fr", date(2026, 12, 29))
    barres = [x for lot in f["lignes"].values() for x in lot]
    assert barres and all(0 <= x["gauche"] < 100 and 0 < x["largeur"] and x["gauche"] + x["largeur"] <= 100.02 for x in barres)
    for lot in f["lignes"].values():
        assert [x["gauche"] for x in lot] == sorted(x["gauche"] for x in lot) and all(x["place"] >= 0 for x in lot)
    assert portfolio.frise(profil.Profil(), "fr", date(2026, 12, 29)) is None
    assert portfolio.page(s, jour=date(2030, 1, 1))  # un contrat jamais refermé ne casse pas la page


def test_image_nettoyee(s):
    p = profil.lire(s)
    exif = Image.Exif()
    exif[0x010F], exif[0x8825] = "AppareilSecret", {1: "N", 2: (48.0, 56.0, 0.0)}
    portfolio.poser_image(p.projets[0].id, _image((4000, 3000), "JPEG", exif=exif, comment=b"commentaire secret"))
    f = portfolio.chemin_image(p.projets[0].id)
    octets = f.read_bytes()
    assert b"AppareilSecret" not in octets and b"secret" not in octets
    with Image.open(f) as im:
        assert im.format == "WEBP" and max(im.size) == 1800 and not im.getexif()


@pytest.mark.parametrize("octets", [b"", b"pas une image", b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>", b"GIF89a" + b"0" * 50])
def test_fichier_refuse(octets):
    with pytest.raises(portfolio.ErreurImage):
        portfolio.poser_image("x", octets)


@pytest.mark.parametrize("nom", ["../x", "a/b", "", "x" * 61, "a.b"])
def test_nom_d_image_refuse(nom):
    with pytest.raises(portfolio.ErreurImage):
        portfolio.chemin_image(nom)


def test_api_portfolio(api):
    d = api.get("/api/vitrine/portfolio").json()
    ident = d["reglages"]["fiches"][0]["id"]
    assert len(d["reglages"]["fiches"]) == 5 or len(d["projets"]) < 5
    assert any("image" in c for c in d["conseils"])
    assert api.put(f"/api/vitrine/portfolio/images/{ident}", content=_image(), headers={"Content-Type": "image/png"}).status_code == 200
    assert api.get(f"/api/vitrine/portfolio/images/{ident}.webp").headers["content-type"] == "image/webp"
    assert api.put("/api/vitrine/portfolio/images/inconnu", content=_image()).status_code == 404
    assert api.put(f"/api/vitrine/portfolio/images/{ident}", content=b"x").status_code == 422
    fiche = {"id": ident, "question": "Pourquoi ?", "resultat": "Parce que.", "legende": "Vue d'ensemble"}
    d = api.put("/api/vitrine/portfolio", json=d["reglages"] | {"fiches": [fiche]}).json()
    assert d["reglages"]["fiches"] == [fiche] and next(x for x in d["projets"] if x["id"] == ident)["image"]
    page = api.get("/api/vitrine/portfolio/page")
    assert "Pourquoi ?" in page.text and f"images/{ident}.webp" in page.text and "script-src 'self'" in page.headers["content-security-policy"]
    with zipfile.ZipFile(io.BytesIO(api.get("/api/vitrine/portfolio/site.zip").content)) as z:
        assert sorted(z.namelist()) == [f"images/{ident}.webp", "index.html"]
        assert "<base" not in z.read("index.html").decode()  # réservé à l'aperçu
    with zipfile.ZipFile(io.BytesIO(api.get("/api/export/sauvegarde.zip").content)) as z:
        assert f"portfolio/images/{ident}.webp" in z.namelist()
    assert api.delete(f"/api/vitrine/portfolio/images/{ident}").status_code == 200
    assert api.get(f"/api/vitrine/portfolio/images/{ident}.webp").status_code == 404
    assert api.put("/api/vitrine/portfolio", json={"couleur": "arc-en-ciel"}).status_code == 422


@pytest.mark.parametrize(("github", "attendu"), [("github.com/Prenom-Nom", "prenom-nom.github.io"), ("https://github.com/x/", "x.github.io"), ("github.com/x/y", ""), ("", "")])
def test_nom_du_depot(github, attendu):
    assert portfolio.depot(profil.Profil(identite=profil.Identite(github=github))) == attendu


def test_api_linkedin(api):
    d = api.get("/api/vitrine/linkedin", params={"langue": "en"}).json()
    assert d["limites"]["titre"] == 220 and "I am looking for" in d["infos"]
    assert api.get("/api/vitrine/linkedin", params={"langue": "de"}).status_code == 422


def test_le_plan_pointe_vers_les_bonnes_pages(s):
    from app import plan

    liens = {t["id"]: t["lien"] for phase in plan.construire(s)["phases"] for t in phase["taches"]}
    assert liens["linkedin"] == "/profil?section=linkedin" and liens["portfolio"] == "/profil?section=portfolio" and liens["alertes"] == "/reglages?section=courriel"
    assert reglages.lire(s, "courriel")["alertes"] is True
