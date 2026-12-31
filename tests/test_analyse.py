import pytest

from app import analyse, calendrier, competences, reglages, score
from app.analyse import titre_propre
from app.modeles import Offre


@pytest.mark.parametrize("texte,attendu", [
    ("Vous justifiez de 3 ans d'expérience minimum en BI", 3), ("2 à 4 ans d'expérience", 2), ("Première expérience en data (stage ou alternance)", 0.5),
    ("At least 5 years of experience in analytics", 5), ("Télétravail 2 jours par semaine", None), ("Bac +5 en informatique", None),
])
def test_experience(texte, attendu):
    assert analyse.experience(texte) == attendu


@pytest.mark.parametrize("titre,texte,indice,attendu", [
    ("Data Analyst (H/F) - CDI", "", "", "CDI"), ("Stage Data Analyst", "", "CDI", "Stage"), ("Alternance BI", "", "", "Alternance"),
    ("Data Analyst", "Type de contrat : CDD de 12 mois", "", "CDD"), ("Data Analyst", "", "Full-time", "CDI"),
])
def test_contrat(titre, texte, indice, attendu):
    assert analyse.contrat(titre, texte, indice) == attendu


@pytest.mark.parametrize("titre,attendu", [
    ("Data Analyst", "data_analyst"), ("Consultant Power BI", "bi"), ("Analytics Engineer", "analytics_engineer"), ("Data Engineer Spark", "data_engineer"),
    ("Technicien Data Center", None), ("Assistant commercial", None), ("Boulanger", None),
])
def test_famille(titre, attendu):
    assert analyse.famille(titre) == attendu


def test_salaire():
    assert analyse.salaire("Rémunération : 38-45 k€ brut annuel")[:2] == (38000, 45000)
    assert analyse.salaire("Salaire : 40 000 à 46 000 € par an")[:2] == (40000, 46000)
    assert analyse.salaire("Nous avons levé 20 M€ et servons 40 000 clients")[0] is None


@pytest.mark.parametrize("texte,ville,region", [
    ("9th arrondissement of Paris, 75009", "Paris", "11"), ("LE BOURGET DU LAC", "Le Bourget-du-Lac", "84"), ("Le Bourget, France", "Le Bourget", "11"), ("Bourget du Lac", "Le Bourget-du-Lac", "84"),
    ("Saint Denis en Val", "Saint-Denis-en-Val", "24"), ("Saint-Denis", "Saint-Denis", "11"), ("Remote, US", None, None), ("North Macedonia - Remote", None, None), ("Gémenos", "Gémenos", "93"), ("La Défense", "Puteaux", "11"),
    ("Saint-Ouen", "Saint-Ouen-sur-Seine", "11"), ("Berlin", None, None), ("Région parisienne", None, "11"), ("Paris-La Défense", "Puteaux", "11"),
])
def test_lieu(texte, ville, region):
    z = analyse.lieu(texte)
    assert (z["ville"], z["region"]) == (ville, region)


@pytest.mark.parametrize("texte, point, ville, km", [
    ("Paris", (48.8757, 2.3012), "Paris", 9),  # le centre de Levallois est plus proche que celui de Paris
    ("Aix-en-Provence", (43.4801, 5.3739), "Aix-en-Provence", 654),
    ("Site client", (48.8904, 2.2450), "Puteaux", 7),  # pas de ville dans le texte : le point décide
    ("Saint-Denis", (47.9029, 1.9039), "Orléans", 119),  # homonyme : le point est à Orléans
])
def test_ville_du_texte_et_distance_du_point(texte, point, ville, km):
    z = analyse.situer(texte, *point)
    assert z["ville"] == ville and abs(analyse.distance_km(z["lat"], z["lon"], "Argenteuil") - km) <= 4


@pytest.mark.parametrize("titre", ["Data Analyst - Sales", "Business Analyst (Luxe)", "Data Analyst, Alan", "Analyste BI | Support"])
def test_un_mot_du_titre_n_est_pas_une_commune(titre):
    assert analyse.lieu(titre, champ=False)["ville"] is None


def test_competences():
    noms = {c["nom"] for c in competences.extraire("Vous maîtrisez Power BI, DAX et PostgreSQL. Python ou R serait un plus. Travail en équipe avec Paul.")}
    assert {"Power BI", "DAX", "PostgreSQL", "Python", "R"} <= noms
    assert "R" not in {c["nom"] for c in competences.extraire("Vous rejoignez l'équipe R&D et les RH.")}


def test_titre_propre():
    assert titre_propre("Data Analyst (F/H/X) - CDI") == "Data Analyst"
    assert titre_propre("Consultant·e BI H/F") == "Consultant·e BI"


