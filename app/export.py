"""Sorties : jeu de données Power BI en étoile, tableur, calendrier et sauvegardes."""

from __future__ import annotations

import csv
import io
import sqlite3
import zipfile
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, suivi
from .analyse import FAMILLES
from .competences import REFERENTIEL
from .config import FUSEAU, maintenant
from .modeles import Candidature, Entretien, Evenement, Offre


def _csv(colonnes: list[str], lignes: list[list[Any]]) -> str:
    """CSV lu sans réglage par Excel et Power BI en français : point-virgule et UTF-8 avec marque."""
    tampon = io.StringIO()
    w = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
    w.writerow(colonnes)
    for ligne in lignes:
        w.writerow([_cellule(v) for v in ligne])
    return "\ufeff" + tampon.getvalue()


def _cellule(v: Any) -> Any:
    if v is None:
        return ""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, str):
        v = v.replace("\r", " ").replace("\n", " ")
        return "'" + v if v[:1] in ("=", "+", "-", "@", "\t") else v  # Excel ne doit pas y voir une formule
    return v


def _jour(d: datetime | None) -> str | None:
    return d.replace(tzinfo=ZoneInfo("UTC")).astimezone(FUSEAU).date().isoformat() if d else None


MESURES = """// Mesures à coller une par une dans Power BI (Modélisation > Nouvelle mesure)
Candidatures = COUNTROWS ( fait_candidatures )
Envoyées = CALCULATE ( [Candidatures], NOT ISBLANK ( fait_candidatures[date_envoi] ) )
Avec réponse = CALCULATE ( [Envoyées], NOT ISBLANK ( fait_candidatures[date_reponse] ) )
Taux de réponse = DIVIDE ( [Avec réponse], [Envoyées] )
Entretiens = CALCULATE ( [Envoyées], fait_candidatures[a_eu_entretien] = 1 )
Taux d'entretien = DIVIDE ( [Entretiens], [Envoyées] )
Délai médian de réponse = MEDIAN ( fait_candidatures[delai_reponse_jours] )
Envoyées cumul = CALCULATE ( [Envoyées], FILTER ( ALLSELECTED ( dim_date[date] ), dim_date[date] <= MAX ( dim_date[date] ) ) )
Offres = COUNTROWS ( fait_offres )
Score moyen = AVERAGE ( fait_offres[score] )
Part des offres = DIVIDE ( [Offres], CALCULATE ( [Offres], ALLSELECTED ( dim_competence ) ) )
Réponses du mois = CALCULATE ( [Candidatures], USERELATIONSHIP ( fait_candidatures[date_reponse], dim_date[date] ) )
"""

NOTICE = """Jeu de données de ta recherche d'emploi, prêt pour Power BI
===========================================================

1. Power BI Desktop > Obtenir les données > Dossier, ou importe chaque fichier CSV (séparateur point-virgule, UTF-8).
2. Relations à créer (un vers plusieurs, filtre à sens unique) :
   dim_date[date]                  -> fait_candidatures[date_envoi]      (active)
   dim_date[date]                  -> fait_candidatures[date_reponse]    (inactive)
   dim_date[date]                  -> fait_offres[date_publication]
   dim_entreprise[entreprise_id]   -> fait_candidatures[entreprise_id]
   dim_entreprise[entreprise_id]   -> fait_offres[entreprise_id]
   fait_offres[offre_id]           -> pont_offre_competence[offre_id]
   dim_competence[competence_id]   -> pont_offre_competence[competence_id]
   fait_candidatures[candidature_id] -> fait_evenements[candidature_id]
3. Marque dim_date comme table de dates, puis colle les mesures de mesures.dax.

Pour compter les offres par compétence, active le filtre croisé dans les deux sens
entre fait_offres et pont_offre_competence, ou utilise CROSSFILTER dans la mesure.
"""


