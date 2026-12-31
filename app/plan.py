"""Le plan mois par mois jusqu'à ta date de disponibilité.

Quatre temps, placés à rebours depuis le jour où tu peux commencer. Ce que Tremplin sait voir
(CV, boîte mail, candidatures envoyées, histoires prêtes…) se coche tout seul, le reste à la main."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import calendrier, cibles, coffre, entretien, notifs, profil, questionnaire, reglages, suivi
from .config import FUSEAU
from .modeles import Candidature, Cible, Document, Entretien, Histoire, Offre, Reglage
from .profil import cle_entreprise

# Durée moyenne d'un recrutement de cadre : 12 semaines, enquête 2026 de l'Apec.
SOURCE = {"nom": "Apec, Pratiques de recrutement de cadres, édition 2026", "url": "https://www.force-ouvriere.fr/IMG/pdf/pratiques-recrutement2026.pdf"}


@dataclass(frozen=True)
class Phase:
    cle: str
    nom: str
    but: str
    avant: int  # commence ce nombre de mois avant ta disponibilité (la première commence tout de suite)
    rythme: tuple[int, int, int]  # par semaine : candidatures, prises de contact, simulations


PHASES = (
    Phase("bases", "Poser les bases", "Un CV au point, des critères justes et des alertes qui cherchent pour toi.", 99, (2, 2, 1)),
    Phase("reseau", "Te faire connaître", "Quand les postes de la rentrée sortiront, des gens sur place connaîtront déjà ton nom.", 7, (3, 3, 1)),
    Phase("vague", "Candidater chaque semaine", "Un recrutement dure environ trois mois : une candidature envoyée à ce moment-là tombe juste pour ta date.", 5, (8, 2, 1)),
    Phase("signer", "Choisir et signer", "Comparer, négocier, obtenir la proposition par écrit.", 2, (5, 0, 1)),
)


def _mois_avant(d: date, n: int) -> date:
    rang = d.year * 12 + d.month - 1 - n
    return date(rang // 12, rang % 12 + 1, 1)


def _local(d: datetime) -> date:
    return d.replace(tzinfo=ZoneInfo("UTC")).astimezone(FUSEAU).date()


def cible_date(s: Session, jour: date) -> tuple[date, bool]:
    """Le premier jour possible, et s'il vient de toi. Sans réponse, le plan vise la prochaine rentrée."""
    dit = calendrier.disponible_le(profil.lire(s).reponse("disponibilite"), jour)
    if dit and dit > jour:
        return dit.replace(day=1), True
    if dit:  # disponible tout de suite : trois mois, le temps d'un recrutement
        return _mois_avant(jour, -3), True
    return date(jour.year + (jour.month > 5), 9, 1), False


def periodes(depart: date, fin: date) -> list[tuple[Phase, date, date]]:
    """Chaque phase et ses dates. Les phases qui n'ont plus la place de tenir sont raccourcies, jamais supprimées."""
    bornes = [max(depart, _mois_avant(fin, p.avant)) for p in PHASES[1:]] + [fin]
    sortie, debut = [], depart
    for p, borne in zip(PHASES, bornes, strict=True):
        borne = max(borne, debut)
        sortie.append((p, debut, max(debut, borne - timedelta(days=1))))
        debut = borne
    return sortie


# ------------------------------------------------------------------ tâches


def _garde(s: Session) -> dict[str, Any]:
    ligne = s.get(Reglage, "plan")
    return {"etats": {}, "ajouts": [], "depart": None} | (ligne.valeur if ligne else {})


def _ecrire(s: Session, g: dict[str, Any]) -> None:
    ligne = s.get(Reglage, "plan")
    if ligne:
        ligne.valeur = g
    else:
        s.add(Reglage(cle="plan", valeur=g))
    s.flush()


def _tache(phase: str, ident: str, titre: str, detail: str, lien: str = "", n: int | None = None, sur: int = 1, echeance: date | None = None) -> dict[str, Any]:
    """`n` : ce que Tremplin a compté. Absent, c'est à toi de cocher."""
    detail = detail.replace("« ", "«\u00a0").replace(" »", "\u00a0»")  # un guillemet ne passe jamais seul à la ligne
    return {"phase": phase, "id": ident, "titre": titre, "detail": detail, "lien": lien, "auto": n is not None, "n": min(n, sur) if n is not None else None, "sur": sur, "echeance": echeance.isoformat() if echeance else None}


