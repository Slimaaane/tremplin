"""Collecte : lit les sources, garde les offres data en France, évite les doublons, note, prévient."""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import analyse, calendrier, competences, profil, reglages, score
from .config import maintenant
from .db import ouvrir
from .modeles import Candidature, Collecte, Offre
from .sources import agregateurs, ats, service_public
from .sources.base import ErreurSource, OffreBrute, choisir_lieu, client

log = logging.getLogger("tremplin.collecte")
_verrou = threading.Lock()
VERSION = 4  # à augmenter quand la lecture du texte des offres change : celles de la base sont relues au démarrage
avancement: dict[str, Any] = {"en_cours": False, "fait": 0, "total": 0}


# ------------------------------------------------------------ enregistrement


def _cle_doublon(titre: str, entreprise: str, ville: str | None) -> str:
    return f"{profil.cle_entreprise(entreprise)}|{profil.cle(analyse.titre_propre(titre))}|{profil.cle(ville or '')}"


def _lire_texte(offre: Offre) -> None:
    """Ce qui se déduit du seul texte : peut être refait à tout moment, sans relire la source."""
    offre.competences = competences.extraire(f"{offre.titre}\n{offre.description}")
    offre.famille = analyse.famille(offre.titre, offre.competences)
    offre.debut = calendrier.debut(offre.description, offre.publiee_le or offre.collectee_le)
    offre.jeunes = analyse.jeunes_diplomes(offre.titre, offre.description) if (offre.experience_min or 0) < 3 else None
    offre.cle_doublon = _cle_doublon(offre.titre, offre.entreprise, offre.ville)
    offre.version = VERSION


def remplir(offre: Offre, b: OffreBrute, recherche: dict[str, Any]) -> Offre:
    """Offre brute -> champs analysés de la table."""
    offre.titre, offre.entreprise = b.titre.strip(), (b.entreprise or "").strip()
    offre.url = b.url or offre.url or ""
    offre.url_postuler = b.url_postuler or offre.url_postuler or offre.url
    if b.description:
        offre.description_html, offre.description = analyse.nettoyer_html(b.description)
    texte = offre.description = offre.description or ""

    offre.lieu, zone = choisir_lieu(b.lieux, b.pays, recherche["regions"])
    if b.gps and b.pays == "FR":
        zone = analyse.situer(offre.lieu, *b.gps)
    if not zone["ville"] and not zone["region"] and zone["pays"] in (None, "FR"):
        zone_titre = analyse.lieu(offre.titre, b.pays, champ=False)
        if zone_titre["ville"]:
            zone = zone_titre
    offre.ville, offre.departement, offre.region, offre.pays = zone["ville"], zone["departement"], zone["region"], zone["pays"]
    offre.lat, offre.lon = zone["lat"], zone["lon"]
    offre.distance_km = analyse.distance_km(offre.lat, offre.lon, recherche["domicile"])
    offre.teletravail = analyse.teletravail(texte, b.teletravail, bool(zone["ville"]))

    offre.contrat = analyse.contrat(offre.titre, texte, b.contrat)
    offre.experience_min = analyse.experience(f"{b.experience}\n{texte}")
    offre.niveau = analyse.niveau(offre.titre, offre.experience_min)
    bas, haut, libelle = b.salaire_min, b.salaire_max, b.salaire_texte
    if not bas:
        bas, haut, trouve = analyse.salaire(b.salaire_texte or texte)
        libelle = libelle or trouve
    offre.salaire_min, offre.salaire_max, offre.salaire_texte = bas, haut, libelle
    offre.langue = analyse.langue(texte or offre.titre, offre.titre)
    offre.email_contact = b.email or analyse.email_contact(texte)
    offre.publiee_le = b.publiee_le or offre.publiee_le
    _lire_texte(offre)
    offre.index_texte = competences.sans_accents(" ".join((offre.titre, offre.entreprise, offre.lieu, offre.ville or "", offre.description))).lower()
    return offre


def _exclue(offre: Offre, recherche: dict[str, Any]) -> bool:
    titre, ent = profil.cle(offre.titre), profil.cle(offre.entreprise)
    if any(profil.cle(m) and profil.cle(m) in titre for m in recherche["mots_exclus"]):
        return True
    return any(profil.cle(e) and profil.cle(e) == ent for e in recherche["entreprises_exclues"])