def powerbi(s: Session) -> bytes:
    """Archive ZIP : schéma en étoile, mesures DAX et notice."""
    offres = list(s.scalars(select(Offre).where(Offre.doublon_de.is_(None))))
    candidatures = list(s.scalars(select(Candidature)))
    evenements = list(s.scalars(select(Evenement)))
    noms = sorted({x.entreprise or "Non précisée" for x in [*offres, *candidatures]}, key=str.lower)
    entreprises = {n: i for i, n in enumerate(noms, 1)}
    competences = {c.nom: i for i, c in enumerate(REFERENTIEL, 1)}

    jours = [d for d in [_jour(o.publiee_le or o.collectee_le) for o in offres] + [_jour(c.envoyee_le or c.creee_le) for c in candidatures] if d]
    debut = date.fromisoformat(min(jours)) if jours else datetime.now(FUSEAU).date()
    debut, fin = max(debut, datetime.now(FUSEAU).date() - timedelta(days=730)).replace(month=1, day=1), datetime.now(FUSEAU).date().replace(month=12, day=31)
    mois = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
    semaine = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
    calendrier = []
    d = debut
    while d <= fin:
        calendrier.append([d.isoformat(), d.year, f"T{(d.month + 2) // 3}", d.month, mois[d.month - 1], f"{d.year}-{d.month:02d}", d.isocalendar().week, d.isoweekday(), semaine[d.weekday()], int(d.weekday() >= 5)])
        d += timedelta(days=1)

    def entretien(c: Candidature) -> int:
        return int(bool(c.entretiens) or c.statut in ("entretien", "proposition", "acceptee") or any(e.meta.get("vers") == "entretien" for e in c.evenements))

    fichiers = {
        "dim_date.csv": _csv(["date", "annee", "trimestre", "mois_num", "mois", "annee_mois", "semaine_iso", "jour_num", "jour", "week_end"], calendrier),
        "dim_entreprise.csv": _csv(["entreprise_id", "entreprise"], [[i, n] for n, i in entreprises.items()]),
        "dim_competence.csv": _csv(["competence_id", "competence", "categorie"], [[competences[c.nom], c.nom, c.categorie] for c in REFERENTIEL]),
        "fait_offres.csv": _csv(
            ["offre_id", "entreprise_id", "titre", "famille", "contrat", "ville", "departement", "teletravail", "experience_min", "salaire_min", "salaire_max", "score", "langue", "date_publication", "date_collecte", "active", "source"],
            [[o.id, entreprises[o.entreprise or "Non précisée"], o.titre, FAMILLES.get(o.famille or "", ""), o.contrat, o.ville, o.departement, o.teletravail,
              str(o.experience_min).replace(".", ",") if o.experience_min is not None else None, o.salaire_min, o.salaire_max, o.score, o.langue, _jour(o.publiee_le), _jour(o.collectee_le), o.active, o.source.split(":")[0]] for o in offres]),
        "pont_offre_competence.csv": _csv(["offre_id", "competence_id", "souhaitee"], [[o.id, competences[c["nom"]], bool(c.get("souhaite"))] for o in offres for c in o.competences if c["nom"] in competences]),
        "fait_candidatures.csv": _csv(
            ["candidature_id", "offre_id", "entreprise_id", "poste", "statut", "canal", "date_creation", "date_envoi", "date_reponse", "date_cloture", "delai_reponse_jours", "nb_relances", "a_eu_entretien"],
            [[c.id, c.offre_id, entreprises[c.entreprise or "Non précisée"], c.poste, suivi.STATUTS[c.statut], c.canal, _jour(c.creee_le), _jour(c.envoyee_le), _jour(c.premiere_reponse_le), _jour(c.close_le),
              (c.premiere_reponse_le - c.envoyee_le).days if c.premiere_reponse_le and c.envoyee_le else None, c.nb_relances, entretien(c)] for c in candidatures]),
        "fait_evenements.csv": _csv(["evenement_id", "candidature_id", "type", "titre", "date"], [[e.id, e.candidature_id, e.type, e.titre, _jour(e.quand)] for e in evenements]),
        "mesures.dax": MESURES, "LISEZMOI.txt": NOTICE,
    }
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for nom, contenu in fichiers.items():
            z.writestr(f"tremplin_powerbi/{nom}", contenu)
    return tampon.getvalue()