def test_description_sans_script():
    html, texte = analyse.nettoyer_html('<p onclick="x()">Bonjour</p><script>alert(1)</script><a href="javascript:x()">lien</a><img src=x onerror=alert(1)>')
    assert "script" not in html and "onclick" not in html and "onerror" not in html and "javascript" not in html
    assert "Bonjour" in texte and "alert" not in texte


def _offre(**k):
    base = dict(titre="Data Analyst", entreprise="X", famille="data_analyst", contrat="CDI", region="11", pays="FR", ville="Paris", distance_km=12, experience_min=2.0, langue="fr",
                competences=competences.extraire("Power BI, SQL, DAX, tableaux de bord, Python"), description="", lieu="Paris")
    return Offre(**(base | k))


def test_score_coherent(profil):
    recherche, niveaux = reglages.DEFAUTS["recherche"], profil.niveaux()

    def note(**k):
        return score.noter(_offre(**k), niveaux, recherche)[0]

    ideal = note()
    assert ideal >= 90
    assert note(contrat="Stage") < 40 and note(region="84", ville="Lyon", distance_km=390) <= 50 and note(experience_min=8.0) <= 55
    assert note(competences=competences.extraire("SAS, VBA, Cobol, Qlik")) < ideal - 15
    detail = score.noter(_offre(), niveaux, recherche)[1]
    assert sum(b["points"] for k, b in detail.items() if k != "plafond") == ideal  # l'explication correspond à la note


def test_teletravail():
    assert analyse.teletravail("Accord télétravail : 2 jours par semaine", "remote", adresse=True) == "hybride"  # case cochée, mais bureau à Courbevoie
    assert analyse.teletravail("Poste en full remote depuis la France", "remote", adresse=True) == "total"
    assert analyse.teletravail("", "remote") == "total"
    assert analyse.teletravail("", "total", adresse=True) == "total"
    assert analyse.teletravail("Vous travaillez dans nos bureaux") is None


@pytest.mark.parametrize("titre,fr", [
    ("Consultant.e Data – Luxe, Retail, Hospitalité, Services", "Consultant Data"), ("Data, Analytics & AI Consultant - Luxe", "Consultant Data"),
    ("Senior BI Analyst", "Analyste BI"), ("Business analyst DATA", "Business Analyst Data"), ("Revenue Operations Data Analyst", "Data Analyst"),
    ("Développeur·se Power BI confirmé·e", "Développeur Power BI"), ("Ingénieur.e BI (H/F)", "Ingénieur BI"), ("Analytics Engineer (GCP)", "Analytics Engineer"),
    ("Consultant(e) décisionnel", "Consultant BI"), ("PMO Data", None), ("Administrateur base de données", None),
])
def test_poste_vise(titre, fr):
    assert analyse.poste_vise(titre) == fr


def test_sans_inclusif():
    assert analyse.sans_inclusif("Consultant.e confirmé·e, chef(fe) de projet Node.js") == "Consultant confirmé, chef de projet Node.js"


# ------------------------------------------------- début et jeunes diplômés


@pytest.mark.parametrize("texte,attendu", [
    ("Démarrage : dès que possible - Disponibilité immédiate", "des_que_possible"), ("Start date: As soon as possible", "des_que_possible"), ("Démarrage ASAP.", "des_que_possible"),
    ("Prise de poste souhaitée : septembre 2027", "2027-09"), ("Postes à pourvoir à partir de février / mars / avril 2027.", "2027-02"), ("Date de début : 01/09/2027", "2027-09"),
    ("Description du poste Démarrage : Janvier Localisation : Paris", "2027-01"), ("Starting date: January 2027", "2027-01"), ("Start date: April 2027", "2027-04"),
    ("Entreprise fondée en septembre 2012 à Paris", None), ("Vous accompagnez la prise de poste des nouveaux", None), ("To start, may require travel", None), ("", None), ("Prise de poste : 13/2027", None),
])
def test_debut_annonce(texte, attendu):
    from datetime import datetime

    assert calendrier.debut(texte, datetime(2026, 12, 23)) == attendu


@pytest.mark.parametrize("reponse,attendu", [
    ("Septembre 2027", (2027, 9, 1)), ("Disponible à partir du 15 septembre 2027", (2027, 9, 15)), ("01/10/2027", (2027, 10, 1)), ("mars", (2027, 3, 1)), ("tout de suite", (2026, 12, 29)), ("à discuter", None), ("", None),
])
def test_disponible_le(reponse, attendu):
    from datetime import date

    assert calendrier.disponible_le(reponse, date(2026, 12, 29)) == (date(*attendu) if attendu else None)


