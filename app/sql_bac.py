"""Bac à sable SQL : de vraies requêtes sur une petite base en mémoire, comme en test technique."""

from __future__ import annotations

import random
import re
import sqlite3
import time
from typing import Any

SCHEMA = """
CREATE TABLE clients (id INTEGER PRIMARY KEY, nom TEXT, ville TEXT, inscrit_le TEXT);
CREATE TABLE produits (id INTEGER PRIMARY KEY, nom TEXT, categorie TEXT, prix REAL);
CREATE TABLE commandes (id INTEGER PRIMARY KEY, client_id INTEGER, date TEXT, statut TEXT);
CREATE TABLE lignes (commande_id INTEGER, produit_id INTEGER, quantite INTEGER);
CREATE TABLE salaries (id INTEGER PRIMARY KEY, nom TEXT, service TEXT, manager_id INTEGER, salaire INTEGER, entree_le TEXT, sortie_le TEXT);
"""

EXERCICES: list[dict[str, Any]] = [
    {"id": "ca_mois", "niveau": 1, "titre": "Chiffre d'affaires par mois", "theme": "Agrégation",
     "enonce": "Calcule le chiffre d'affaires de chaque mois de 2026, pour les commandes au statut « livrée ». Colonnes : mois (AAAA-MM), ca. Trie par mois.",
     "indice": "Joins commandes, lignes et produits, puis regroupe sur strftime('%Y-%m', date).",
     "solution": "SELECT strftime('%Y-%m', c.date) AS mois, ROUND(SUM(l.quantite * p.prix), 2) AS ca\nFROM commandes c\nJOIN lignes l ON l.commande_id = c.id\nJOIN produits p ON p.id = l.produit_id\nWHERE c.statut = 'livrée' AND c.date >= '2026-01-01' AND c.date < '2027-01-01'\nGROUP BY mois\nORDER BY mois"},
    {"id": "sans_commande", "niveau": 1, "titre": "Clients sans commande", "theme": "Jointure externe",
     "enonce": "Liste les clients qui n'ont jamais commandé. Colonnes : id, nom. Trie par id.",
     "indice": "LEFT JOIN puis garde les lignes où la commande est NULL, ou utilise NOT EXISTS.",
     "solution": "SELECT cl.id, cl.nom\nFROM clients cl\nLEFT JOIN commandes c ON c.client_id = cl.id\nWHERE c.id IS NULL\nORDER BY cl.id"},
    {"id": "top_categorie", "niveau": 2, "titre": "Meilleur produit de chaque catégorie", "theme": "Fonctions de fenêtrage",
     "enonce": "Pour chaque catégorie, donne le produit qui a la plus grande quantité vendue (tous statuts). Colonnes : categorie, nom, quantite. En cas d'égalité, prends le plus petit id. Trie par catégorie.",
     "indice": "Calcule d'abord les quantités, puis ROW_NUMBER() OVER (PARTITION BY categorie ORDER BY quantite DESC, id).",
     "solution": "WITH ventes AS (\n  SELECT p.id, p.categorie, p.nom, SUM(l.quantite) AS quantite\n  FROM produits p JOIN lignes l ON l.produit_id = p.id\n  GROUP BY p.id\n), rangs AS (\n  SELECT *, ROW_NUMBER() OVER (PARTITION BY categorie ORDER BY quantite DESC, id) AS rang\n  FROM ventes\n)\nSELECT categorie, nom, quantite FROM rangs WHERE rang = 1 ORDER BY categorie"},
    {"id": "cumul", "niveau": 2, "titre": "Chiffre d'affaires cumulé", "theme": "Fonctions de fenêtrage",
     "enonce": "Reprends le chiffre d'affaires mensuel 2026 des commandes livrées et ajoute le cumul depuis janvier. Colonnes : mois, ca, cumul. Trie par mois.",
     "indice": "SUM(ca) OVER (ORDER BY mois) sur le résultat du premier exercice.",
     "solution": "WITH m AS (\n  SELECT strftime('%Y-%m', c.date) AS mois, ROUND(SUM(l.quantite * p.prix), 2) AS ca\n  FROM commandes c JOIN lignes l ON l.commande_id = c.id JOIN produits p ON p.id = l.produit_id\n  WHERE c.statut = 'livrée' AND c.date >= '2026-01-01' AND c.date < '2027-01-01'\n  GROUP BY mois\n)\nSELECT mois, ca, ROUND(SUM(ca) OVER (ORDER BY mois), 2) AS cumul FROM m ORDER BY mois"},
    {"id": "evolution", "niveau": 2, "titre": "Évolution d'un mois sur l'autre", "theme": "LAG",
     "enonce": "Nombre de commandes par mois en 2026 (tous statuts) et écart avec le mois précédent. Colonnes : mois, nb, ecart (NULL pour le premier mois). Trie par mois.",
     "indice": "LAG(nb) OVER (ORDER BY mois).",
     "solution": "WITH m AS (\n  SELECT strftime('%Y-%m', date) AS mois, COUNT(*) AS nb\n  FROM commandes WHERE date >= '2026-01-01' AND date < '2027-01-01' GROUP BY mois\n)\nSELECT mois, nb, nb - LAG(nb) OVER (ORDER BY mois) AS ecart FROM m ORDER BY mois"},
    {"id": "deuxieme_salaire", "niveau": 1, "titre": "Deuxième salaire le plus élevé", "theme": "Classique d'entretien",
     "enonce": "Donne le deuxième salaire distinct le plus élevé de l'entreprise. Une seule colonne : salaire.",
     "indice": "DISTINCT, ORDER BY ... DESC, puis LIMIT et OFFSET. Ou MAX sur les salaires inférieurs au maximum.",
     "solution": "SELECT DISTINCT salaire FROM salaries ORDER BY salaire DESC LIMIT 1 OFFSET 1"},
    {"id": "mieux_que_manager", "niveau": 2, "titre": "Mieux payé que son manager", "theme": "Auto-jointure",
     "enonce": "Liste les salariés qui gagnent plus que leur manager. Colonnes : salarie, manager. Trie par salarie.",
     "indice": "Joins la table salaries avec elle-même sur manager_id.",
     "solution": "SELECT s.nom AS salarie, m.nom AS manager\nFROM salaries s JOIN salaries m ON m.id = s.manager_id\nWHERE s.salaire > m.salaire\nORDER BY s.nom"},
    {"id": "turnover", "niveau": 3, "titre": "Turnover par service", "theme": "Indicateur RH",
     "enonce": "Pour 2026 et par service, calcule le taux de départ : départs de l'année / effectif présent au 1er janvier 2026, en %, arrondi à 1 décimale. Colonnes : service, departs, effectif, taux. Trie par service.",
     "indice": "SUM(CASE WHEN ... THEN 1 ELSE 0 END). Présent au 1er janvier : entré avant cette date et pas encore sorti. Compte les départs parmi ces présents.",
     "solution": "WITH presents AS (\n  SELECT * FROM salaries\n  WHERE entree_le < '2026-01-01' AND (sortie_le IS NULL OR sortie_le >= '2026-01-01')\n)\nSELECT service,\n  SUM(CASE WHEN sortie_le >= '2026-01-01' AND sortie_le < '2027-01-01' THEN 1 ELSE 0 END) AS departs,\n  COUNT(*) AS effectif,\n  ROUND(100.0 * SUM(CASE WHEN sortie_le >= '2026-01-01' AND sortie_le < '2027-01-01' THEN 1 ELSE 0 END) / COUNT(*), 1) AS taux\nFROM presents GROUP BY service ORDER BY service"},
    {"id": "retention", "niveau": 3, "titre": "Clients qui reviennent", "theme": "Rétention",
     "enonce": "Pour chaque mois de première commande en 2026, compte les nouveaux clients et ceux qui ont recommandé dans les 60 jours suivants. Colonnes : mois, nouveaux, revenus. Trie par mois.",
     "indice": "Trouve d'abord la première commande de chaque client avec MIN(date), puis cherche une commande entre +1 et +60 jours avec date(premiere, '+60 days').",
     "solution": "WITH premieres AS (\n  SELECT client_id, MIN(date) AS premiere FROM commandes GROUP BY client_id\n)\nSELECT strftime('%Y-%m', premiere) AS mois, COUNT(*) AS nouveaux,\n  SUM(EXISTS (SELECT 1 FROM commandes c WHERE c.client_id = p.client_id AND c.date > p.premiere AND c.date <= date(p.premiere, '+60 days'))) AS revenus\nFROM premieres p\nWHERE premiere >= '2026-01-01' AND premiere < '2027-01-01'\nGROUP BY mois ORDER BY mois"},
    {"id": "doublons", "niveau": 1, "titre": "Trouver les doublons", "theme": "Qualité des données",
     "enonce": "Trouve les noms de clients présents plusieurs fois. Colonnes : nom, nb. Trie par nom.",
     "indice": "GROUP BY puis HAVING COUNT(*) > 1.",
     "solution": "SELECT nom, COUNT(*) AS nb FROM clients GROUP BY nom HAVING COUNT(*) > 1 ORDER BY nom"},
]
_PAR_ID = {e["id"]: e for e in EXERCICES}


