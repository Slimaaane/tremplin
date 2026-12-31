import pytest

from app import sql_bac as b


@pytest.mark.parametrize("ident", [e["id"] for e in b.EXERCICES])
def test_solutions(ident):
    r = b.executer(b.solution(ident))
    assert "erreur" not in r and r["lignes"], r
    assert b.corriger(ident, b.solution(ident))["juste"]


@pytest.mark.parametrize("requete", ["DROP TABLE clients", "INSERT INTO clients VALUES (99,'a','b','c')", "PRAGMA table_info(clients)", "ATTACH DATABASE '/tmp/x.db' AS x",
                                     "SELECT load_extension('x')", "SELECT 1; SELECT 2", "UPDATE clients SET nom='x'"])
def test_ecriture_interdite(requete):
    assert "erreur" in b.executer(requete)


def test_requete_infinie_coupee():
    r = b.executer("WITH RECURSIVE t(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM t) SELECT COUNT(*) FROM t")
    assert "2 secondes" in r["erreur"]


def test_correction_explique_l_ecart():
    assert b.executer("SELECT nom FROM client")["erreur"] == "La table « client » n'existe pas."
    assert b.executer("SELECT nm FROM clients")["erreur"] == "La colonne « nm » n'existe pas."
    assert b.executer("SELECT nom FORM clients WHERE")["erreur"].startswith("Erreur de syntaxe")
    assert "lignes attendues" in b.corriger("sans_commande", "SELECT id, nom FROM clients")["message"]
    assert "colonnes attendues" in b.corriger("deuxieme_salaire", "SELECT nom, salaire FROM salaries")["message"]
    assert "ordre" in b.corriger("doublons", "SELECT nom, COUNT(*) FROM clients GROUP BY nom HAVING COUNT(*) > 1 ORDER BY nom DESC")["message"]