def test_accord_des_dates():
    from datetime import date

    jour, dispo = date(2026, 12, 29), date(2027, 9, 1)
    assert calendrier.accord(None, dispo, jour) is None
    assert calendrier.accord("des_que_possible", dispo, jour) == {"dire": "Dès que possible", "vite": True, "etat": "tot"}
    assert calendrier.accord("2027-02", dispo, jour) == {"dire": "Février 2027", "vite": False, "etat": "tot"}
    assert calendrier.accord("2027-07", dispo, jour)["etat"] == calendrier.accord("2027-10", dispo, jour)["etat"] == "ok"
    assert calendrier.accord("des_que_possible", date(2027, 1, 15), jour)["etat"] == "ok"
    assert calendrier.accord("2027-02", None, jour)["etat"] == "inconnu"


@pytest.mark.parametrize("titre,texte,attendu", [
    ("Consultant Data – Jeune diplômé·e (H/F)", "Rejoignez-nous.", "Consultant Data – Jeune diplômé·e (H/F)"),
    ("Data Analyst", "Bac+5. Débutants acceptés, on vous forme. Salaire selon profil.", "Débutants acceptés, on vous forme"),
    ("Data Analyst", "Vous avez 2 ans d'expérience (alternance incluse) en BI.", "Vous avez 2 ans d'expérience (alternance incluse) en BI"),
    ("Data Analyst", "This is not an entry-level position.", None),
    ("Lead Data", "Vous aimez encadrer des jeunes diplômés.", None),
    ("Data Analyst", "5 ans d'expérience.", None),
])
def test_jeunes_diplomes(titre, texte, attendu):
    assert analyse.jeunes_diplomes(titre, texte) == attendu


def test_extrait_court_et_mots_entiers():
    extrait = analyse.jeunes_diplomes("Data Analyst", "mot " * 60 + "poste ouvert aux jeunes diplômés " + "suite " * 60)
    assert extrait.endswith("suite…") and extrait.startswith("mot ") and len(extrait) < 180


def test_une_meilleure_offre_ne_passe_pas_sous_une_moins_bonne():
    """La borne d'une offre hors cible ne doit pas renverser l'ordre autour d'elle."""
    recherche = reglages.DEFAUTS["recherche"] | {"familles": ["bi"], "contrats": ["CDI"]}
    notes = []
    for n in range(12):  # de plus en plus de compétences acquises
        o = Offre(source="x", famille="data_engineer", contrat="CDI", region="11", pays="FR", competences=[{"nom": f"c{i}", "poids": 3} for i in range(12)])
        notes.append(score.noter(o, {f"c{i}": 1.0 for i in range(n)}, recherche)[0])
    assert notes == sorted(notes)


# ----------------------------------------------- intitulés dans une phrase


@pytest.mark.parametrize(("titre", "attendu"), [
    ("Data Engineer H/F, 3 ans d'expérience minimum", "Data Engineer"), ("Data Engineer , 3 ans d'expérience minimum", "Data Engineer"),
    ("Data Analyst – Ubisoft Data Office (W/M/NB)", "Data Analyst – Ubisoft Data Office"), ("Ingénieur/e Business Analyst - Energie & Telecom - Ile de France", "Ingénieur Business Analyst - Energie & Telecom"),
    ("[Stage] Business Analyst H/F", "Business Analyst"), ("Stage de fin d'études - Consultant·e Machine Learning (H/F)", "Consultant Machine Learning"), ("Stage 2027 Business Data Scientist", "Business Data Scientist"),
    ("Business Analyst Data Product [Luxe-Retail] (H/F)", "Business Analyst Data Product"), ("Senior Digital Analytics Consultant (H/F) Paris", "Senior Digital Analytics Consultant"),
    ("Data Analyst H/F - Paris", "Data Analyst"), ("DATA ANALYST GCP & LOOKER Senior (H/F)", "Data Analyst GCP & Looker Senior"), ("Consultant BI (Nantes (44))", "Consultant BI"),
    ("Développeur .NET et SQL", "Développeur .NET et SQL"), ("Chargé de reporting France", "Chargé de reporting France"), ("Consultant et/ou analyste BI", "Consultant et/ou analyste BI"), ("CDI", "CDI"), ("AI Builder / Data Scientist Senior (CDI - F/H)", "AI Builder / Data Scientist Senior"), ("Alternance / Stage - Chargé(e) de Mission Traçabilité et Data RSE (H/F)", "Chargé de Mission Traçabilité et Data RSE"),
])
def test_intitule_dans_une_phrase(titre, attendu):
    assert analyse.intitule(titre) == attendu


def test_data_hive_n_est_pas_hive():
    assert "Hive" not in {c["nom"] for c in competences.extraire("Des projets internes tels que Data Hive, un projet tech for good.")}
    assert "Hive" in {c["nom"] for c in competences.extraire("Spark, Hadoop, Hive, Kafka")}


@pytest.mark.parametrize(("titre", "attendu"), [("Responsable Data RH et Reporting", "fr"), ("Data Analyst", "en"), ("", "en")])
def test_langue_d_une_annonce_mixte(titre, attendu):
    assert analyse.langue("We are looking for someone who will work with our teams and build the reports that they need", titre) == attendu
