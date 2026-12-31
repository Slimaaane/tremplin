import json

import pytest

from app import analyse, documents, garde, systeme
from app import profil as profil_
from app.competences import extraire
from app.cv import latex, lettre
from app.cv.adaptation import Options, Plan, ajuster, dire_disponibilite
from app.modeles import Offre
from app.sources import importeur
from app.sources.base import ErreurSource


def test_echappement():
    assert latex.echapper(r"100 % & 5_000 $ #1 {a} \input{/etc/passwd}") == r"100~\% \& 5\_000 \$ \#1 \{a\} \textbackslash{}input\{/etc/passwd\}"
    assert latex.echapper("Bravo 🎉 « ici »") == "Bravo  «~ici~»"


def test_latex_ne_lit_pas_les_fichiers_de_l_ordinateur(tmp_path):
    hosts, pirate = "C:/Windows/System32/drivers/etc/hosts" if systeme.WINDOWS else "/etc/hosts", tmp_path / "pirate"
    source = rf"\documentclass{{article}}\begin{{document}}\input{{{hosts}}}\immediate\write18{{echo x > {pirate.as_posix()}}}\end{{document}}"
    try:
        assert "localhost" not in latex.texte(latex.compiler(source).pdf)
    except latex.ErreurLatex:
        pass
    assert not pirate.exists()


@pytest.mark.parametrize("corps,attendu", [
    (r"Bonjour \commandeinconnue ici", r"Erreur LaTeX ligne 3 : la commande \commandeinconnue n'existe pas"),
    ("Data & BI", r"Erreur LaTeX ligne 3 : « & » s'écrit \&"),
    (r"\begin{itemize}\item a", r"Erreur LaTeX ligne 4 : \begin{itemize} (ligne 3) est fermé par \end{document}"),
])
def test_erreur_latex_en_francais(corps, attendu):
    with pytest.raises(latex.ErreurLatex) as e:
        latex.compiler("\\documentclass{article}\n\\begin{document}\n" + corps + "\n\\end{document}\n")
    assert str(e.value.args[0]) == attendu


@pytest.mark.parametrize("gabarit,langue", [("classique", "fr"), ("moderne", "fr"), ("sobre", "en")])
def test_une_page_et_rien_d_invente(profil, gabarit, langue):
    offre = Offre(titre="Senior BI Analyst", entreprise="X & Y_Z", famille="bi", langue=langue, competences=extraire("Power BI, DAX, Snowflake, Tableau Software, SAP, SQL, data quality"))
    contenu, source, resultat, _ = ajuster(Plan(profil, offre, Options(gabarit=gabarit, langue=langue)))
    texte = latex.texte(resultat.pdf)
    assert resultat.pages == 1 and "Snowflake" not in texte and "SAP" not in texte
    assert garde.verifier(texte, profil, "2026") == []
    assert profil.identite.email in texte


def test_adresses_privees_refusees():
    for url in ("http://localhost:8420/api/reglages", "http://127.0.0.1/", "http://192.168.1.1/", "file:///etc/passwd", "http://[::1]/", "http://0.0.0.0/", "https://exemple.fr:8080/"):
        with pytest.raises(ErreurSource):
            importeur.telecharger(url)


