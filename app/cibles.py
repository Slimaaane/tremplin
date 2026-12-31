"""Entreprises suivies : qui recrute dans tes critères, qui contacter, quand revenir, et candidatures spontanées."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config, offres, profil, registre, reglages, suivi
from .analyse import FAMILLES, titre_propre
from .config import FUSEAU, iso, maintenant
from .cv import messages
from .modeles import Candidature, Cible, Offre
from .profil import cle, cle_entreprise
from .sources import ats

ETATS = {"a_contacter": "À contacter", "contactee": "Contactée", "echange": "En échange", "ecartee": "Écartée"}
# Ils publient les offres d'autres entreprises : une candidature spontanée chez eux n'a pas de sens.
INTERMEDIAIRES = {"jobgether", "michael page", "page personnel", "hays", "robert half", "robert walters", "randstad", "adecco", "manpower", "expectra", "lhh", "fed",
                  "urban linker", "externatic", "silkhom", "approach people", "approach people recruitment", "free work", "crit", "synergie", "proman", "talent com"}
RAPPEL_JOURS = 10


# ------------------------------------------------------------- offres liées


def _groupes(s: Session, conditions: list[Any]) -> dict[str, list[Offre]]:
    """Offres rangées par entreprise, les meilleures d'abord."""
    groupes: dict[str, list[Offre]] = defaultdict(list)
    for o in s.scalars(select(Offre).options(*offres.SANS_TEXTE).where(*conditions).order_by(Offre.score.desc(), Offre.id)):
        groupes[o.cle_doublon.split("|", 1)[0]].append(o)
    return groupes


def candidatures_de(s: Session, cle_: str) -> list[Candidature]:
    return [c for c in s.scalars(select(Candidature).order_by(Candidature.creee_le.desc(), Candidature.id.desc())) if cle_entreprise(c.entreprise) == cle_]


def trouver(s: Session, nom: str) -> Cible | None:
    return s.scalar(select(Cible).where(Cible.cle == cle_entreprise(nom))) if nom.strip() else None


def suggestions(s: Session, limite: int = 12) -> list[dict[str, Any]]:
    """Celles qui recrutent le plus dans tes critères et que tu ne suis pas encore."""
    recherche = reglages.lire(s, "recherche")
    vues = set(s.scalars(select(Cible.cle))) | {cle_entreprise(n) for n in recherche["entreprises_exclues"]} | INTERMEDIAIRES
    vues |= {cle_entreprise(c.entreprise) for c in s.scalars(select(Candidature)) if c.statut not in suivi.CLOS}
    vues |= {cle_entreprise(e.entreprise) for e in profil.lire(s).experiences}  # tu y es déjà passé
    groupes = {k: v for k, v in _groupes(s, [*offres.visibles(), *offres.conditions_criteres(recherche)]).items() if k and k not in vues}
    ordre = sorted(groupes.values(), key=lambda v: (-sum(max(0, o.score - 40) for o in v[:3]), v[0].entreprise.lower()))
    return [{
        "nom": v[0].entreprise, "offres": len(v), "score": v[0].score, "meilleure": {"id": v[0].id, "titre": titre_propre(v[0].titre)},
        "metiers": list(dict.fromkeys(FAMILLES[o.famille] for o in v if o.famille in FAMILLES))[:3], "ville": next((o.ville for o in v if o.ville), None),
    } for v in ordre[:limite]]


# --------------------------------------------------------------- programmes


@lru_cache
def _reperes() -> dict[str, Any]:
    return json.loads((config.SEED / "programmes.json").read_text(encoding="utf-8"))


def _heure_locale(jour: date) -> datetime:
    """Neuf heures à Paris ce jour-là, en UTC comme dans la base."""
    return config.lire_date(datetime(jour.year, jour.month, jour.day, 9, tzinfo=FUSEAU).isoformat())


def programmes(s: Session, aujourd_hui: date | None = None) -> list[dict[str, Any]]:
    """Programmes jeunes diplômés relevés à la main : ouverts, à venir, puis à surveiller."""
    jour = aujourd_hui or datetime.now(FUSEAU).date()
    suivies = {c.cle: c.id for c in s.scalars(select(Cible))}
    sortie = []
    for p in _reperes()["programmes"]:
        ouvre, ferme = (date.fromisoformat(p[k]) if p.get(k) else None for k in ("ouvre", "ferme"))
        if ferme and ferme < jour:
            etat, jours = "ferme", None
        elif ouvre and ouvre > jour:
            etat, jours = "bientot", (ouvre - jour).days
        elif ferme:
            etat, jours = "ouvert", (ferme - jour).days
        else:
            etat, jours = "surveiller", None
        sortie.append(p | {"etat": etat, "jours": jours, "cible": suivies.get(cle_entreprise(p["entreprise"]))})
    return sorted(sortie, key=lambda p: (["ouvert", "bientot", "surveiller", "ferme"].index(p["etat"]), p["jours"] if p["jours"] is not None else 999))