def _base() -> sqlite3.Connection:
    """Données fictives, identiques à chaque fois (graine fixe)."""
    c = sqlite3.connect(":memory:", check_same_thread=False)
    c.executescript(SCHEMA)
    r = random.Random(42)
    prenoms = "Lina Hugo Inès Adam Jade Noah Sarah Louis Yasmine Paul Emma Karim Léa Tom Nina Rayan Alice Malo Zoé Idris".split()
    villes = ["Paris", "Lyon", "Lille", "Nantes", "Argenteuil", "Bordeaux"]
    noms = [f"{p} {n}" for p in prenoms for n in ("Martin", "Bernard", "Petit")]
    r.shuffle(noms)
    noms = noms[:48] + noms[:2]
    c.executemany("INSERT INTO clients VALUES (?,?,?,?)", [(i, n, r.choice(villes), f"2025-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}") for i, n in enumerate(noms, 1)])
    produits = [("Clavier", "Informatique", 49.9), ("Écran 27 pouces", "Informatique", 229.0), ("Souris", "Informatique", 24.5), ("Bureau assis-debout", "Mobilier", 349.0),
                ("Chaise ergonomique", "Mobilier", 189.0), ("Lampe", "Mobilier", 39.0), ("Casque audio", "Audio", 119.0), ("Enceinte", "Audio", 79.0), ("Micro", "Audio", 89.0)]
    c.executemany("INSERT INTO produits VALUES (?,?,?,?)", [(i, *p) for i, p in enumerate(produits, 1)])
    commandes, lignes = [], []
    for i in range(1, 241):
        commandes.append((i, r.randint(1, 44), f"2026-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}", r.choices(["livrée", "annulée", "en cours"], [80, 12, 8])[0]))
        for p in r.sample(range(1, 10), r.randint(1, 3)):
            lignes.append((i, p, r.randint(1, 4)))
    c.executemany("INSERT INTO commandes VALUES (?,?,?,?)", commandes)
    c.executemany("INSERT INTO lignes VALUES (?,?,?)", lignes)
    services = ["Finance", "IT", "RH", "Ventes"]
    salaries = []
    for i in range(1, 41):
        manager = None if i <= 4 else (i % 4) + 1
        entree = f"{r.randint(2019, 2025)}-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}"
        sortie = f"2026-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}" if i > 4 and r.random() < 0.22 else None
        salaire = r.randrange(52000, 70000, 1000) if i <= 4 else r.randrange(30000, 60000, 500)
        salaries.append((i, f"{r.choice(prenoms)} {chr(64 + (i - 1) % 26 + 1)}{i}.", services[(i % 4)], manager, salaire, entree, sortie))
    c.executemany("INSERT INTO salaries VALUES (?,?,?,?,?,?,?)", salaries)
    c.commit()
    return c