def enregistrer(s: Session, b: OffreBrute, recherche: dict[str, Any], niveaux: dict[str, float], filtrer: bool = True) -> tuple[Offre | None, bool]:
    """Ajoute ou met à jour une offre -> (offre, est nouvelle). None si elle ne concerne pas la recherche."""
    offre = s.scalar(select(Offre).where(Offre.source == b.source, Offre.ref_externe == b.ref))
    if offre and filtrer and offre.titre == b.titre.strip() and offre.description:
        offre.revue_le, offre.active = maintenant(), True
        return offre, False
    nouvelle = offre is None
    offre = remplir(offre or Offre(source=b.source, ref_externe=b.ref, etat="nouvelle"), b, recherche)
    if filtrer and (offre.pays not in (None, "FR") or offre.famille is None or _exclue(offre, recherche)):
        return None, False
    offre.revue_le, offre.active = maintenant(), True
    score.appliquer(offre, niveaux, recherche)
    if nouvelle:
        s.add(offre)
        s.flush()
        jumelle = s.scalar(select(Offre).where(
            Offre.cle_doublon == offre.cle_doublon, Offre.id != offre.id, Offre.doublon_de.is_(None), Offre.active.is_(True)))
        if jumelle and offre.entreprise:
            if jumelle.resume_seul and not offre.resume_seul and not s.scalar(select(Candidature.id).where(Candidature.offre_id == jumelle.id)):
                s.execute(update(Offre).where(Offre.doublon_de == jumelle.id).values(doublon_de=offre.id))
                jumelle.doublon_de = offre.id  # l'annonce entière prend la place du résumé reçu par mail
                offre.etat = jumelle.etat
            else:
                offre.doublon_de = jumelle.id
    s.flush()
    return offre, nouvelle


def reanalyser(lot: int = 80) -> int:
    """Après une mise à jour de Tremplin : relit avec les nouvelles règles les offres déjà en base, par petits lots pour ne rien bloquer."""
    total = 0
    while True:
        with ouvrir() as s:
            anciennes = s.scalars(select(Offre).where(Offre.version < VERSION).order_by(Offre.active.desc(), Offre.score.desc()).limit(lot)).all()
            for o in anciennes:
                _lire_texte(o)
            if not anciennes and total:
                renoter(s)
        if not anciennes:
            return total
        total += len(anciennes)


def renoter(s: Session) -> int:
    """Recalcule tous les scores après un changement de profil ou de recherche."""
    recherche, niveaux = reglages.lire(s, "recherche"), profil.lire(s).niveaux()
    offres = s.scalars(select(Offre)).all()
    for o in offres:
        o.distance_km = analyse.distance_km(o.lat, o.lon, recherche["domicile"])
        score.appliquer(o, niveaux, recherche)
    s.flush()
    return len(offres)


# ------------------------------------------------------------------ collecte


def _taches(regl: dict[str, Any], connues: dict[str, set[str]]) -> list[tuple[str, str, Any]]:
    """(nom affiché, source en base ou vide pour un agrégateur, fonction de lecture)."""
    actives, taches = regl["sources"], []
    if actives["entreprises"]:
        for e in regl["entreprises"]:
            if e.get("actif", True):
                source = f"{e['type']}:{e['slug']}"
                refs = connues.get(source, set())
                taches.append((e["nom"], source, lambda c, e=e, r=refs: ats.lire(c, e, r, regl["recherche"])))
    for cle, (nom, fonction) in agregateurs.AGREGATEURS.items():
        if actives.get(cle):
            taches.append((nom, "", lambda c, f=fonction: f(c, regl["recherche"])))
    if actives.get("service_public"):
        taches.append(("Choisir le service public", "", lambda c: service_public.lire(c, regl["recherche"])))
    return taches


