"""Secrets : rangés dans le Trousseau de macOS ou le Gestionnaire d'identification de Windows, jamais dans un fichier ni dans la base."""

from __future__ import annotations

import os

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE = "Tremplin"
NOMS = {
    "courriel_mdp": "Mot de passe d'application de la boîte mail",
    "adzuna_id": "Identifiant Adzuna",
    "adzuna_cle": "Clé Adzuna",
    "ft_id": "Identifiant France Travail",
    "ft_secret": "Secret France Travail",
    "anthropic_cle": "Clé API Claude",
    "discord_webhook": "Webhook Discord",
}

# Les tests utilisent un coffre en mémoire pour ne pas toucher au vrai.
_memoire: dict[str, str] | None = {} if os.getenv("TREMPLIN_COFFRE") == "memoire" else None


def lire(nom: str) -> str | None:
    if _memoire is not None:
        return _memoire.get(nom)
    try:
        return keyring.get_password(SERVICE, nom) or None
    except KeyringError:
        return None


def ecrire(nom: str, valeur: str) -> None:
    if nom not in NOMS:
        raise KeyError(nom)
    if _memoire is not None:
        _memoire[nom] = valeur
        return
    keyring.set_password(SERVICE, nom, valeur)


def effacer(nom: str) -> None:
    if _memoire is not None:
        _memoire.pop(nom, None)
        return
    try:
        keyring.delete_password(SERVICE, nom)
    except PasswordDeleteError:
        pass


def etat() -> dict[str, bool]:
    """Ce qui est renseigné, sans jamais renvoyer les valeurs."""
    return {nom: bool(lire(nom)) for nom in NOMS}