_AUTORISES = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)}


_ERREURS = [
    (r"no such table: (.+)", r"La table « \1 » n'existe pas."), (r"no such column: (.+)", r"La colonne « \1 » n'existe pas."),
    (r"ambiguous column name: (.+)", r"La colonne « \1 » existe dans plusieurs tables : précise laquelle."),
    (r'near "(.+?)": syntax error', r"Erreur de syntaxe près de « \1 »."), (r"incomplete input", "La requête n'est pas terminée."),
    (r"no such function: (.+)", r"La fonction « \1 » n'existe pas dans SQLite."), (r"misuse of aggregate.*", "Une fonction d'agrégation est mal placée : pense à HAVING ou à une sous-requête."),
    (r"misuse of window function.*", "Une fonction de fenêtrage ne va pas dans WHERE : passe par une sous-requête."),
    (r"SELECTs to the left and right of (.+?) do not have the same number of result columns", r"Les deux SELECT autour de \1 n'ont pas le même nombre de colonnes."),
]


def _en_francais(message: str) -> str:
    for motif, texte in _ERREURS:
        if re.search(motif, message):
            return re.sub(rf".*?{motif}.*", texte, message, count=1, flags=re.S)
    return message


def executer(requete: str, limite: int = 200) -> dict[str, Any]:
    """Exécute une requête en lecture seule, avec un temps et un nombre de lignes limités."""
    requete = requete.strip().rstrip(";").strip()
    if not requete:
        return {"erreur": "Écris une requête."}
    if len(requete) > 8000:
        return {"erreur": "Requête trop longue."}
    c = _base()

    def autoriser(action, arg1, arg2, base, source):
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in ("load_extension", "readfile", "writefile", "randomblob", "zeroblob"):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK if action in _AUTORISES else sqlite3.SQLITE_DENY

    fin = time.monotonic() + 2
    c.set_authorizer(autoriser)
    c.set_progress_handler(lambda: 1 if time.monotonic() > fin else 0, 5000)
    try:
        cur = c.execute(requete)
        colonnes = [d[0] for d in cur.description or []]
        lignes = cur.fetchmany(limite + 1)
        return {"colonnes": colonnes, "lignes": [list(x) for x in lignes[:limite]], "tronque": len(lignes) > limite}
    except sqlite3.Error as e:
        message = str(e)
        if "interrupted" in message:
            message = "Requête trop longue : plus de 2 secondes."
        elif "not authorized" in message or "prohibited" in message:
            message = "Seules les requêtes de lecture (SELECT) sont permises."
        elif "one statement" in message:
            message = "Une seule requête à la fois."
        return {"erreur": _en_francais(message)}
    finally:
        c.close()


