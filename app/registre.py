"""Registre public des entreprises : taille, activité et siège, depuis recherche-entreprises.api.gouv.fr (données ouvertes, sans clé)."""

from __future__ import annotations

import re
from typing import Any

from .sources import base

ADRESSE = "https://recherche-entreprises.api.gouv.fr/search"
EFFECTIFS = {
    "00": "aucun salarié", "01": "1 ou 2 salariés", "02": "3 à 5 salariés", "03": "6 à 9 salariés", "11": "10 à 19 salariés", "12": "20 à 49 salariés",
    "21": "50 à 99 salariés", "22": "100 à 199 salariés", "31": "200 à 249 salariés", "32": "250 à 499 salariés", "41": "500 à 999 salariés",
    "42": "1\u202f000 à 1\u202f999 salariés", "51": "2\u202f000 à 4\u202f999 salariés", "52": "5\u202f000 à 9\u202f999 salariés", "53": "10\u202f000 salariés et plus",
}
CATEGORIES = {"PME": "PME", "ETI": "Entreprise de taille intermédiaire", "GE": "Grande entreprise"}
# Les 88 divisions de la nomenclature d'activités française, en libellés courts.
ACTIVITES = {
    "01": "Culture et élevage", "02": "Exploitation forestière", "03": "Pêche et aquaculture", "05": "Extraction de charbon", "06": "Extraction d'hydrocarbures",
    "07": "Extraction de minerais", "08": "Autres industries extractives", "09": "Services aux industries extractives", "10": "Industrie alimentaire",
    "11": "Fabrication de boissons", "12": "Fabrication de tabac", "13": "Textile", "14": "Habillement", "15": "Cuir et chaussure", "16": "Travail du bois",
    "17": "Papier et carton", "18": "Imprimerie", "19": "Raffinage", "20": "Industrie chimique", "21": "Industrie pharmaceutique", "22": "Caoutchouc et plastique",
    "23": "Verre, béton et autres minéraux", "24": "Métallurgie", "25": "Produits métalliques", "26": "Produits informatiques, électroniques et optiques",
    "27": "Équipements électriques", "28": "Machines et équipements", "29": "Industrie automobile", "30": "Aéronautique, ferroviaire et naval", "31": "Meubles",
    "32": "Autres industries manufacturières", "33": "Réparation et installation de machines", "35": "Électricité et gaz", "36": "Distribution d'eau",
    "37": "Traitement des eaux usées", "38": "Gestion des déchets", "39": "Dépollution", "41": "Construction de bâtiments", "42": "Génie civil",
    "43": "Travaux de construction spécialisés", "45": "Commerce et réparation d'automobiles", "46": "Commerce de gros", "47": "Commerce de détail",
    "49": "Transports terrestres", "50": "Transports maritimes et fluviaux", "51": "Transports aériens", "52": "Entreposage et services aux transports",
    "53": "Poste et courrier", "55": "Hébergement", "56": "Restauration", "58": "Édition, logiciels compris", "59": "Cinéma, vidéo et musique",
    "60": "Radio et télévision", "61": "Télécommunications", "62": "Conseil et programmation informatiques", "63": "Services d'information et hébergement de données",
    "64": "Services financiers", "65": "Assurance", "66": "Activités auxiliaires de la finance et de l'assurance", "68": "Immobilier", "69": "Droit et comptabilité",
    "70": "Sièges sociaux et conseil de gestion", "71": "Ingénierie, architecture et contrôle", "72": "Recherche et développement", "73": "Publicité et études de marché",
    "74": "Autres activités spécialisées", "75": "Activités vétérinaires", "77": "Location", "78": "Recrutement et intérim", "79": "Agences de voyages", "80": "Sécurité",
    "81": "Services aux bâtiments", "82": "Services administratifs aux entreprises", "84": "Administration publique", "85": "Enseignement", "86": "Santé",
    "87": "Hébergement médico-social", "88": "Action sociale", "90": "Arts et spectacles", "91": "Bibliothèques et musées", "92": "Jeux d'argent", "93": "Sports et loisirs",
    "94": "Associations et organisations", "95": "Réparation de biens personnels", "96": "Autres services personnels", "97": "Emploi à domicile",
    "98": "Activités des ménages pour usage propre", "99": "Organisations internationales",
}
_PETITS = {"le", "la", "les", "de", "du", "des", "en", "sur", "sous", "lès", "et", "aux", "au"}


def _commune(nom: str) -> str:
    """« ISSY-LES-MOULINEAUX » -> « Issy-les-Moulineaux », « PARIS 9 » -> « Paris »."""
    propre = re.sub(r"\s+\d{1,2}$", "", nom.strip().lower())
    mots = re.split(r"([\s'-])", propre)
    return "".join(m if i and m in _PETITS else m[:1].upper() + m[1:] for i, m in enumerate(mots))


def _fiche(r: dict[str, Any]) -> dict[str, Any]:
    siege, finances = r.get("siege") or {}, r.get("finances") or {}
    annee = max((a for a, f in finances.items() if (f or {}).get("ca")), default=None)
    return {
        "siren": r["siren"], "nom": r.get("nom_complet") or r.get("nom_raison_sociale") or "", "adresse": siege.get("adresse") or "",
        "code_postal": siege.get("code_postal"), "ville": _commune(siege.get("libelle_commune") or ""),
        "effectif": EFFECTIFS.get(r.get("tranche_effectif_salarie") or ""), "categorie": CATEGORIES.get(r.get("categorie_entreprise") or ""),
        "activite": ACTIVITES.get((r.get("activite_principale") or "")[:2]), "creation": (r.get("date_creation") or "")[:4] or None,
        "ca": {"annee": annee, "montant": finances[annee]["ca"]} if annee else None, "ouverte": r.get("etat_administratif") == "A",
        "url": f"https://annuaire-entreprises.data.gouv.fr/entreprise/{r['siren']}",
    }


def chercher(texte: str) -> list[dict[str, Any]]:
    """Entreprises en activité qui portent ce nom, les plus grandes d'abord."""
    texte = texte.strip()
    if len(texte) < 3:
        raise base.ErreurSource("Tape au moins trois lettres.")
    with base.client() as c:
        d = base.json_de(c, ADRESSE, q=texte, page=1, per_page=10)
    fiches = [_fiche(r) for r in d.get("results", []) if r.get("siren")]
    ordre = {v: i for i, v in enumerate(EFFECTIFS.values())}
    return sorted((f for f in fiches if f["ouverte"]), key=lambda f: -ordre.get(f["effectif"], -1))


def lire(siren: str) -> dict[str, Any]:
    """La fiche d'un numéro SIREN précis."""
    if not re.fullmatch(r"\d{9}", siren):
        raise base.ErreurSource("Un numéro SIREN contient neuf chiffres.")
    with base.client() as c:
        d = base.json_de(c, ADRESSE, q=siren, page=1, per_page=5)
    trouvee = next((r for r in d.get("results", []) if r.get("siren") == siren), None)
    if trouvee is None:
        raise base.ErreurSource("Cette entreprise n'est plus dans le registre.")
    return _fiche(trouvee)
