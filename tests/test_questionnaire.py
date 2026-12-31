"""Questionnaire guidé : les réponses arrivent telles quelles dans le profil, le CV et la lettre."""

import threading

import pytest
from fastapi.testclient import TestClient

from app import profil as profil_
from app import questionnaire as q
from app import reglages, score
from app.api import questionnaire as api_q
from app.cv import latex, lettre
from app.cv.adaptation import Options, Plan, ajuster
from app.main import app
from app.modeles import Offre
from app.profil import Certification, Texte


@pytest.fixture
def base(s, exemple):
    """La personne fictive, et assez d'offres pour que des outils manquent."""
    profil_.ecrire(s, exemple)
    reglages.ecrire(s, "questionnaire", {})
    for i, noms in enumerate((["Power BI", "SQL", "Tableau", "Excel"], ["Power BI", "Tableau", "dbt"], ["SQL", "dbt", "Recueil du besoin", "Excel"])):
        s.add(Offre(source="test", ref_externe=f"q{i}", titre="Data Analyst (H/F)", entreprise=f"Essai {i}", url=f"https://exemple.test/{i}", contrat="CDI", famille="data_analyst",
                    region="11", ville="Paris", pays="FR", langue="fr", description="", competences=[{"nom": n, "poids": 1} for n in noms], active=True))
    s.flush()
    return s


def rep(valeur, precision="", **x):
    return {"valeur": valeur, "precision": precision, "unite": "", "apres": "", "unite_apres": ""} | x


@pytest.mark.parametrize("dit,attendu", [
    ("12", 12), ("1 200", 1200), ("24k", 24000), ("2,5 millions", 2_500_000), ("1.200", 1200), ("une dizaine", 10), ("3,5", 3.5),
    ("", None), ("0", None), ("beaucoup", None), ("-4", None), ("12 clients", None),
])
def test_nombre(dit, attendu):
    assert q._nombre(dit) == attendu


@pytest.mark.parametrize("texte,reponses,fr,en", [
    (Texte(fr="Réalisation de tableaux de bord Power BI pour les clients de l'entreprise", en="Delivery of Power BI dashboards for the company's clients"),
     {"tableaux": rep("12"), "clients": rep("5", "environ"), "utilisateurs": rep("40", "plus")},
     "Réalisation de 12 tableaux de bord Power BI pour environ 5 clients de l'entreprise (plus de 40 utilisateurs)", "Delivery of 12 Power BI dashboards for about 5 company clients (more than 40 users)"),
    (Texte(fr="Réalisation de tableaux de bord Power BI", en="Delivery of Power BI dashboards"), {"tableaux": rep("1")},
     "Réalisation de tableaux de bord Power BI (1 tableau de bord)", "Delivery of Power BI dashboards (1 dashboard)"),
    (Texte(fr="Modélisation en étoile et mesures DAX pour réduire les délais de reporting", en="Star schema modelling and DAX measures to shorten reporting time"),
     {"temps": rep("2", unite="jour", apres="3", unite_apres="heure"), "lignes": rep("2 millions")},
     "Modélisation en étoile et mesures DAX qui font passer le reporting de 2 jours à 3 heures (2 millions de lignes)",
     "Star schema modelling and DAX measures that cut reporting time from 2 days to 3 hours (2 million rows)"),
    (Texte(fr="Modélisation en étoile et mesures DAX pour réduire les délais de reporting", en="Star schema modelling and DAX measures to shorten reporting time"),
     {"temps": rep("2", unite="heure", apres="6", unite_apres="heure"), "lignes": rep("300")},  # plus long après : on ne parle pas de gain
     "Modélisation en étoile et mesures DAX pour réduire les délais de reporting (300 lignes)", "Star schema modelling and DAX measures to shorten reporting time (300 rows)"),
    (Texte(fr="Travail avec les métiers.", en=""), {"equipe": rep("4")}, "Travail avec les métiers (4 personnes dans l'équipe)", ""),
    (Texte(fr="Suivi des ventes", en="Sales tracking"), {"utilisateurs": rep("beaucoup"), "inconnue": rep("3")}, "Suivi des ventes", "Sales tracking"),
])
def test_chiffrer(texte, reponses, fr, en):
    t = q.chiffrer(texte, reponses)
    assert (t.fr, t.en) == (fr, en)