def lancer(prevenir: bool = True) -> dict[str, Any]:
    """Un passage complet. Un seul à la fois ; une source en panne n'arrête pas les autres."""
    if not _verrou.acquire(blocking=False):
        return {"deja_en_cours": True}
    try:
        with ouvrir() as s:
            regl = reglages.tout(s)
            passage = Collecte()
            s.add(passage)
            s.flush()
            passage_id = passage.id
            niveaux = profil.lire(s).niveaux()
            connues: dict[str, set[str]] = {}
            for source, ref in s.execute(select(Offre.source, Offre.ref_externe).where(Offre.description != "")):
                connues.setdefault(source, set()).add(ref)
        taches = _taches(regl, connues)
        avancement.update(en_cours=True, fait=0, total=len(taches))

        def lire(tache):
            nom, source, fonction = tache
            debut = time.monotonic()
            try:
                with client() as c:
                    lues, offres = fonction(c)
                return nom, source, lues, offres, None, time.monotonic() - debut
            except ErreurSource as e:
                return nom, source, 0, [], str(e), time.monotonic() - debut
            except Exception:  # une source ne doit jamais faire tomber la collecte
                log.exception("Source %s", nom)
                return nom, source, 0, [], "Erreur inattendue, voir le journal.", time.monotonic() - debut
            finally:
                avancement["fait"] += 1

        with ThreadPoolExecutor(max_workers=8) as pool:
            resultats = list(pool.map(lire, taches))

        detail, alertes, nouvelles, retenues, total = [], [], 0, 0, 0
        with ouvrir() as s:
            for nom, source, lues, offres, erreur, duree in resultats:
                gardees = ajoutees = 0
                for b in offres:
                    offre, neuve = enregistrer(s, b, regl["recherche"], niveaux)
                    if offre is None:
                        continue
                    gardees += 1
                    if neuve and offre.doublon_de is None:
                        ajoutees += 1
                        if offre.score >= regl["recherche"]["seuil_alerte"]:
                            alertes.append(offre.id)
                if source and lues and not erreur:
                    _desactiver_disparues(s, source, {b.ref for b in offres if b.source == source})
                s.commit()  # source par source : l'interface reste utilisable pendant la collecte
                detail.append({"nom": nom, "lues": lues, "retenues": gardees, "nouvelles": ajoutees, "erreur": erreur, "duree": round(duree, 1)})
                nouvelles, retenues, total = nouvelles + ajoutees, retenues + gardees, total + lues
            _expirer(s)
            passage = s.get(Collecte, passage_id)
            passage.fin, passage.lues, passage.retenues, passage.nouvelles, passage.detail = maintenant(), total, retenues, nouvelles, detail
        if prevenir and nouvelles:
            _prevenir(alertes, nouvelles)
        return {"lues": total, "retenues": retenues, "nouvelles": nouvelles, "detail": detail}
    finally:
        avancement["en_cours"] = False
        _verrou.release()


def _desactiver_disparues(s: Session, source: str, vues: set[str]) -> None:
    """Une offre absente de la page carrières de l'entreprise a été pourvue ou retirée."""
    for o in s.scalars(select(Offre).where(Offre.source == source, Offre.active.is_(True))):
        hors_collecte = o.manuelle and (o.pays != "FR" or analyse.famille(o.titre) is None)  # jamais lue par la collecte
        if o.ref_externe not in vues and not hors_collecte:
            o.active = False


def _expirer(s: Session) -> None:
    """Les offres d'agrégateurs non revues depuis 30 jours sont considérées comme fermées."""
    limite = maintenant() - timedelta(days=30)
    for o in s.scalars(select(Offre).where(Offre.active.is_(True), Offre.revue_le < limite, Offre.manuelle.is_(False))):
        if not s.scalar(select(Candidature.id).where(Candidature.offre_id == o.id)):
            o.active = False


def _prevenir(alertes: list[int], nouvelles: int) -> None:
    from . import notifs

    with ouvrir() as s:
        offres = s.scalars(select(Offre).where(Offre.id.in_(alertes)).order_by(Offre.score.desc())).all()
        if len(offres) == 1:
            o = offres[0]
            notifs.creer(s, "offre", f"{o.titre} chez {o.entreprise}", f"Score {o.score}/100, {o.ville or o.lieu or 'lieu non précisé'}", f"/offres/{o.id}", cle=f"offre:{o.id}")
        elif offres:
            tete = ", ".join(f"{o.titre} ({o.entreprise})" for o in offres[:3])
            notifs.creer(s, "offre", f"{len(offres)} nouvelles offres qui te correspondent", tete, "/offres?tri=score", cle=f"offres:{maintenant():%Y%m%d%H%M}")