def test_offre_structuree():
    page = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Data Analyst","hiringOrganization":{"name":"Lumen"},
    "jobLocation":{"address":{"addressLocality":"Paris","postalCode":"75009","addressCountry":"FR"}},"employmentType":"FULL_TIME","datePosted":"2026-12-20",
    "baseSalary":{"value":{"minValue":40000,"maxValue":46000,"unitText":"YEAR"}},"description":"<p>Power BI et SQL</p>"}</script></head><body></body></html>"""
    o = importeur.depuis_html("https://jobs.example/1?utm_source=x", page)
    assert (o.titre, o.entreprise, o.pays, o.salaire_min) == ("Data Analyst", "Lumen", "FR", 40000)
    assert importeur.reference("https://jobs.example/1?utm_source=x") == importeur.reference("https://jobs.example/1/")


@pytest.mark.parametrize("texte,titre,entreprise,ville", [
    ("Data Analyst BI (H/F)\nAtelier Nord\nLille (59) - CDI - Télétravail 2 jours", "Data Analyst BI (H/F)", "Atelier Nord", "Lille"),
    ("Data Analyst\nDoctolib · Levallois-Perret, Île-de-France, France · il y a 2 semaines · 87 candidats", "Data Analyst", "Doctolib", "Levallois-Perret"),
    ("Data Analyst H/F\nSociété Générale\n92800 Puteaux\nCDI", "Data Analyst H/F", "Société Générale", "Puteaux"),
    ("Qonto\nBusiness Intelligence Analyst\nCDI\nParis\nTélétravail fréquent", "Business Intelligence Analyst", "Qonto", "Paris"),
    ("Offre n° 184ABCD\nData analyst H/F\n75 - PARIS 9\nActualisé le 10 décembre\nEntreprise\nMANPOWER\n50 salariés", "Data analyst H/F", "MANPOWER", "Paris"),
    ("Data Analyst Power BI\nEntreprise : Maison Lumen\nLieu : Nanterre", "Data Analyst Power BI", "Maison Lumen", "Nanterre"),
    ("Data Analyst\nCDI\nNous cherchons une personne pour notre client à Lyon.", "Data Analyst", "", None),
    ("Data Analyst\nEntreprise\nNous sommes une PME de 40 personnes qui conçoit des outils pour les écoles et les mairies.", "Data Analyst", "", None),
])
def test_texte_colle(texte, titre, entreprise, ville):

    o = importeur.depuis_texte(texte)
    assert (o.titre, o.entreprise) == (titre, entreprise)
    if ville:
        assert analyse.lieu(o.lieux[0])["ville"] == ville and "CDI" not in o.lieux[0]


def _annonce(titre: str, texte: str, entreprise: str = "Alma") -> Offre:
    return Offre(titre=titre, entreprise=entreprise, ville="Paris", langue="fr", description=texte, famille=analyse.famille(titre), competences=extraire(texte))


def test_la_lettre_suit_le_profil():
    p = profil_.par_defaut()
    avant = [p.experiences[0].entreprise, p.formations[0].etablissement.split()[0], "alternance"]
    p.situation = profil_.Texte(fr="analyste BI en CDD chez Nébule depuis mars 2027")
    p.experiences[0].entreprise, p.experiences[0].fin = "Nébule", "2027-06"
    offre = _annonce("Data Analyst", "Power BI, DAX et SQL")
    textes = json.dumps(lettre.lettre(p, offre, Options()), ensure_ascii=False) + lettre.message_candidature(p, offre, offre.titre, offre.entreprise, "fr", True)["corps"]
    assert textes.count("analyste BI en CDD chez Nébule depuis mars 2027") == 2 and "Ce que j'ai fait chez Nébule" in textes
    assert not [x for x in avant if x in textes]
    p.situation = profil_.Texte()
    assert "chez Nébule" not in lettre.message_candidature(p, offre, offre.titre, "", "fr", True)["corps"]  # contrat fini : rien n'est déduit


def test_la_lettre_separe_entreprise_et_projets(exemple):
    mixte = lettre.lettre(exemple, _annonce("Analytics Engineer", "Power BI, DAX, Airflow"), Options())["blocs"][0]["texte"]
    assert mixte.startswith("Votre offre d'Analytics Engineer demande") and "Airflow" in mixte.split("en entreprise, et sur ")[1]
    projets = lettre.lettre(exemple, _annonce("Data Engineer", "Streamlit et Airflow"), Options())["blocs"][0]["texte"]
    assert "dans mes projets" in projets and "C'est ce que je pratique" not in projets
    rien = lettre.lettre(exemple, _annonce("Data Analyst", "Qlik Sense et SAP"), Options())["blocs"][0]["texte"]
    assert rien.startswith("Je vous adresse ma candidature au poste de Data Analyst chez Alma.") and "Power BI" not in rien


@pytest.mark.parametrize("nom, attendu", [("Alma", "d'Alma"), ("Évaneos", "d'Évaneos"), ("Inetum", "d'Inetum"), ("Veepee", "de Veepee"), ("Hermès", "de Hermès"), ("", "de ")])
def test_elision(nom, attendu):
    assert analyse.de(nom) == attendu


@pytest.mark.parametrize("reponse, fr, en", [
    ("Septembre 2027", "Disponible à partir de septembre 2027.", "Available from September 2027."),
    ("Disponible en octobre 2027.", "Disponible à partir d'octobre 2027.", "Available from October 2027."),
    ("à partir du 1er août 2027", "Disponible à partir du 1er août 2027.", "Available from 1 August 2027."),
    ("01/09/2027", "Disponible à partir du 1er septembre 2027.", "Available from 1 September 2027."),
    ("Tout de suite", "Disponible immédiatement.", "Available immediately."),
    ("Disponible sous 3 mois", "Disponibilité : sous 3 mois.", ""),
    ("", "", ""),
])
def test_dire_la_disponibilite(reponse, fr, en):
    assert (dire_disponibilite(reponse), dire_disponibilite(reponse, "en")) == (fr, en)


def test_la_disponibilite_vient_du_profil(s, exemple):
    """Une seule saisie, dans le profil : le CV et la lettre la reprennent."""
    next(r for r in exemple.reponses if r.id == "disponibilite").reponse = "Septembre 2027"
    profil_.ecrire(s, exemple)
    o = documents.lire_options(s, {}, None)
    cv = " ".join(latex.texte(ajuster(Plan(exemple, None, o))[2].pdf).split())
    assert cv.count("Disponible à partir de septembre 2027.") == 1
    assert lettre.lettre(exemple, None, o)["blocs"][-1]["texte"].endswith("Je suis disponible à partir de septembre 2027.")
    assert documents.lire_options(s, {"disponibilite": False}, None).disponibilite == ""


def test_profil_d_exemple(tmp_path, monkeypatch):
    """Le code partagé sans tes coordonnées démarre quand même, avec une personne fictive."""
    (tmp_path / "profil.exemple.json").write_bytes((profil_.config.SEED / "profil.exemple.json").read_bytes())
    monkeypatch.setattr(profil_.config, "SEED", tmp_path)
    p = profil_.par_defaut()
    assert p.identite.email == "camille@example.com"
    _, _, resultat, _ = ajuster(Plan(p, _annonce("Data Analyst", "Power BI, SQL, Airflow"), Options()))
    assert resultat.pages == 1 and garde.verifier(latex.texte(resultat.pdf), p, "2026") == []


# ------------------------------------- la lettre dit ce que dit l'annonce


def _ouverture(profil, titre, texte, langue="fr", entreprise="Nordwave"):
    offre = Offre(titre=titre, entreprise=entreprise, famille=analyse.famille(titre) or "data_analyst", langue=langue, description=texte, competences=extraire(texte), ville="Paris")
    return lettre.lettre(profil, offre, Options(langue=langue)), Plan(profil, offre, Options(langue=langue)).titre()


def test_outil_nomme_comme_dans_l_annonce(profil):
    profil.competences = [*profil.competences, profil_.Competence(nom="TypeScript", groupe="langages", niveau=2, cles=["JavaScript / TypeScript"]), profil_.Competence(nom="IA générative", groupe="ia", niveau=2, cles=["IA générative / LLM"])]
    js, titre_js = _ouverture(profil, "Data Analyst", "Vous maîtrisez JavaScript et SQL.")
    ts, _ = _ouverture(profil, "Data Analyst", "Vous maîtrisez TypeScript et SQL.")
    assert "JavaScript" in js["blocs"][0]["texte"] and "TypeScript" not in js["blocs"][0]["texte"] and " / TypeScript" not in titre_js
    assert "TypeScript" in ts["blocs"][0]["texte"]
    _, titre = _ouverture(profil, "BI Developer", "You will use LLM tools, generative AI and Power BI.", "en")
    assert "Generative AI" in titre and "générative" not in titre and " / " not in titre


@pytest.mark.parametrize(("titre", "attendu"), [
    ("BETC Fullsix - Consultant Data Marketing (H/F/X) - CDI", "Votre offre de Consultant Data Marketing demande"), ("Consultant – Data Analyst", "Votre offre de Data Analyst demande"),
    ("Data Analyst Luxe – Retail, Hospitalité", "Votre offre de Data Analyst Luxe demande"), ("DATA ANALYST SENIOR [Luxe-Retail] (H/F) Paris", "Votre offre de Data Analyst Senior demande"),
])
def test_intitule_court_dans_la_lettre(profil, titre, attendu):
    assert _ouverture(profil, titre, "Vous maîtrisez Power BI et SQL.")[0]["blocs"][0]["texte"].startswith(attendu)


def test_un_seul_mot_general_n_ouvre_pas_la_lettre(profil):
    profil.competences = [c for c in profil.competences if c.nom not in ("MongoDB", "Redis") and "NoSQL" not in (c.cles or [])] + [profil_.Competence(nom="MongoDB", groupe="bdd", niveau=2, cles=["MongoDB", "NoSQL"])]
    texte = _ouverture(profil, "Business Analyst Data", "Données dans un Data Layer (Big data / NoSQL Cassandra).")[0]["blocs"][0]["texte"]
    assert texte.startswith("Je vous adresse ma candidature au poste de Business Analyst Data chez Nordwave.") and "NoSQL" not in texte


def test_un_outil_recherche_passe_avant_une_bibliotheque(profil):
    """Un outil ajouté par le questionnaire arrive en fin de liste : il doit quand même trouver sa place dans le CV de base."""
    p = profil.model_copy(deep=True)
    p.competences.append(profil_.Competence(nom="Tableau", groupe="bi", niveau=2))
    bi = next(g["elements"] for g in Plan(p, None, Options()).contenu()["competences"] if "Power BI" in g["elements"])
    assert "Tableau" in bi and bi.index("Power BI") < bi.index("Tableau")
    assert "Chart.js" not in bi or bi.index("Tableau") < bi.index("Chart.js")