def _normal(lignes: list[list[Any]]) -> list[tuple]:
    return [tuple(round(v, 2) if isinstance(v, float) else v for v in x) for x in lignes]


def corriger(exercice: str, requete: str) -> dict[str, Any]:
    """Compare le résultat à celui de la solution (valeurs et ordre des lignes, pas les noms de colonnes)."""
    attendu = executer(_PAR_ID[exercice]["solution"], 1000)
    obtenu = executer(requete, 1000)
    if "erreur" in obtenu:
        return {"juste": False, "message": obtenu["erreur"], "resultat": obtenu}
    a, o = _normal(attendu["lignes"]), _normal(obtenu["lignes"])
    if a == o:
        message, juste = "C'est juste.", True
    elif len(obtenu["colonnes"]) != len(attendu["colonnes"]):
        message, juste = f"{len(attendu['colonnes'])} colonnes attendues, tu en as {len(obtenu['colonnes'])}.", False
    elif len(a) != len(o):
        message, juste = f"{len(a)} lignes attendues, tu en as {len(o)}.", False
    elif sorted(map(repr, a)) == sorted(map(repr, o)):
        message, juste = "Les bonnes lignes, mais pas dans l'ordre demandé.", False
    else:
        ecart = next(i for i, (x, y) in enumerate(zip(a, o, strict=True), 1) if x != y)
        message, juste = f"Première différence à la ligne {ecart}.", False
    obtenu["lignes"] = obtenu["lignes"][:200]
    return {"juste": juste, "message": message, "resultat": obtenu}


def schema() -> list[dict[str, Any]]:
    c = _base()
    tables = [t for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY rowid")]
    sortie = [{"nom": t, "colonnes": [{"nom": x[1], "type": x[2]} for x in c.execute(f"PRAGMA table_info({t})")],
               "lignes": c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]} for t in tables]
    c.close()
    return sortie


def exercices() -> list[dict[str, Any]]:
    return [{k: v for k, v in e.items() if k != "solution"} for e in EXERCICES]


def solution(exercice: str) -> str:
    return _PAR_ID[exercice]["solution"]
