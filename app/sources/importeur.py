"""Ajout d'une offre trouvée ailleurs : par lien, par texte collé ou par le favori du navigateur."""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from hashlib import sha256
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from .. import analyse
from ..config import lire_date
from . import ats
from .base import ErreurSource, OffreBrute

NAVIGATEUR = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Tremplin/1.0"
TAILLE_MAX = 4_000_000


def _verifier(url: str) -> str:
    """Refuse tout ce qui n'est pas un site public (localhost, box internet, réseau privé...)."""
    p = urlparse(url.strip())
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ErreurSource("Colle une adresse complète, qui commence par https://.")
    if p.port not in (None, 80, 443):
        raise ErreurSource("Port non autorisé.")
    try:
        adresses = {a[4][0] for a in socket.getaddrinfo(p.hostname, p.port or 443, proto=socket.IPPROTO_TCP)}
    except OSError as e:
        raise ErreurSource("Site introuvable.") from e
    for a in adresses:
        if not ipaddress.ip_address(a.split("%")[0]).is_global:
            raise ErreurSource("Cette adresse n'est pas sur internet.")
    return urlunparse(p._replace(fragment=""))


def telecharger(url: str) -> tuple[str, str]:
    """Page web -> (adresse finale, HTML). Chaque redirection est revérifiée."""
    with httpx.Client(headers={"User-Agent": NAVIGATEUR, "Accept-Language": "fr,en;q=0.8"}, timeout=20) as c:
        for _ in range(6):
            url = _verifier(url)
            try:
                with c.stream("GET", url) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code in (401, 403, 429, 999):
                        raise ErreurSource("Ce site bloque la lecture automatique. Colle le texte de l'offre, ou utilise le favori Tremplin.")
                    if r.status_code >= 400:
                        raise ErreurSource(f"La page répond {r.status_code} : l'offre a peut-être été retirée.")
                    if "html" not in r.headers.get("content-type", "html"):
                        raise ErreurSource("Ce lien ne mène pas à une page web.")
                    contenu = b""
                    for morceau in r.iter_bytes():
                        contenu += morceau
                        if len(contenu) > TAILLE_MAX:
                            break
                    return url, contenu.decode(r.encoding or "utf-8", errors="replace")
            except httpx.HTTPError as e:
                raise ErreurSource("Site injoignable.") from e
    raise ErreurSource("Trop de redirections.")


def _fiche(donnees) -> dict | None:
    """Cherche un JobPosting (schema.org) dans un bloc JSON-LD."""
    if isinstance(donnees, list):
        return next((f for f in map(_fiche, donnees) if f), None)
    if isinstance(donnees, dict):
        types = donnees.get("@type")
        if "JobPosting" in (types if isinstance(types, list) else [types]):
            return donnees
        for cle in ("@graph", "mainEntity", "itemListElement"):
            if cle in donnees and (f := _fiche(donnees[cle])):
                return f
    return None


def _texte(v) -> str:
    if isinstance(v, dict):
        return _texte(v.get("name") or v.get("value") or "")
    if isinstance(v, list):
        return ", ".join(filter(None, map(_texte, v)))
    return str(v or "").strip()


def depuis_html(url: str, page: str) -> OffreBrute:
    soupe = BeautifulSoup(page, "html.parser")
    fiche = None
    for bloc in soupe.find_all("script", type="application/ld+json"):
        try:
            fiche = _fiche(json.loads(bloc.string or "", strict=False))
        except ValueError:
            continue
        if fiche:
            break
    if fiche:
        lieux, pays = [], None
        lieu = fiche.get("jobLocation")
        for x in lieu if isinstance(lieu, list) else [lieu]:
            adresse = (x or {}).get("address") if isinstance(x, dict) else x
            if isinstance(adresse, dict):
                lieux.append(", ".join(filter(None, (_texte(adresse.get("addressLocality")), _texte(adresse.get("postalCode"))))))
                p = _texte(adresse.get("addressCountry")).upper()
                pays = "FR" if p in ("FR", "FRANCE", "FRA") else pays or (p[:2] if len(p) == 2 else None)
            elif adresse:
                lieux.append(_texte(adresse))
        bas = haut = None
        salaire = fiche.get("baseSalary")
        if isinstance(salaire, dict) and isinstance(salaire.get("value"), dict):
            v = salaire["value"]
            if str(v.get("unitText", "")).upper() == "YEAR":
                try:
                    bas = int(float(v.get("minValue") or v.get("value") or 0)) or None
                    haut = int(float(v.get("maxValue") or 0)) or None
                except (TypeError, ValueError):
                    pass
        return OffreBrute(
            source="import", ref=reference(url), titre=_texte(fiche.get("title")), entreprise=_texte(fiche.get("hiringOrganization")),
            url=url, description=_texte(fiche.get("description")), lieux=lieux, pays=pays, contrat=_texte(fiche.get("employmentType")),
            teletravail="total" if "TELECOMMUTE" in _texte(fiche.get("jobLocationType")).upper() else None,
            salaire_min=bas, salaire_max=haut, publiee_le=lire_date(_texte(fiche.get("datePosted"))),
        )

    # Pas de données structurées : titre de la page et bloc de texte principal.
    def meta(nom: str) -> str:
        m = soupe.find("meta", attrs={"property": nom}) or soupe.find("meta", attrs={"name": nom})
        return (m.get("content") or "").strip() if m else ""

    h1 = soupe.find("h1")
    titre = (h1.get_text(" ", strip=True) if h1 else "") or meta("og:title") or (soupe.title.get_text(strip=True) if soupe.title else "")
    entreprise = meta("og:site_name")
    for inutile in soupe(["script", "style", "nav", "header", "footer", "form", "svg", "noscript", "aside"]):
        inutile.decompose()
    corps = soupe.find("main") or soupe.find("article") or soupe.body or soupe
    if len(corps.get_text(strip=True)) < 250:
        raise ErreurSource("La page se charge avec du JavaScript, je ne vois pas l'offre. Colle son texte, ou utilise le favori Tremplin.")
    return OffreBrute(source="import", ref=reference(url), titre=titre[:200], entreprise=entreprise, url=url, description=str(corps))


