"""Pages carrières des entreprises suivies, via les API publiques de leurs outils de recrutement."""

from __future__ import annotations

import html
import re

import httpx

from .. import analyse
from ..config import lire_date
from .base import ErreurSource, OffreBrute, client, date_ms, json_de

ADRESSES = {
    "greenhouse": r"greenhouse\.io/(?:v1/boards/|embed/job_board\?for=)?([\w-]+)",
    "lever": r"(?:jobs(?:\.eu)?\.lever\.co|api\.lever\.co/v0/postings)/([\w.-]+)",
    "ashby": r"(?:jobs\.ashbyhq\.com|posting-api/job-board)/([\w.%-]+)",
    "smartrecruiters": r"smartrecruiters\.com/(?:v1/companies/)?([\w-]+)",
    "recruitee": r"([\w-]+)\.recruitee\.com",
    "workable": r"apply\.workable\.com/(?:api/v1/widget/accounts/)?([\w-]+)",
    "teamtailor": r"([\w-]+)\.teamtailor\.com",
}


_PAGES = {
    "greenhouse": "https://boards.greenhouse.io/{}", "lever": "https://jobs.lever.co/{}", "ashby": "https://jobs.ashbyhq.com/{}", "smartrecruiters": "https://careers.smartrecruiters.com/{}",
    "recruitee": "https://{}.recruitee.com", "workable": "https://apply.workable.com/{}/", "teamtailor": "https://{}.teamtailor.com",
}


def page(e: dict) -> str:
    """Adresse de la page carrières d'une entreprise suivie."""
    return _PAGES[e["type"]].format(e["slug"]) if e.get("type") in _PAGES else ""


def reconnaitre_adresse(url: str) -> tuple[str, str] | None:
    """URL d'une page carrières -> (type d'outil, identifiant de l'entreprise)."""
    for outil, motif in ADRESSES.items():
        m = re.search(motif, url)
        if m and m.group(1) not in ("embed", "v1", "api", "www", "careers", "app"):
            return outil, m.group(1)
    return None


def _interessant(titre: str) -> bool:
    return analyse.famille(titre) is not None


def _greenhouse(c: httpx.Client, e: dict) -> list[OffreBrute]:
    d = json_de(c, f"https://boards-api.greenhouse.io/v1/boards/{e['slug']}/jobs", content="true")
    sortie = []
    for j in d.get("jobs", []):
        meta = " ".join(str(m.get("value") or "") for m in j.get("metadata") or [] if isinstance(m, dict))
        sortie.append(OffreBrute(
            source=f"greenhouse:{e['slug']}", ref=str(j["id"]), titre=j.get("title", ""), entreprise=e["nom"],
            url=j.get("absolute_url", ""), url_postuler=(j.get("absolute_url") or "") + "#app",
            description=html.unescape(j.get("content") or ""), lieux=re.split(r"\s*[;|]\s*", (j.get("location") or {}).get("name") or ""),
            contrat=meta[:200], publiee_le=lire_date(j.get("first_published") or j.get("updated_at")),
        ))
    return sortie


def _lever(c: httpx.Client, e: dict) -> list[OffreBrute]:
    d = json_de(c, f"https://api.lever.co/v0/postings/{e['slug']}", mode="json")
    sortie = []
    for j in d if isinstance(d, list) else []:
        cat = j.get("categories") or {}
        listes = "".join(f"<h3>{html.escape(x.get('text', ''))}</h3><ul>{x.get('content', '')}</ul>" for x in j.get("lists") or [])
        corps = (j.get("opening") or "") + (j.get("description") or "") + listes + (j.get("additional") or "")
        if len(re.sub(r"<[^>]+>|\s", "", corps)) < 40:
            corps = j.get("descriptionPlain") or ""
        fourchette = j.get("salaryRange") or {}
        annuel = fourchette.get("currency") == "EUR" and "year" in str(fourchette.get("interval", ""))
        sortie.append(OffreBrute(
            source=f"lever:{e['slug']}", ref=j["id"], titre=j.get("text", ""), entreprise=e["nom"],
            url=j.get("hostedUrl", ""), url_postuler=j.get("applyUrl", ""), description=corps,
            lieux=cat.get("allLocations") or [cat.get("location") or ""], pays=j.get("country"),
            contrat=cat.get("commitment") or "", teletravail=_lieu_de_travail(j), publiee_le=date_ms(j.get("createdAt")),
            salaire_min=fourchette.get("min") if annuel else None, salaire_max=fourchette.get("max") if annuel else None,
        ))
    return sortie


