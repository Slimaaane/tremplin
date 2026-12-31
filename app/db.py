"""Connexion SQLite."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config

config.preparer_dossiers()
moteur = create_engine(
    f"sqlite:///{config.DONNEES / 'tremplin.db'}",
    connect_args={"check_same_thread": False, "timeout": 20},
)


@event.listens_for(moteur, "connect")
def _pragmas(connexion, _):
    cur = connexion.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")  # sûr avec WAL, et bien plus rapide à l'écriture
    cur.execute("PRAGMA foreign_keys=ON")
    cur.close()


Fabrique = sessionmaker(moteur, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


@contextmanager
def ouvrir() -> Iterator[Session]:
    """Session pour les tâches de fond : valide à la fin, annule en cas d'erreur."""
    s = Fabrique()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def session() -> Iterator[Session]:
    """Dépendance FastAPI."""
    with ouvrir() as s:
        yield s


def creer_tables() -> None:
    from . import modeles  # noqa: F401  (enregistre les tables)

    Base.metadata.create_all(moteur)
    _ajouter_colonnes()


def _ajouter_colonnes() -> None:
    """Mise à niveau simple : une colonne ajoutée au modèle est créée dans la base existante, avec sa valeur par défaut."""
    presentes = inspect(moteur)
    with moteur.begin() as c:
        for table in Base.metadata.sorted_tables:
            connues = {x["name"] for x in presentes.get_columns(table.name)}
            for col in table.columns:
                if col.name in connues:
                    continue
                c.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col.type.compile(moteur.dialect)}'))
                defaut = getattr(col.default, "arg", None)
                if col.default is not None:
                    c.execute(table.update().values({col.name: defaut(None) if callable(defaut) else defaut}))