def suivre_programme(s: Session, ident: str) -> Cible | None:
    """Suit l'entreprise et prévoit un rappel : à l'ouverture, ou cinq jours avant la fin."""
    p = next((x for x in programmes(s) if x["id"] == ident), None)
    if p is None:
        return None
    e = creer(s, p["entreprise"], p["url"])
    jour = datetime.now(FUSEAU).date()
    if p["etat"] == "bientot":
        action, quand = f"Candidater : {p['nom']}, ouverture des candidatures", date.fromisoformat(p["ouvre"])
    elif p["etat"] == "ouvert":
        fin = date.fromisoformat(p["ferme"])
        action, quand = f"Candidater : {p['nom']}, avant le {fin:%d/%m}", max(jour + timedelta(days=1), fin - timedelta(days=5))
    else:
        action, quand = f"Regarder si une nouvelle session est publiée : {p['nom']}", jour + timedelta(days=30)
    e.action, e.relance_le = action, _heure_locale(quand)
    noter(e, f"Programme suivi : {p['nom']}")
    return e


# ------------------------------------------------------------------- suivi


def noter(e: Cible, texte: str) -> None:
    e.journal = [{"quand": iso(maintenant()), "texte": texte}, *e.journal][:200]  # nouvelle liste : la base ne voit pas une liste modifiée sur place


def creer(s: Session, nom: str, site: str = "") -> Cible:
    """Suit une entreprise, une seule fois même si son nom est écrit autrement."""
    e = trouver(s, nom)
    if e is None:
        e = Cible(nom=nom.strip(), cle=cle_entreprise(nom), site=site or _page_carrieres(s, nom), contacts=[], journal=[], fiche={}, etat="a_contacter", action="", notes="")
        s.add(e)
        noter(e, "Entreprise suivie")
        s.flush()
    elif e.etat == "ecartee":
        e.etat = "a_contacter"
        noter(e, "Suivie à nouveau")
    e.site = e.site or site
    return e


def _page_carrieres(s: Session, nom: str) -> str:
    connue = next((x for x in reglages.lire(s, "entreprises") if cle_entreprise(x["nom"]) == cle_entreprise(nom)), None)
    return ats.page(connue) if connue else ""


def changer_etat(e: Cible, etat: str) -> None:
    if etat == e.etat:
        return
    e.etat = etat
    noter(e, ETATS[etat])
    if etat == "contactee" and (e.relance_le is None or e.relance_le <= maintenant()):
        e.action, e.relance_le = "Relancer si personne n'a répondu", maintenant() + timedelta(days=RAPPEL_JOURS)
    elif etat == "ecartee":
        e.action, e.relance_le = "", None


def a_reprendre(s: Session) -> list[Cible]:
    """Prochaines étapes arrivées à échéance."""
    return list(s.scalars(select(Cible).where(Cible.relance_le.is_not(None), Cible.relance_le <= maintenant(), Cible.etat != "ecartee").order_by(Cible.relance_le)))


def intitule(e: Cible) -> str:
    return f"{e.nom} : {e.action[:1].lower() + e.action[1:]}" if e.action else f"Reprendre contact avec {e.nom}"


def rattacher(e: Cible, siren: str) -> None:
    e.fiche = registre.lire(siren) | {"lue_le": iso(maintenant())}


def spontanee(s: Session, e: Cible, poste: str) -> tuple[Candidature, bool]:
    """Ouvre une candidature sans annonce, ou rend celle qui est déjà en cours pour ce poste."""
    for c in candidatures_de(s, e.cle):
        if c.spontanee and c.statut not in suivi.CLOS and cle(c.poste) == cle(poste):
            return c, False
    contact = next((k["email"] for k in e.contacts if k.get("email")), None)
    c, _ = suivi.creer(s, None, entreprise=e.nom, poste=poste.strip(), lieu=e.fiche.get("ville") or "", url=e.site, email_contact=contact, spontanee=True)
    noter(e, f"Candidature spontanée ouverte : {c.poste}")
    return c, True


def message(s: Session, e: Cible, genre: str, langue: str = "fr") -> dict[str, Any]:
    p = profil.lire(s)
    ouvertes = [c for c in candidatures_de(s, e.cle) if c.statut not in suivi.CLOS]
    envoyee = next((c for c in ouvertes if c.envoyee_le), None)
    accroche = p.accroche(reglages.lire(s, "recherche")["familles"][0] if reglages.lire(s, "recherche")["familles"] else "data_analyst")
    poste = envoyee.poste if envoyee else ouvertes[0].poste if ouvertes else accroche.titre.dans(langue) if accroche else "Data Analyst"
    return messages.rediger(p, genre, messages.Sujet(e.nom, poste, envoyee.envoyee_le if envoyee else None), langue)