def test_questions_adaptees():
    travail = [m.cle for m in q.mesures_pour("Réalisation de tableaux de bord pour les clients")]
    assert travail == ["tableaux", "clients", "utilisateurs", "gain"]
    assert not {"clients", "gain", "utilisateurs"} & {m.cle for m in q.mesures_pour("Tableau de bord Streamlit de 4 pages", projet=True)}
    assert "indicateurs" not in [m.cle for m in q.mesures_pour("8 indicateurs exposés par une API")]  # déjà chiffré


def test_salaire_et_mobilite(base):
    q.repondre_recherche(base, {"salaire_min": 38000, "salaire_cible": 42000, "teletravail": "partiel", "mobilite": {"vehicule": False, "demenager": True}, "regions": ["11"]})
    p, r = profil_.lire(base), reglages.lire(base, "recherche")
    assert (r["salaire_min"], r["salaire_cible"]) == (38000, 42000)
    assert p.reponse("salaire") == "Entre 38 000 € et 42 000 € brut par an, selon le poste et les avantages."
    assert "Île-de-France" in p.reponse("mobilite") and "déménager" in p.reponse("mobilite")
    etape = next(e for e in q.lire(base)["etapes"] if e["cle"] == "recherche")
    assert etape["faite"] and q.avancement(base)["faites"] == 1
    q.repondre_recherche(base, {"salaire_min": 0, "salaire_cible": 0})
    assert profil_.lire(base).reponse("salaire") == ""


def test_offre_sous_le_minimum(exemple):
    o = Offre(titre="Data Analyst", contrat="CDI", famille="data_analyst", region="11", pays="FR", salaire_min=30000, salaire_max=34000, competences=[{"nom": "Power BI", "poids": 3}, {"nom": "SQL", "poids": 3}])
    recherche = reglages.DEFAUTS["recherche"] | {"salaire_min": 38000}
    note, detail = score.noter(o, exemple, recherche)
    assert note <= 60 and detail["plafond"]["raison"] == "salaire sous ton minimum"
    assert "plafond" not in score.noter(o, exemple, recherche | {"salaire_min": 0})[1]


def test_chiffrer_puis_annuler(base):
    avant = next(x for e in profil_.lire(base).experiences for x in e.points if x.id == "or_ventes")
    assert q.repondre_chiffres(base, "or_ventes", {"utilisateurs": rep("40")}, None, "enregistrer")
    apres = next(x for e in profil_.lire(base).experiences for x in e.points if x.id == "or_ventes")
    assert apres.fr == avant.fr + " (40 utilisateurs)" and apres.en == avant.en + " (40 users)"
    # répondre à nouveau part de la phrase d'origine, pas de la précédente
    q.repondre_chiffres(base, "or_ventes", {"utilisateurs": rep("50")}, None, "enregistrer")
    assert next(c for c in q.lire(base)["chiffres"] if c["id"] == "or_ventes")["actuel"]["fr"] == avant.fr + " (50 utilisateurs)"
    q.repondre_chiffres(base, "or_ventes", {}, None, "annuler")
    assert next(x for e in profil_.lire(base).experiences for x in e.points if x.id == "or_ventes") == avant
    assert not q.repondre_chiffres(base, "nexiste_pas", {}, None, "passer")


def test_phrase_retouchee_dans_le_profil(base):
    """Une réalisation réécrite dans Mon profil devient la nouvelle base : l'ancienne ne revient pas."""
    q.repondre_chiffres(base, "or_sql", {"tests": rep("30")}, None, "enregistrer")
    p = profil_.lire(base)
    next(x for e in p.experiences for x in e.points if x.id == "or_sql").fr = "Tests SQL écrits par moi"
    profil_.ecrire(base, p)
    q.repondre_chiffres(base, "or_sql", {}, None, "annuler")
    assert next(x for e in profil_.lire(base).experiences for x in e.points if x.id == "or_sql").fr == "Tests SQL écrits par moi"


def test_activites(base):
    q.repondre_activites(base, ["besoin", "formation", "requetes"], {})
    poste = profil_.lire(base).experiences[0]
    ajout = {x.id: x.fr for x in poste.points if x.id.startswith("act_")}
    assert ajout == {"act_relation": "Recueil du besoin et formation des utilisateurs", "act_donnees": "Requêtes SQL sur les bases métier"}
    q.repondre_activites(base, ["besoin", "formation", "requetes"], {"relation": Texte(fr="Ateliers avec les clients", en="Client workshops")})
    q.repondre_activites(base, ["besoin", "formation"], {})  # une autre ligne change : la phrase retouchée reste
    assert {x.id: x.fr for x in profil_.lire(base).experiences[0].points if x.id.startswith("act_")} == {"act_relation": "Ateliers avec les clients"}
    q.repondre_activites(base, [], {})
    assert not any(x.id.startswith("act_") for x in profil_.lire(base).experiences[0].points)