def _taches(s: Session, jour: date) -> list[dict[str, Any]]:
    p, regl = profil.lire(s), reglages.lire(s, "courriel")
    suivies = [e.etat for e in s.scalars(select(Cible)) if e.etat != "ecartee"]
    cv_de_base = s.scalar(select(func.count()).select_from(Document).where(Document.type == "cv", Document.offre_id.is_(None)))
    candidatures = list(s.scalars(select(Candidature)))
    envoyees = [c for c in candidatures if c.envoyee_le]
    q = questionnaire.avancement(s)
    cles = coffre.etat()
    manques = p.manques()
    dispo = p.reponse("disponibilite")
    histoires_pretes = sum(all(getattr(h, x).strip() for x in ("situation", "tache", "action", "resultat")) for h in s.scalars(select(Histoire)))
    pl300 = next((c for c in p.certifications if "PL-300" in c.nom.upper()), None)
    poste = p.en_poste()
    chez = poste.entreprise if poste and poste.entreprise else "ton entreprise"
    retards = [c for c in candidatures if suivi.a_relancer(c)]
    reponses = [c for c in envoyees if c.premiere_reponse_le or c.statut in suivi.REPONSES]
    rendez_vous = len({e.candidature_id for e in s.scalars(select(Entretien))} | {c.id for c in candidatures if c.statut in ("entretien", "proposition", "acceptee")})
    taux = f" Pour l'instant : {len(reponses)} sur {len(envoyees)}." if len(envoyees) >= 5 else ""

    t = [
        _tache("bases", "questionnaire", "Répondre au questionnaire", "Tes chiffres, tes outils et ton salaire entrent dans le CV et dans le tri des offres.", "/questionnaire", q["faites"], q["total"]),
        _tache("bases", "cv", "Avoir un CV de base complet", manques[0]["texte"] if manques else "Relis-le une fois à voix haute, puis fais-le relire.", f"/profil?section={manques[0]['section']}" if manques else "/cv",
               int(not manques and bool(cv_de_base))),
        _tache("bases", "courriel", "Connecter ta boîte mail", "Les réponses arrivent seules dans Tremplin. Rien n'est modifié dans ta boîte.", "/reglages?section=courriel", int(bool(regl["actif"]))),
        _tache("bases", "alertes", "Créer tes alertes LinkedIn, Indeed et HelloWork", "Leurs messages arrivent dans ta boîte et Tremplin en fait des offres. Les liens sont prêts dans les réglages.", "/reglages?section=courriel",
               int(s.scalar(select(Offre.id).where(Offre.source.like("alerte:%")).limit(1)) is not None)),
        _tache("bases", "sources", "Ajouter les clés gratuites Adzuna et France Travail", "Ce sont elles qui apporteront le plus d'offres en plus.", "/reglages?section=sources",
               int(cles["adzuna_id"] and cles["adzuna_cle"]) + int(cles["ft_id"] and cles["ft_secret"]), 2),
        _tache("bases", "entreprises", "Suivre dix entreprises", "Celles qui recrutent déjà dans tes critères sont proposées.", "/entreprises?vue=suggestions", len(suivies), 10),
        _tache("bases", "linkedin", "Mettre ton profil LinkedIn à jour", f"Un titre clair (métier, outil principal{', disponible en ' + dispo.lower() if dispo else ''}), les mêmes chiffres que sur ton CV, et le signal « à l'écoute » visible des recruteurs. Les textes sont prêts.", "/profil?section=linkedin"),
        _tache("bases", "histoires", "Écrire ta présentation et trois histoires", "Elles servent dans tous les entretiens.", "/entrainement?mode=histoires", int(s.get(Reglage, "presentation") is not None) + min(3, histoires_pretes), 4),
        _tache("reseau", "pl300", "Passer la certification PL-300", "Elle montre ton niveau sur Power BI à quelqu'un qui ne peut pas voir tes rapports."
               + (f" Prévue : {pl300.date}." if pl300 and pl300.en_cours and pl300.date else ""), "https://learn.microsoft.com/fr-fr/credentials/certifications/data-analyst-associate/", int(pl300 is not None and not pl300.en_cours)),
        _tache("reseau", "portfolio", "Mettre ton portfolio en ligne", "Tremplin prépare la page à partir de ton profil. Il te reste à ajouter une image et à la publier.", "/profil?section=portfolio", int(bool(p.identite.site.strip()))),
        _tache("reseau", "contacts", "Contacter des personnes dans dix entreprises", "Les messages sont prêts sur la fiche de chaque entreprise.", "/entreprises", sum(x in ("contactee", "echange") for x in suivies), 10),
        _tache("reseau", "spontanees", "Envoyer cinq candidatures spontanées", "Aux entreprises que tu suis et qui n'ont pas encore d'offre pour toi.", "/entreprises", sum(c.spontanee for c in envoyees), 5),
        _tache("reseau", "simulations", "Faire quatre simulations d'entretien", "Une par semaine suffit.", "/entrainement?mode=simulation", len(entretien.simulations(s)), 4),
        _tache("reseau", "employeur", f"Demander à {chez} si un poste est possible après ton contrat", "Même si tu veux partir : une proposition te donne un point de comparaison pour négocier."),
        _tache("reseau", "recommandation", "Demander une recommandation à ton responsable", "Deux ou trois phrases sur LinkedIn, à propos d'un projet précis. Propose un brouillon."),
        _tache("vague", "envois", "Envoyer quarante candidatures ciblées", "Un CV adapté à chaque fois. Mieux vaut trois bonnes candidatures que dix copies.", "/offres", len(envoyees), 40),
        _tache("vague", "relances", "N'avoir aucune relance en retard", f"{len(retards)} à faire aujourd'hui." if retards else "Une semaine après l'envoi, le message est prêt.", "/agenda", int(bool(envoyees) and not retards)),
        _tache("vague", "bilan", "Faire le point après vingt envois", f"Peu de réponses : reprends le CV et les critères. Des entretiens sans suite : travaille tes réponses.{taux}", "/"),
        _tache("vague", "entretiens", "Décrocher trois entretiens", "Même pour un poste moyen : le premier entretien sert surtout au suivant.", "/candidatures", rendez_vous, 3),
        _tache("signer", "comparer", "Comparer les propositions sur les mêmes points", "Fixe et variable, télétravail, trajet, équipe, outils, formation, période d'essai."),
        _tache("signer", "negocier", "Négocier avant de signer", "Le message est prêt dans l'onglet Messages, quand la candidature passe en « Proposition ».", "/candidatures"),
        _tache("signer", "ecrit", "Obtenir la proposition par écrit", "Le poste, la rémunération et la date d'entrée doivent y figurer."),
        _tache("signer", "fin_contrat", f"Vérifier la date de fin de ton contrat chez {chez}" if poste else "Vérifier la fin de ton contrat actuel", "Ta date d'entrée doit venir après."),
        _tache("signer", "prevenir", "Prévenir les autres entreprises", "Deux phrases courtoises : tu les recroiseras.", "/candidatures", int(any(c.statut == "acceptee" for c in candidatures) and all(c.statut in suivi.CLOS for c in candidatures))),
    ]
    envoyees_chez = {cle_entreprise(c.entreprise) for c in envoyees}
    for x in cibles.programmes(s, jour):
        if x["etat"] in ("ouvert", "bientot"):
            ouvre, ferme = date.fromisoformat(x["ouvre"]), date.fromisoformat(x["ferme"])
            quand = f"Candidatures ouvertes jusqu'au {ferme:%d/%m}" if x["etat"] == "ouvert" else f"Ouverture le {ouvre:%d/%m}, fermeture le {ferme:%d/%m}"
            fait = cle_entreprise(x["entreprise"]) in envoyees_chez
            t.append(_tache("programme", f"programme-{x['id']}", f"Décider pour le programme {x['entreprise']}", f"{quand}. {x['attention']}", "/entreprises?vue=programmes", 1 if fait else None, 1, ferme))
    return t


