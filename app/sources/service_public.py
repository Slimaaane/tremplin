"""Choisir le service public : fichier national en open data (gros, donc désactivé par défaut)."""

from __future__ import annotations

import codecs
import csv
import re

import httpx

from .. import analyse
from ..competences import sans_accents
from ..config import lire_date
from .base import ErreurSource, OffreBrute

JEU = "https://www.data.gouv.fr/api/1/datasets/les-offres-diffusees-sur-choisir-le-service-public/"


def _colonne(entetes: list[str], *mots: str) -> str | None:
    for e in entetes:
        plat = sans_accents(e).lower()
        if all(m in plat for m in mots):
            return e
    return None


def lire(c: httpx.Client, recherche: dict) -> tuple[int, list[OffreBrute]]:
    try:
        jeu = c.get(JEU).json()
        ressource = next(r for r in jeu.get("resources", []) if (r.get("format") or "").lower() == "csv")
    except (httpx.HTTPError, ValueError, StopIteration) as e:
        raise ErreurSource("Fichier open data introuvable sur data.gouv.fr.") from e
    lues, sortie = 0, []
    try:
        with c.stream("GET", ressource["url"], timeout=120) as r:
            if r.status_code != 200:
                raise ErreurSource(f"Refus du serveur ({r.status_code}).")
            # Lecture au fil de l'eau : le fichier pèse plus de 100 Mo.
            texte = codecs.iterdecode(r.iter_bytes(1 << 16), "utf-8-sig", errors="replace")
            lignes = _lignes(texte)
            lecteur = csv.DictReader(lignes, delimiter=";")
            champs = lecteur.fieldnames or []
            c_titre, c_org = _colonne(champs, "intitule", "poste"), _colonne(champs, "organisme")
            c_lieu, c_ref = _colonne(champs, "localisation"), _colonne(champs, "reference")
            c_date = _colonne(champs, "date", "publication") or _colonne(champs, "date")
            c_contrat = _colonne(champs, "nature") or _colonne(champs, "contrat")
            if not (c_titre and c_ref):
                raise ErreurSource("Le format du fichier a changé.")
            for ligne in lecteur:
                lues += 1
                titre = ligne.get(c_titre) or ""
                if analyse.famille(titre) is None:
                    continue
                corps = "".join(f"<h3>{k}</h3><p>{v}</p>" for k, v in ligne.items()
                                if k and v and len(v) > 60 and re.search(r"mission|profil|descriptif|contexte", sans_accents(k).lower()))
                ref = ligne.get(c_ref) or ""
                sortie.append(OffreBrute(
                    source="service_public", ref=ref, titre=titre, entreprise=ligne.get(c_org or "") or "Service public",
                    url=f"https://choisirleservicepublic.gouv.fr/nos-offres/filtres/mot-cles/{ref}/", description=corps,
                    lieux=[ligne.get(c_lieu or "") or ""], pays="FR", contrat=ligne.get(c_contrat or "") or "",
                    publiee_le=lire_date(ligne.get(c_date or "")),
                ))
    except httpx.HTTPError as e:
        raise ErreurSource("Téléchargement interrompu.") from e
    return lues, sortie


def _lignes(morceaux):
    """Morceaux de texte -> lignes complètes (csv gère les guillemets multi-lignes)."""
    reste = ""
    for m in morceaux:
        reste += m
        *completes, reste = reste.split("\n")
        for ligne in completes:
            yield ligne + "\n"
    if reste:
        yield reste