def test_outils_et_retour_arriere(base):
    noms = {o["nom"] for o in q.lire(base)["outils"]}
    assert {"Tableau", "dbt", "Excel"} <= noms and not {"Power BI", "SQL", "Recueil du besoin"} & noms
    depart = profil_.lire(base).competences
    assert q.repondre_outil(base, "Tableau", 3) and profil_.lire(base).niveaux()["Tableau"] == 1
    q.repondre_outil(base, "Tableau", 1)
    assert profil_.lire(base).niveaux()["Tableau"] < 0.6
    q.repondre_outil(base, "Tableau", None)
    assert profil_.lire(base).competences == depart
    assert not q.repondre_outil(base, "Outil inventé", 3)
    effet = q.lire(base)["effet"]
    assert effet["avant"] == effet["maintenant"]
    q.refuser_le_reste(base)
    assert next(e for e in q.lire(base)["etapes"] if e["cle"] == "outils")["faite"]
    assert profil_.lire(base).competences == depart  # « non » n'écrit rien dans le profil


@pytest.mark.parametrize("dit,attendu", [
    ("https://github.com/octocat/Hello-World/", "github.com/octocat/Hello-World"), ("www.exemple.fr", "www.exemple.fr"), ("http://www.exemple.fr/a?b=1", "exemple.fr/a?b=1"),
    ("pas une adresse", ""), ("javascript:alert(1)", ""), ("exemple.fr/{x}", ""), ("", ""),
])
def test_adresse(dit, attendu):
    assert q.adresse(dit) == attendu


@pytest.mark.parametrize("gabarit", ["classique", "moderne", "sobre"])
def test_cv_avec_certifications_et_liens(exemple, gabarit):
    p = exemple.model_copy(deep=True)
    p.certifications = [Certification(id="a", nom="Power BI Data Analyst (PL-300)", organisme="Microsoft", date="2027-03", lien="learn.microsoft.com/x#b_1", en_cours=True),
                        Certification(id="b", nom="SnowPro Core", date="2026-02")]
    p.projets[0].lien = "github.com/octocat/a_b"
    _, source, resultat, _ = ajuster(Plan(p, None, Options(gabarit=gabarit)))
    texte = latex.texte(resultat.pdf)
    assert resultat.pages == 1
    assert "en préparation" in texte and "PL-300" in texte and "SnowPro Core" in texte
    assert "certifications" in texte.lower()
    assert "https://github.com/octocat/a_b" in source and r"https://learn.microsoft.com/x\#b_1" in source


def test_certification_en_preparation_ne_compte_pas(exemple):
    p = exemple.model_copy(deep=True)
    p.certifications = [Certification(id="a", nom="SnowPro Core", organisme="Snowflake", en_cours=True)]
    assert not p.niveaux().get("Snowflake")
    p.certifications[0].en_cours = False
    assert p.niveaux()["Snowflake"] == 0.8


def test_motivation_dans_sa_langue(exemple):
    p = exemple.model_copy(deep=True)
    p.motivation = Texte(fr="J'aime rendre un chiffre utile.")
    assert any(b.get("texte") == "J'aime rendre un chiffre utile." for b in lettre.lettre(p, None, Options())["blocs"])
    assert not any("chiffre utile" in b.get("texte", "") for b in lettre.lettre(p, None, Options(langue="en"))["blocs"])


# -------------------------------------------------------------------- API


@pytest.fixture(scope="module")
def api():
    with TestClient(app, base_url="http://localhost:8420", headers={"X-Tremplin": "1"}) as c:
        yield c


