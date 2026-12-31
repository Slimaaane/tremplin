"""Sites qui regroupent des offres et proposent une API ouverte ou avec clé gratuite."""

from __future__ import annotations

import time
from datetime import timedelta

import httpx

from .. import analyse, coffre
from ..config import lire_date, maintenant
from .base import ErreurSource, OffreBrute, date_s, json_de


def arbeitnow(c: httpx.Client, recherche: dict) -> tuple[int, list[OffreBrute]]:
    """API publique, sans clé. Surtout de l'Allemagne, avec quelques postes à Paris."""
    lues, sortie = 0, []
    for page in range(1, 6):
        lot = json_de(c, "https://www.arbeitnow.com/api/job-board-api", page=page).get("data", [])
        lues += len(lot)
        for j in lot:
            titre, lieu = j.get("title", ""), j.get("location") or ""
            if analyse.famille(titre) is None or not (analyse.lieu(lieu)["pays"] == "FR"):
                continue
            sortie.append(OffreBrute(
                source="arbeitnow", ref=j["slug"], titre=titre, entreprise=j.get("company_name", ""), url=j.get("url", ""),
                description=j.get("description", ""), lieux=[lieu], pays="FR", contrat=" ".join(j.get("job_types") or []),
                teletravail="remote" if j.get("remote") else None, publiee_le=date_s(j.get("created_at")),
            ))
        if len(lot) < 100:
            break
        time.sleep(0.6)
    return lues, sortie


def jobicy(c: httpx.Client, recherche: dict) -> tuple[int, list[OffreBrute]]:
    """Télétravail accessible depuis la France. API publique, sans clé."""
    vues: dict[str, OffreBrute] = {}
    lues = 0
    for tag in ("data", "analyst", "business intelligence"):
        try:
            lot = json_de(c, "https://jobicy.com/api/v2/remote-jobs", count=50, geo="france", tag=tag).get("jobs") or []
        except ErreurSource as e:
            if "404" in str(e):  # Jobicy répond 404 quand la recherche est vide
                continue
            raise
        lues += len(lot)
        for j in lot:
            titre = j.get("jobTitle", "")
            if analyse.famille(titre) is None:
                continue
            vues[str(j["id"])] = OffreBrute(
                source="jobicy", ref=str(j["id"]), titre=titre, entreprise=j.get("companyName", ""), url=j.get("url", ""),
                description=j.get("jobDescription") or j.get("jobExcerpt") or "", lieux=["France"], pays="FR",
                contrat=" ".join(j.get("jobType") or []), teletravail="total", publiee_le=lire_date(j.get("pubDate")),
            )
        time.sleep(0.4)
    return lues, list(vues.values())


def adzuna(c: httpx.Client, recherche: dict) -> tuple[int, list[OffreBrute]]:
    """Agrège beaucoup de sites français. Demande une clé gratuite (developer.adzuna.com)."""
    ident, cle = coffre.lire("adzuna_id"), coffre.lire("adzuna_cle")
    if not (ident and cle):
        raise ErreurSource("Clé à renseigner dans Réglages.")
    vues: dict[str, OffreBrute] = {}
    lues = 0
    lieu = "Île-de-France" if recherche["regions"] == ["11"] else ""
    for mots in recherche["mots_cles"][:6]:
        params = {"app_id": ident, "app_key": cle, "what": mots, "results_per_page": 50, "max_days_old": 30,
                  "sort_by": "date", "content-type": "application/json"}
        if lieu:
            params["where"] = lieu
        try:
            r = c.get("https://api.adzuna.com/v1/api/jobs/fr/search/1", params=params)
        except httpx.HTTPError as e:
            raise ErreurSource("Connexion impossible.") from e
        if r.status_code in (400, 401, 403):
            raise ErreurSource("Clé refusée par Adzuna : vérifie l'identifiant et la clé.")
        if r.status_code != 200:
            raise ErreurSource(f"Refus du serveur ({r.status_code}).")
        lot = r.json().get("results", [])
        lues += len(lot)
        for j in lot:
            if analyse.famille(j.get("title", "")) is None:
                continue
            devine = str(j.get("salary_is_predicted", "0")) == "1"
            zone = j.get("location") or {}
            vues[str(j["id"])] = OffreBrute(
                source="adzuna", ref=str(j["id"]), titre=j.get("title", ""), entreprise=(j.get("company") or {}).get("display_name") or "",
                url=j.get("redirect_url", ""), description=j.get("description", ""),
                lieux=[zone.get("display_name") or "", *(reversed(zone.get("area") or []))], pays="FR",
                contrat=f"{j.get('contract_type') or ''} {'full time' if j.get('contract_time') == 'full_time' and not j.get('contract_type') else ''}",
                salaire_min=None if devine else _entier(j.get("salary_min")), salaire_max=None if devine else _entier(j.get("salary_max")),
                publiee_le=lire_date(j.get("created")),
            )
        time.sleep(0.5)
    return lues, list(vues.values())


