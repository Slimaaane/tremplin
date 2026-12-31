import json

import anthropic
import httpx2
import pytest

from app import garde, ia


def _client(repondre):
    return anthropic.Anthropic(api_key="test", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(repondre)))


def _message(texte, stop="end_turn"):
    return {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": stop, "stop_sequence": None,
            "content": [{"type": "text", "text": texte}] if texte else [], "usage": {"input_tokens": 1, "output_tokens": 1}}


def test_forme_de_la_demande_api():
    vu = {}

    def repondre(requete):
        vu.update(json.loads(requete.content), beta=requete.headers.get("anthropic-beta"))
        return httpx2.Response(200, json=_message(json.dumps({"categorie": "refus", "raison": "ne pas donner suite"})))

    r = ia._par_api("consigne", "demande", ia.ClasseCourriel, "claude-opus-5-6", _client(repondre))
    assert r.categorie == "refus"
    assert vu["model"] == "claude-opus-5-6" and vu["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in vu["beta"]
    assert vu["output_config"]["effort"] == "medium" and vu["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in vu and "tools" not in vu


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_reponse_incomplete_refusee(stop):
    with pytest.raises(ia.IndisponibleIA):
        ia._par_api("c", "d", ia.ClasseCourriel, "claude-opus-5-6", _client(lambda r: httpx2.Response(200, json=_message("", stop))))


def test_cle_refusee():
    erreur = {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}
    with pytest.raises(ia.IndisponibleIA, match="Clé API refusée"):
        ia._par_api("c", "d", ia.ClasseCourriel, "claude-opus-5-6", _client(lambda r: httpx2.Response(401, json=erreur)))


def test_garde_refuse_les_inventions(profil):
    assert garde.verifier("Tableaux de bord Power BI et mesures DAX pour des clients", profil) == []
    problemes = garde.verifier("J'ai déployé 12 dashboards et migré un entrepôt vers Snowflake, avec 40 % de gain", profil)
    assert len(problemes) == 3


def test_garde_compare_a_la_realisation_d_origine(profil):
    original = "Suivi d'indicateurs clés dans Power BI : absentéisme, turnover, churn"
    assert garde.verifier_cv("Suivi de KPI RH dans Power BI (absentéisme, turnover, churn)", original, profil) == []
    assert garde.verifier_cv("Suivi de 15 KPI dans Power BI avec Airflow", original, profil)


def test_adaptation_filtree(exemple, s, monkeypatch):
    offre = ia.Offre(source="t", ref_externe="1", titre="Data Analyst", entreprise="X", lieu="Paris", description="SQL")
    reponse = ia.AdaptationCV(
        titre="Data Analyst Power BI", accroche="10 ans d'expérience sur Snowflake.",
        reformulations=[{"id": "or_ventes", "texte": "Tableaux de bord Power BI des ventes, suivis chaque semaine par 4 équipes."},
                        {"id": "or_modele", "texte": "Modélisation en étoile et DAX, 60 % de temps gagné"}, {"id": "inconnu", "texte": "x"}],
        projets=["velos", "inexistant"], conseils=["a"])
    monkeypatch.setattr(ia, "interroger", lambda *a, **k: reponse)
    r = ia.adapter_cv(s, exemple, offre, "fr")
    assert r["titre"] == "Data Analyst Power BI" and "accroche" not in r
    assert r["reformulations"] == {"or_ventes": "Tableaux de bord Power BI des ventes, suivis chaque semaine par 4 équipes"}
    assert r["projets"] == ["velos"] and len(r["refus"]) == 2