def construire(s: Session, aujourd_hui: date | None = None) -> dict[str, Any]:
    jour = aujourd_hui or datetime.now(FUSEAU).date()
    g = _garde(s)
    fin, dite = cible_date(s, jour)
    depart = min(jour, date.fromisoformat(g["depart"])) if g["depart"] else jour
    calendrier_ = periodes(depart, fin)
    rang = max(i for i, (_, a, _b) in enumerate(calendrier_) if i == 0 or a <= jour)
    en_cours = PHASES[rang].cle

    def phase_de(t: dict[str, Any]) -> str:
        """Un programme daté se range dans la phase où il ferme."""
        if t["phase"] != "programme":
            return t["phase"]
        ferme = date.fromisoformat(t["echeance"])
        return next((p.cle for p, a, b in calendrier_ if a <= ferme <= b), en_cours)

    toutes = _taches(s, jour) + [_tache(a["phase"], a["id"], a["titre"], "") | {"perso": True} for a in g["ajouts"]]
    phases = []
    for i, (p, a, b) in enumerate(calendrier_):
        siennes = []
        for t in toutes:
            if phase_de(t) != p.cle:
                continue
            compte = t["auto"] and t["n"] >= t["sur"]
            etat = g["etats"].get(t["id"])
            siennes.append(t | {"compte": compte, "fait": compte or etat == "fait", "ecartee": etat == "ecartee", "perso": t.get("perso", False)})
        siennes.sort(key=lambda t: (t["ecartee"], t["echeance"] or "9"))
        utiles = [t for t in siennes if not t["ecartee"]]
        phases.append({
            "cle": p.cle, "nom": p.nom, "but": p.but, "debut": a.isoformat(), "fin": b.isoformat(), "etat": "en_cours" if i == rang else "passee" if i < rang else "a_venir",
            "taches": siennes, "faites": sum(t["fait"] for t in utiles), "total": len(utiles),
        })
    a_faire = [t | {"phase_nom": ph["nom"]} for ph in phases[: rang + 1] for t in ph["taches"] if not t["fait"] and not t["ecartee"]]
    a_faire.sort(key=lambda t: t["echeance"] or "9")
    return {
        "disponible": {"date": fin.isoformat(), "dire": calendrier.dire_mois(fin), "mois": (fin.year - jour.year) * 12 + fin.month - jour.month, "dite": dite},
        "phase": en_cours, "phases": phases, "prochaines": a_faire[:3], "semaine": _semaine(s, jour, PHASES[rang]), "source": SOURCE,
        "faites": sum(x["faites"] for x in phases), "total": sum(x["total"] for x in phases),
    }