# ------------------------------------------------------------ présentation


def liens(s: Session, e: Cible) -> list[dict[str, str]]:
    """Recherches prêtes, ouvertes seulement quand tu cliques."""
    nom, sortie = quote_plus(e.nom), []
    if e.site:
        sortie.append({"nom": "Page carrières", "url": e.site})
    else:
        sortie.append({"nom": "Chercher la page carrières", "url": f"https://www.google.com/search?q={nom}+recrutement+data"})
    personnes = "https://www.linkedin.com/search/results/people/?keywords="
    sortie += [{"nom": "Équipe data", "url": f"{personnes}{nom}+data+analyst"}, {"nom": "Recrutement", "url": f"{personnes}{nom}+recrutement"}]
    ecole = next((f.etablissement for f in profil.lire(s).formations if f.etablissement), "")
    if ecole:
        sortie.append({"nom": f"Anciens {ecole.split(',')[0].split('(')[0].strip()}", "url": f"{personnes}{nom}+{quote_plus(ecole.split(',')[0].split('(')[0].strip())}"})
    if e.fiche.get("url"):
        sortie.append({"nom": "Fiche officielle", "url": e.fiche["url"]})
    return sortie


def resume(e: Cible, siennes: list[Offre], dans_criteres: set[int], candidatures: list[Candidature]) -> dict[str, Any]:
    bonnes = [o for o in siennes if o.id in dans_criteres]
    return {
        "id": e.id, "nom": e.nom, "etat": e.etat, "site": e.site, "action": e.action, "relance_le": iso(e.relance_le), "echue": bool(e.relance_le and e.relance_le <= maintenant()),
        "offres": len(siennes), "dans_criteres": len(bonnes), "score": bonnes[0].score if bonnes else None, "candidatures": len(candidatures), "contacts": len(e.contacts),
        "ville": e.fiche.get("ville") or next((o.ville for o in siennes if o.ville), None), "effectif": e.fiche.get("effectif"), "activite": e.fiche.get("activite"),
        "dernier": e.journal[0] if e.journal else None, "maj_le": iso(e.maj_le),
    }


def _contexte(s: Session) -> tuple[dict[str, list[Offre]], set[int], dict[str, list[Candidature]]]:
    recherche, par_cle = reglages.lire(s, "recherche"), defaultdict(list)
    for c in s.scalars(select(Candidature).order_by(Candidature.creee_le.desc(), Candidature.id.desc())):
        par_cle[cle_entreprise(c.entreprise)].append(c)
    return _groupes(s, offres.visibles()), set(s.scalars(select(Offre.id).where(*offres.visibles(), *offres.conditions_criteres(recherche)))), par_cle


def lister(s: Session) -> dict[str, Any]:
    groupes, dans, par_cle = _contexte(s)
    lignes = [resume(e, groupes.get(e.cle, []), dans, par_cle.get(e.cle, [])) for e in s.scalars(select(Cible).order_by(Cible.maj_le.desc(), Cible.id.desc()))]
    lignes.sort(key=lambda x: (x["etat"] == "ecartee", not x["echue"], x["relance_le"] or "9999"))
    reperes = _reperes()
    return {"cibles": lignes, "suggestions": suggestions(s), "programmes": programmes(s), "a_surveiller": reperes["a_surveiller"], "releve_le": reperes["releve_le"]}


def complet(s: Session, e: Cible) -> dict[str, Any]:
    groupes, dans, par_cle = _contexte(s)
    siennes, dispo = groupes.get(e.cle, []), offres.disponibilite(s)
    siennes = sorted(siennes, key=lambda o: (o.id not in dans, -o.score))
    p = profil.lire(s)
    return resume(e, siennes, dans, par_cle.get(e.cle, [])) | {
        "notes": e.notes, "contacts_liste": e.contacts, "journal": e.journal, "fiche": e.fiche or None, "liens": liens(s, e), "creee_le": iso(e.creee_le),
        "offres_liste": [offres.resume(o, dispo=dispo) | {"dans_criteres": o.id in dans} for o in siennes[:20]],
        "candidatures_liste": [{"id": c.id, "poste": c.poste, "statut": c.statut, "envoyee_le": iso(c.envoyee_le), "spontanee": bool(c.spontanee)} for c in par_cle.get(e.cle, [])],
        "messages": messages.decrire(messages.POUR_ENTREPRISE),
        "postes": [a.titre.fr for a in p.accroches if a.titre.fr],
        "programmes": [x for x in programmes(s) if cle_entreprise(x["entreprise"]) == e.cle],
    }