def test_api_parcours(api, monkeypatch):
    r = api.get("/api/questionnaire")
    assert r.status_code == 200 and [e["cle"] for e in r.json()["etapes"]] == [c for c, _ in q.ETAPES]
    assert api.put("/api/questionnaire/recherche", json={"familles": ["astronaute"]}).status_code == 422
    assert api.put("/api/questionnaire/recherche", json={"familles": []}).status_code == 422
    assert api.put("/api/questionnaire/liens", json={"site": "pas une adresse"}).status_code == 422
    assert api.put("/api/questionnaire/etapes/inconnue", json={}).status_code == 404
    assert api.put("/api/questionnaire/chiffres/inconnu", json={}).status_code == 404

    un = r.json()["chiffres"][0]
    phrase = api.post(f"/api/questionnaire/chiffres/{un['id']}/phrase", json={"reponses": {un["mesures"][0]["cle"]: {"valeur": "7"}}}).json()
    assert "7" in phrase["fr"]
    assert api.get("/api/questionnaire").json()["chiffres"][0]["actuel"] == un["actuel"]  # l'aperçu n'enregistre rien

    fait = api.put("/api/questionnaire/etapes/liens", json={"faite": True}).json()
    assert next(e for e in fait["etapes"] if e["cle"] == "liens")["faite"]
    assert api.get("/api/tableau").json()["questionnaire"]["faites"] >= 1
    api.put("/api/questionnaire/etapes/liens", json={"faite": False})


def test_api_depots(api, monkeypatch):
    demandes = []

    def faux(c, url, **params):
        demandes.append(url)
        return [{"name": "phare-pipeline", "html_url": "https://github.com/octocat/phare-pipeline", "description": "Pipeline de presse", "language": "Python", "pushed_at": "2026-05-01T00:00:00Z", "fork": False},
                {"name": "copie", "html_url": "https://github.com/octocat/copie", "fork": True}]

    monkeypatch.setattr(api_q, "json_de", faux)
    avant = api.get("/api/questionnaire").json()["liens"]["github"]
    api.put("/api/questionnaire/liens", json={"github": "https://github.com/octocat"})
    r = api.get("/api/questionnaire/depots").json()
    assert demandes == ["https://api.github.com/users/octocat/repos"]
    assert [d["nom"] for d in r["depots"]] == ["phare-pipeline"]
    api.put("/api/questionnaire/liens", json={"github": ""})
    assert api.get("/api/questionnaire/depots").status_code == 409
    api.put("/api/questionnaire/liens", json={"github": avant})
    assert api_q._rapprocher("Le Phare, pipeline de presse", r["depots"]) == "github.com/octocat/phare-pipeline"
    assert api_q._rapprocher("Entrepôt de données Nova", r["depots"]) == ""


def test_fichiers_figes(api):
    from app import config

    if not (config.FRONT / "assets").is_dir():
        pytest.skip("interface non construite")
    un = next((config.FRONT / "assets").glob("*.js")).name
    assert "immutable" in api.get(f"/assets/{un}").headers["cache-control"]
    assert "immutable" not in api.get("/").headers.get("cache-control", "")


def test_les_enregistrements_simultanes_sont_tous_gardes(api):
    """Quitter un champ en cliquant sur « Étape suivante » envoie les deux presque ensemble."""
    activite = api.get("/api/questionnaire").json()["travail"]["groupes"][0]["activites"][0]["cle"]
    for i in range(12):
        but, cles, depart, codes = 40_000 + i, [activite] if i % 2 else [], threading.Barrier(3), []
        api.put("/api/questionnaire/etapes/recherche", json={"faite": False})

        def envoyer(chemin, corps, depart=depart, codes=codes):
            depart.wait()
            codes.append(api.put(f"/api/questionnaire{chemin}", json=corps).status_code)

        fils = [threading.Thread(target=envoyer, args=a) for a in (("/recherche", {"salaire_cible": but}), ("/etapes/recherche", {"faite": True}), ("/activites", {"cles": cles}))]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        e = api.get("/api/questionnaire").json()
        assert codes == [200, 200, 200]
        assert (e["recherche"]["salaire_cible"], e["etapes"][0]["faite"], e["travail"]["cles"]) == (but, True, cles)


def test_une_activite_n_ajoute_que_ce_qu_elle_prouve(base):
    """Limiter l'accès aux lignes d'un rapport ne fait pas de toi un spécialiste de la gouvernance des données."""
    q.repondre_activites(base, ["rls"], {})
    assert "Gouvernance des données" not in profil_.lire(base).niveaux()
    rls = next(a for g in q.lire(base)["travail"]["groupes"] for a in g["activites"] if a["cle"] == "rls")
    assert rls["nb"] == 0