def _semaine(s: Session, jour: date, phase: Phase) -> dict[str, Any]:
    """Ce que tu as fait depuis lundi, face au rythme conseillé pour cette période."""
    lundi = jour - timedelta(days=jour.weekday())

    def depuis(d: datetime | str | None) -> bool:
        return d is not None and _local(datetime.fromisoformat(d.replace("Z", "")) if isinstance(d, str) else d) >= lundi

    envois = sum(depuis(c.envoyee_le) for c in s.scalars(select(Candidature)))
    contacts = sum(any(j["texte"].startswith(cibles.ETATS["contactee"]) and depuis(j["quand"]) for j in e.journal) for e in s.scalars(select(Cible)))
    faites = sum(depuis(x["quand"]) for x in entretien.simulations(s))
    conseils = zip(("candidatures", "contacts", "simulations"), (envois, contacts, faites), phase.rythme, strict=True)
    return {"mesures": [{"cle": c, "fait": n, "conseil": r} for c, n, r in conseils if r], "objectif": reglages.lire(s, "suivi")["objectif_semaine"], "conseil": phase.rythme[0]}


# ----------------------------------------------------------------- actions


def marquer(s: Session, ident: str, etat: str) -> None:
    """« fait », « ecartee », ou vide pour revenir en arrière."""
    g = _garde(s)
    if ident not in {t["id"] for t in _taches(s, datetime.now(FUSEAU).date())} | {a["id"] for a in g["ajouts"]}:
        raise KeyError(ident)
    etats = {k: v for k, v in g["etats"].items() if k != ident}
    _ecrire(s, g | {"etats": etats | ({ident: etat} if etat else {})})


def ajouter(s: Session, phase: str, titre: str) -> None:
    g = _garde(s)
    numero = max([int(a["id"].split("-")[1]) for a in g["ajouts"]], default=0) + 1
    _ecrire(s, g | {"ajouts": [*g["ajouts"], {"id": f"perso-{numero}", "phase": phase, "titre": titre.strip()}]})


def retirer(s: Session, ident: str) -> None:
    g = _garde(s)
    if ident not in {a["id"] for a in g["ajouts"]}:
        raise KeyError(ident)
    _ecrire(s, g | {"ajouts": [a for a in g["ajouts"] if a["id"] != ident], "etats": {k: v for k, v in g["etats"].items() if k != ident}})


def commencer(s: Session) -> None:
    """Retient le premier jour du plan, pour que la première phase garde ses dates."""
    g = _garde(s)
    if not g["depart"]:
        _ecrire(s, g | {"depart": datetime.now(FUSEAU).date().isoformat()})


def resume(s: Session) -> dict[str, Any]:
    p = construire(s)
    ph = next(x for x in p["phases"] if x["cle"] == p["phase"])
    return {"phase": ph["nom"], "faites": ph["faites"], "total": ph["total"], "fin": ph["fin"], "prochaines": [{k: t[k] for k in ("id", "titre", "lien", "echeance")} for t in p["prochaines"]], "mois": p["disponible"]["mois"], "disponible": p["disponible"]["dire"], "dite": p["disponible"]["dite"]}


def prevenir(s: Session, aujourd_hui: date | None = None) -> int:
    """Un mot quand une nouvelle phase commence, et cinq jours avant la fin d'un programme pas encore tranché."""
    jour = aujourd_hui or datetime.now(FUSEAU).date()
    if not _garde(s)["depart"]:  # plan jamais ouvert : pas de rappel
        return 0
    p, nb = construire(s, jour), 0
    for ph in p["phases"][1:]:
        if ph["etat"] == "en_cours" and ph["debut"] <= jour.isoformat():
            nb += bool(notifs.creer(s, "relance", f"Ton plan : {ph['nom'].lower()}", ph["but"], "/plan", cle=f"plan:{ph['cle']}:{ph['debut']}"))
    for ph in p["phases"]:
        for t in ph["taches"]:
            if t["echeance"] and not t["fait"] and not t["ecartee"] and 0 <= (date.fromisoformat(t["echeance"]) - jour).days <= 5:
                nb += bool(notifs.creer(s, "relance", t["titre"], t["detail"], t["lien"], "alerte", cle=f"plan:{t['id']}"))
    return nb