def _entier(v) -> int | None:
    return int(v) if v and 18_000 <= float(v) <= 250_000 else None


_jeton: dict = {}


def _jeton_france_travail(c: httpx.Client) -> str:
    if _jeton.get("fin") and _jeton["fin"] > maintenant():
        return _jeton["valeur"]
    ident, secret = coffre.lire("ft_id"), coffre.lire("ft_secret")
    if not (ident and secret):
        raise ErreurSource("Accès à renseigner dans Réglages.")
    try:
        r = c.post(
            "https://entreprise.francetravail.fr/connexion/oauth2/access_token",
            params={"realm": "/partenaire"},
            data={"grant_type": "client_credentials", "client_id": ident, "client_secret": secret, "scope": "api_offresdemploiv2 o2dsoffre"},
        )
    except httpx.HTTPError as e:
        raise ErreurSource("Connexion impossible.") from e
    if r.status_code != 200 or "access_token" not in r.text:
        raise ErreurSource("Accès refusé par France Travail : vérifie l'identifiant, le secret et l'API « Offres d'emploi v2 ».")
    d = r.json()
    _jeton.update(valeur=d["access_token"], fin=maintenant() + timedelta(seconds=int(d.get("expires_in", 1200)) - 60))
    return _jeton["valeur"]


def france_travail(c: httpx.Client, recherche: dict) -> tuple[int, list[OffreBrute]]:
    """API officielle Offres d'emploi v2 (accès sur habilitation)."""
    entetes = {"Authorization": f"Bearer {_jeton_france_travail(c)}"}
    vues: dict[str, OffreBrute] = {}
    lues = 0
    for mots in recherche["mots_cles"][:6]:
        params = {"motsCles": mots, "range": "0-149", "publieeDepuis": 31, "sort": 1}
        if recherche["regions"]:
            params["region"] = ",".join(recherche["regions"][:5])
        try:
            r = c.get("https://api.francetravail.io/partenaire/offresdemploi/v2/offres/search", params=params, headers=entetes)
        except httpx.HTTPError as e:
            raise ErreurSource("Connexion impossible.") from e
        if r.status_code == 204:
            continue
        if r.status_code not in (200, 206):
            raise ErreurSource(f"Refus de France Travail ({r.status_code}).")
        lot = r.json().get("resultats", [])
        lues += len(lot)
        for j in lot:
            if analyse.famille(j.get("intitule", "")) is None:
                continue
            origine = j.get("origineOffre") or {}
            postuler = (j.get("contact") or {}).get("urlPostulation") or origine.get("urlOrigine") or ""
            vues[j["id"]] = OffreBrute(
                source="france_travail", ref=j["id"], titre=j.get("intitule", ""),
                entreprise=(j.get("entreprise") or {}).get("nom") or "Entreprise non communiquée",
                url=f"https://candidat.francetravail.fr/offres/recherche/detail/{j['id']}", url_postuler=postuler,
                description=j.get("description", ""), lieux=[(j.get("lieuTravail") or {}).get("libelle") or ""], pays="FR",
                contrat="Alternance" if j.get("alternance") else j.get("typeContrat") or "",
                salaire_texte=(j.get("salaire") or {}).get("libelle"), publiee_le=lire_date(j.get("dateCreation")),
                experience=j.get("experienceLibelle") or "", email=(j.get("contact") or {}).get("courriel"),
            )
        time.sleep(0.4)
    return lues, list(vues.values())


AGREGATEURS = {
    "arbeitnow": ("Arbeitnow", arbeitnow),
    "jobicy": ("Jobicy", jobicy),
    "adzuna": ("Adzuna", adzuna),
    "france_travail": ("France Travail", france_travail),
}
