"""Notifications : dans l'application, sur le Mac, et sur Discord si tu le souhaites."""

from __future__ import annotations

import logging
import queue
import subprocess
import sys
import threading
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from . import coffre, reglages
from .config import iso, maintenant
from .modeles import Notification

log = logging.getLogger("tremplin.notifs")
_abonnes: set[queue.Queue] = set()
_verrou = threading.Lock()


# ------------------------------------------------------------- temps réel


def abonner() -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=50)
    with _verrou:
        _abonnes.add(q)
    return q


def desabonner(q: queue.Queue) -> None:
    with _verrou:
        _abonnes.discard(q)


def diffuser(type_: str, donnees: dict[str, Any] | None = None) -> None:
    """Prévient les onglets ouverts qu'il y a du nouveau."""
    with _verrou:
        for q in list(_abonnes):
            try:
                q.put_nowait({"type": type_, **(donnees or {})})
            except queue.Full:
                _abonnes.discard(q)


# ---------------------------------------------------------------- création


def en_dict(n: Notification) -> dict[str, Any]:
    return {"id": n.id, "genre": n.genre, "titre": n.titre, "texte": n.texte, "lien": n.lien, "niveau": n.niveau, "creee_le": iso(n.creee_le), "lue": n.lue_le is not None}


def creer(s: Session, genre: str, titre: str, texte: str = "", lien: str = "", niveau: str = "info", cle: str | None = None) -> Notification | None:
    """Crée une notification une seule fois par `cle`, puis la diffuse une fois la base à jour."""
    if cle and s.scalar(select(Notification.id).where(Notification.cle == cle)):
        return None
    n = Notification(genre=genre, titre=titre, texte=texte, lien=lien, niveau=niveau, cle=cle)
    s.add(n)
    s.flush()
    donnees, options = en_dict(n), reglages.lire(s, "notifications")

    @event.listens_for(s, "after_commit", once=True)
    def _apres(_: Session) -> None:
        diffuser("notification", {"notification": donnees})
        threading.Thread(target=_exterieur, args=(donnees, options), daemon=True).start()

    return n


def _exterieur(n: dict[str, Any], options: dict[str, Any]) -> None:
    if options.get("macos"):
        sur_mac(n["titre"], n["texte"])
    if options.get("discord"):
        sur_discord(n)


def sur_mac(titre: str, texte: str) -> None:
    if sys.platform != "darwin" or coffre._memoire is not None:
        return
    # Les textes passent en arguments : rien n'est interprété comme du script.
    script = 'on run argv\ndisplay notification (item 2 of argv) with title "Tremplin" subtitle (item 1 of argv)\nend run'
    try:
        subprocess.run(["osascript", "-e", script, titre[:120], texte[:200]], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        log.info("Notification macOS non affichée")


def sur_discord(n: dict[str, Any]) -> str | None:
    """Renvoie un message d'erreur, ou None si tout va bien."""
    url = coffre.lire("discord_webhook")
    if not url:
        return "Aucun webhook enregistré."
    if not url.startswith(("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/")):
        return "Ce n'est pas une adresse de webhook Discord."
    couleurs = {"succes": 0x0AAC23, "alerte": 0xF18A59, "info": 0x257DE0}
    try:
        r = httpx.post(url, timeout=10, json={"username": "Tremplin", "allowed_mentions": {"parse": []},
                                              "embeds": [{"title": n["titre"][:250], "description": n["texte"][:1500], "color": couleurs.get(n["niveau"], 0x257DE0)}]})
        return None if r.status_code < 300 else f"Discord a répondu {r.status_code}."
    except httpx.HTTPError:
        return "Discord est injoignable."


# ----------------------------------------------------------------- lecture


def non_lues(s: Session) -> int:
    return s.scalar(select(func.count()).select_from(Notification).where(Notification.lue_le.is_(None))) or 0


def lister(s: Session, limite: int = 60) -> list[dict[str, Any]]:
    return [en_dict(n) for n in s.scalars(select(Notification).order_by(Notification.creee_le.desc(), Notification.id.desc()).limit(limite))]


def marquer_lues(s: Session, ids: list[int] | None = None) -> None:
    requete = select(Notification).where(Notification.lue_le.is_(None))
    if ids is not None:
        requete = requete.where(Notification.id.in_(ids))
    for n in s.scalars(requete):
        n.lue_le = maintenant()


def nettoyer(s: Session) -> None:
    limite = maintenant() - timedelta(days=90)
    for n in s.scalars(select(Notification).where(Notification.creee_le < limite, Notification.lue_le.is_not(None))):
        s.delete(n)


