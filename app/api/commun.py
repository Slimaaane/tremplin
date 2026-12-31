"""Outils partagés par les routes."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Annotated, TypeVar

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import Base, session

T = TypeVar("T", bound=Base)

# « function » : la base est validée avant l'envoi de la réponse, sinon l'écran relirait l'ancien état.
S = Annotated[Session, Depends(session, scope="function")]

_tour = asyncio.Lock()


async def _chacun_son_tour() -> AsyncIterator[None]:
    async with _tour:
        yield


def _seule(_: Annotated[None, Depends(_chacun_son_tour, scope="function")], s: S) -> Session:
    return s


# Pour relire un réglage, le modifier et le réécrire : deux demandes simultanées s'effaceraient l'une l'autre.
# Le tour est pris avant d'ouvrir la base et rendu après sa validation. À réserver aux routes rapides.
Seule = Annotated[Session, Depends(_seule, scope="function")]


def trouver(s: Session, table: type[T], ident: int, nom: str) -> T:
    ligne = s.get(table, ident)
    if ligne is None:
        raise HTTPException(404, f"{nom} introuvable.")
    return ligne