_PAYS = {"france": "FR", "fr": "FR", "germany": "DE", "deutschland": "DE", "spain": "ES", "united kingdom": "GB", "uk": "GB",
         "united states": "US", "usa": "US", "italy": "IT", "portugal": "PT", "netherlands": "NL", "belgium": "BE", "ireland": "IE",
         "poland": "PL", "canada": "CA", "switzerland": "CH", "singapore": "SG", "japan": "JP", "india": "IN", "brazil": "BR",
         "australia": "AU", "denmark": "DK", "sweden": "SE", "austria": "AT", "israel": "IL", "morocco": "MA", "tunisia": "TN"}


def _ashby(c: httpx.Client, e: dict) -> list[OffreBrute]:
    d = json_de(c, f"https://api.ashbyhq.com/posting-api/job-board/{e['slug']}", includeCompensation="true")
    sortie = []
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        adresse = ((j.get("address") or {}).get("postalAddress")) or {}
        lieux = [", ".join(x for x in (adresse.get("addressLocality"), adresse.get("addressRegion")) if x), j.get("location") or ""]
        lieux += [x.get("location", "") for x in j.get("secondaryLocations") or []]
        pays = _PAYS.get(str(adresse.get("addressCountry") or "").strip().lower())
        if any("france" in x.lower() or "paris" in x.lower() for x in lieux):
            pays = "FR"
        sortie.append(OffreBrute(
            source=f"ashby:{e['slug']}", ref=j["id"], titre=j.get("title", ""), entreprise=e["nom"],
            url=j.get("jobUrl", ""), url_postuler=j.get("applyUrl", ""), description=j.get("descriptionHtml") or j.get("descriptionPlain") or "",
            lieux=lieux, pays=pays, contrat=j.get("employmentType") or "",
            teletravail=_lieu_de_travail(j) or ("remote" if j.get("isRemote") else None),
            salaire_texte=(j.get("compensation") or {}).get("compensationTierSummary"), publiee_le=lire_date(j.get("publishedAt")),
        ))
    return sortie


DETAILS_MAX = 60  # nouvelles offres détaillées par entreprise et par passage ; la suite au passage suivant


def _smartrecruiters(c: httpx.Client, e: dict, connues: set[str], recherche: dict) -> tuple[int, list[OffreBrute]]:
    base = f"https://api.smartrecruiters.com/v1/companies/{e['slug']}/postings"
    resumes: dict[str, tuple[dict, dict]] = {}
    decalage = 0
    while decalage < 1500:
        page = json_de(c, base, limit=100, offset=decalage, country="fr")
        lot = page.get("content", [])
        for j in lot:
            if _interessant(j.get("name", "")):
                resumes[str(j["id"])] = (j, _position(j.get("location") or {}))
        decalage += 100
        if len(lot) < 100:
            break

    def priorite(paire: tuple[dict, dict]) -> tuple[bool, bool]:
        j, zone = paire
        return zone["region"] not in recherche["regions"], analyse.famille(j["name"]) not in recherche["familles"]

    source, sortie, details = f"smartrecruiters:{e['slug']}", [], 0
    for j, _ in sorted(resumes.values(), key=priorite):
        if str(j["id"]) not in connues:
            if details >= DETAILS_MAX:
                continue
            details += 1
            try:
                j = json_de(c, f"{base}/{j['id']}")
            except ErreurSource:
                continue
        sortie.append(_annonce_smartrecruiters(source, e["nom"], j))
    return page.get("totalFound", len(resumes)), sortie