def depuis_lien(url: str, entreprises: list[dict] = ()) -> OffreBrute:
    """API publique de l'outil de recrutement si on le reconnaît, sinon lecture de la page."""
    if brute := ats.une_offre(url, entreprises):
        return brute
    finale, page = telecharger(url)
    if finale != url and (brute := ats.une_offre(finale, entreprises)):
        return brute
    return depuis_html(finale, page)


_PAS_UNE_ENTREPRISE = re.compile(
    r"\b(cdi|cdd|stage|alternance|freelance|int[ée]rim|t[ée]l[ée]travail|remote|hybride|salaire|temps plein|temps partiel|publi[ée]e?|actualis[ée]e?|il y a|candidats?|candidatures?|postuler|"
    r"enregistrer|partager|description|missions?|profil|poste|offre|retour|nouveau|exp[ée]rience|lieu|contrat|full.?time|part.?time|permanent|apply|save|job|posted|about|ago)\b|[:!?]|\d{3}|^(?:l.)?(?:entreprise|soci[ée]t[ée]|employeur|company)$", re.I)


def _entreprise(texte: str, lignes: list[str], titre: str) -> str:
    """« Entreprise : X », sinon la ligne voisine du titre, comme sur LinkedIn, Indeed ou Welcome to the Jungle."""
    m = re.search(r"(?:^|\n)[ \t]*(?:nom de l.entreprise|entreprise|soci[ée]t[ée]|employeur|company)[ \t]*(?::|\n)\s*([^\n]{2,60}?)[ \t]*(?=\n|$)", texte, re.I)
    if m and not m.group(1).endswith("."):
        return m.group(1).strip()
    rang = next((i for i, x in enumerate(lignes[:15]) if x == titre), None)
    if rang is None:
        return ""
    for x in (lignes[rang + 1:rang + 2] + lignes[max(0, rang - 1):rang]):
        nom = re.split(r"\s+[·•|–—-]\s+", x)[0].strip()
        if 2 <= len(nom) <= 50 and len(nom.split()) <= 6 and not nom.endswith(".") and nom[0].isalnum() and not nom[0].islower() \
                and not _PAS_UNE_ENTREPRISE.search(nom) and not analyse.famille(nom) and not analyse.lieu(nom, champ=False)["ville"]:
            return nom
    return ""


def depuis_texte(texte: str, titre: str = "", entreprise: str = "", lieu: str = "", url: str = "") -> OffreBrute:
    """Texte collé. Ce qui manque est deviné sur les premières lignes, puis modifiable dans l'interface."""
    texte = texte.strip()
    lignes = [x.strip(" •-*\t") for x in texte.splitlines() if x.strip()]
    trouve = next((x for x in lignes[:15] if len(x) < 120 and analyse.famille(x)), lignes[0][:120] if lignes else "")
    entreprise = entreprise or _entreprise(texte, lignes, trouve)
    titre = titre or trouve or "Offre sans titre"
    if not lieu:
        m = re.search(r"(?:lieu|localisation|location|ville)\s*:?\s*([^\n]{2,60})", texte, re.I)
        lieu = m.group(1).strip() if m else next((x for ligne in lignes[:15] for x in re.split(r"\s+[·•|–—-]\s+", ligne) if len(x) < 70 and analyse.lieu(x, champ=False)["ville"]), "")
    ref = reference(url) if url else sha256(f"{titre}|{entreprise}|{texte[:400]}".encode()).hexdigest()[:24]
    return OffreBrute(source="import", ref=ref, titre=titre, entreprise=entreprise, url=url, description=texte, lieux=[lieu])


def reference(url: str) -> str:
    """Identifiant stable d'une page : on retire les paramètres de suivi."""
    p = urlparse(url)
    requete = "&".join(x for x in p.query.split("&") if x and not re.match(r"(?:utm_|trk|ref|src|source|origin|fbclid|gclid|tracking)", x, re.I))
    return sha256(f"{p.hostname}{p.path.rstrip('/')}?{requete}".encode()).hexdigest()[:24]