def candidatures_csv(s: Session) -> str:
    return _csv(
        ["Entreprise", "Poste", "Lieu", "Statut", "Canal", "Envoyée le", "Première réponse", "Relances", "Prochaine relance", "Lien", "Notes"],
        [[c.entreprise, c.poste, c.lieu, suivi.STATUTS[c.statut], c.canal, _jour(c.envoyee_le), _jour(c.premiere_reponse_le), c.nb_relances, _jour(c.relance_le), c.url, c.notes]
         for c in s.scalars(select(Candidature).order_by(Candidature.creee_le.desc()))])


# -------------------------------------------------------------- calendrier


def _ics(texte: str) -> str:
    return texte.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _plier(ligne: str) -> str:
    """La norme iCalendar limite les lignes à 75 octets."""
    morceaux, courant = [], ""
    for c in ligne:
        if len((courant + c).encode()) > 73:
            morceaux.append(courant)
            courant = " "
        courant += c
    return "\r\n".join([*morceaux, courant])


def calendrier(entretiens: list[Entretien]) -> str:
    genres = {"telephone": "Appel", "visio": "Visio", "sur_place": "Entretien", "test": "Test"}
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Tremplin//FR", "CALSCALE:GREGORIAN"]
    for e in entretiens:
        c = e.candidature
        titre = f"{genres.get(e.type, 'Entretien')} {c.entreprise}, {c.poste}"
        lignes += [
            "BEGIN:VEVENT", f"UID:entretien-{e.id}@tremplin.local", f"DTSTAMP:{datetime.now(UTC):%Y%m%dT%H%M%SZ}", f"DTSTART:{e.debut:%Y%m%dT%H%M%SZ}",
            f"DTEND:{e.debut + timedelta(minutes=e.duree_min):%Y%m%dT%H%M%SZ}", f"SUMMARY:{_ics(titre)}",
            f"LOCATION:{_ics(e.lieu)}", f"DESCRIPTION:{_ics(e.notes)}",
            "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Entretien dans une heure", "TRIGGER:-PT1H", "END:VALARM", "END:VEVENT",
        ]
    return "\r\n".join(map(_plier, [*lignes, "END:VCALENDAR"])) + "\r\n"


# ------------------------------------------------------------- sauvegardes


def sauvegarder(garder: int = 10) -> str:
    """Copie cohérente de la base, même pendant son utilisation. Garde les dernières."""
    cible = config.SAUVEGARDES / f"tremplin-{maintenant():%Y%m%d-%H%M%S}.db"
    source = sqlite3.connect(config.DONNEES / "tremplin.db")
    copie = sqlite3.connect(cible)
    try:
        source.backup(copie)
    finally:
        copie.close()
        source.close()
    for ancienne in sorted(config.SAUVEGARDES.glob("tremplin-*.db"))[:-garder]:
        ancienne.unlink()
    return cible.name


def archive() -> bytes:
    """Tout ce qui t'appartient : base et documents (sans les mots de passe, qui restent dans le coffre du système)."""
    nom = sauvegarder()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(config.SAUVEGARDES / nom, "tremplin.db")
        for f in sorted(config.DOCUMENTS.rglob("*")):
            if f.is_file():
                z.write(f, f"documents/{f.relative_to(config.DOCUMENTS)}")
        for f in sorted((config.DONNEES / "portfolio" / "images").glob("*.webp")):
            z.write(f, f"portfolio/images/{f.name}")
    return tampon.getvalue()