def _annonce_smartrecruiters(source: str, entreprise: str, j: dict) -> OffreBrute:
    """Résumé de la liste ou fiche détaillée : la description n'est que dans la seconde."""
    lieu = j.get("location") or {}
    sections = (j.get("jobAd") or {}).get("sections") or {}
    blocs = (sections.get(k) or {} for k in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"))
    return OffreBrute(
        source=source, ref=str(j["id"]), titre=j.get("name", ""), entreprise=entreprise,
        url=j.get("postingUrl") or "", url_postuler=j.get("applyUrl") or "",
        description="".join(f"<h3>{html.escape(s.get('title') or '')}</h3>{s['text']}" for s in blocs if s.get("text")),
        lieux=[lieu.get("city") or lieu.get("fullLocation") or ""], gps=_gps(lieu), pays=(lieu.get("country") or "").upper() or None,
        contrat=(j.get("typeOfEmployment") or {}).get("label") or "",
        teletravail="hybride" if lieu.get("hybrid") else "remote" if lieu.get("remote") else None,
        publiee_le=lire_date(j.get("releasedDate")),
    )


def _lieu_de_travail(j: dict) -> str | None:
    """Lever et Ashby ont un champ dédié : « remote » y veut bien dire 100 % à distance."""
    valeur = str(j.get("workplaceType") or "").lower()
    return "total" if valeur == "remote" else valeur or None


def _gps(lieu: dict) -> tuple[float, float] | None:
    try:
        lat, lon = float(lieu["latitude"]), float(lieu["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    return (lat, lon) if 41 < lat < 51.6 and -5.5 < lon < 10 else None


def _position(lieu: dict) -> dict:
    ville, point = lieu.get("city") or "", _gps(lieu)
    return analyse.situer(ville, *point) if point else analyse.lieu(ville, "FR")


def _recruitee(c: httpx.Client, e: dict) -> list[OffreBrute]:
    d = json_de(c, f"https://{e['slug']}.recruitee.com/api/offers/")
    return [OffreBrute(
        source=f"recruitee:{e['slug']}", ref=str(j["id"]), titre=j.get("title", ""), entreprise=e["nom"],
        url=j.get("careers_url", ""), url_postuler=j.get("careers_apply_url", ""),
        description=(j.get("description") or "") + (j.get("requirements") or ""), lieux=[j.get("location") or j.get("city") or ""],
        pays=j.get("country_code"), contrat=(j.get("employment_type_code") or "").replace("_", " "),
        teletravail="remote" if j.get("remote") else "hybride" if j.get("hybrid") else None, publiee_le=lire_date(j.get("published_at") or j.get("created_at")),
    ) for j in d.get("offers", [])]


def _workable(c: httpx.Client, e: dict) -> list[OffreBrute]:
    d = json_de(c, f"https://apply.workable.com/api/v1/widget/accounts/{e['slug']}", details="true")
    return [OffreBrute(
        source=f"workable:{e['slug']}", ref=j.get("shortcode", ""), titre=j.get("title", ""), entreprise=e["nom"],
        url=j.get("url", ""), url_postuler=j.get("application_url", ""), description=j.get("description") or "",
        lieux=[", ".join(x for x in (j.get("city"), j.get("country")) if x)], pays=_PAYS.get(str(j.get("country") or "").lower()),
        contrat=j.get("employment_type") or "", teletravail="remote" if j.get("telecommuting") else None,
        publiee_le=lire_date(j.get("published_on") or j.get("created_at")),
    ) for j in d.get("jobs", [])]


def _teamtailor(c: httpx.Client, e: dict) -> list[OffreBrute]:
    """Flux public du site carrières (JSON Feed) : chaque annonce y porte sa fiche schema.org, avec lieu et salaire."""
    annonces: list[dict] = []
    for page in range(1, 11):  # cent annonces par page
        d = json_de(c, f"https://{e['slug']}.teamtailor.com/jobs.json", **({"page": page, "per_page": 100} if page > 1 else {}))
        annonces += d.get("items", [])
        if not d.get("next_url"):
            break
    sortie = []
    for j in annonces:
        fiche = j.get("_jobposting") or {}
        adresses = [x.get("address") or {} for x in fiche.get("jobLocation") or []]
        bas, haut = _salaire_annuel(fiche.get("baseSalary") or {})
        sortie.append(OffreBrute(
            source=f"teamtailor:{e['slug']}", ref=str((fiche.get("identifier") or {}).get("value") or j["id"]), titre=j.get("title", ""), entreprise=e["nom"],
            url=j.get("url", ""), url_postuler=f"{j['url']}/applications/new" if j.get("url") else "", description=j.get("content_html") or "",
            lieux=[a.get("addressLocality") or "" for a in adresses], pays=next((a["addressCountry"] for a in adresses if a.get("addressCountry") == "FR"), adresses[0].get("addressCountry") if adresses else None),
            contrat="stage" if fiche.get("employmentType") == "INTERN" else "",  # les autres valeurs sont souvent mal remplies
            teletravail="remote" if fiche.get("jobLocationType") == "TELECOMMUTE" else None,
            salaire_min=bas, salaire_max=haut, publiee_le=lire_date(j.get("date_published")),
        ))
    return sortie


def _salaire_annuel(paie: dict) -> tuple[int | None, int | None]:
    """baseSalary de schema.org -> fourchette annuelle en euros."""
    v = paie.get("value") or {}
    if paie.get("currency") != "EUR" or v.get("unitText") != "YEAR":
        return None, None
    try:
        bas, haut = (int(float(v.get(k) or v.get("value") or 0)) for k in ("minValue", "maxValue"))
    except ValueError:
        return None, None
    return (bas, haut or bas) if 15_000 <= bas <= 300_000 else (None, None)


OUTILS = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby, "smartrecruiters": _smartrecruiters,
          "recruitee": _recruitee, "workable": _workable, "teamtailor": _teamtailor}


def lire(c: httpx.Client, entreprise: dict, connues: set[str], recherche: dict) -> tuple[int, list[OffreBrute]]:
    """Offres data d'une entreprise -> (nombre total lu, offres gardées)."""
    fonction = OUTILS.get(entreprise["type"])
    if not fonction:
        raise ErreurSource(f"Outil inconnu : {entreprise['type']}")
    try:
        if fonction is _smartrecruiters:
            return fonction(c, entreprise, connues, recherche)
        offres = fonction(c, entreprise)
    except (KeyError, TypeError, AttributeError) as err:
        raise ErreurSource("Le format de la réponse a changé.") from err
    return len(offres), [o for o in offres if _interessant(o.titre)]


def une_offre(url: str, entreprises: list[dict] = ()) -> OffreBrute | None:
    """Lien vers une annonce d'un outil connu : son API publique en dit plus que la page. None si elle n'y est pas."""
    trouve = reconnaitre_adresse(url)
    if not trouve:
        return None
    outil, slug = trouve
    nom = next((e["nom"] for e in entreprises if e["type"] == outil and e["slug"].lower() == slug.lower()), None)
    entreprise = {"type": outil, "slug": slug, "nom": nom or re.sub(r"[-_.]+", " ", slug).strip().title()}
    try:
        with client() as c:
            if outil == "smartrecruiters":
                numero = re.search(r"/(\d{9,})", url)
                if not numero:
                    return None
                j = json_de(c, f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{numero.group(1)}")
                return _annonce_smartrecruiters(f"smartrecruiters:{slug}", nom or (j.get("company") or {}).get("name") or entreprise["nom"], j)
            offres = OUTILS[outil](c, entreprise)
    except (ErreurSource, KeyError, TypeError, AttributeError):
        return None
    adresse = url.split("?")[0].rstrip("/")
    return next((o for o in offres if o.ref and (o.ref in url or o.url.split("?")[0].rstrip("/") == adresse)), None)
