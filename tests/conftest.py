"""Chaque session de tests travaille dans un dossier et un coffre jetables."""

import os
import tempfile

os.environ["TREMPLIN_DONNEES"] = tempfile.mkdtemp(prefix="tremplin-tests-")
os.environ["TREMPLIN_COFFRE"] = "memoire"
os.environ["TREMPLIN_SANS_TACHES"] = "1"

import pytest  # noqa: E402

from app import db  # noqa: E402

db.creer_tables()


@pytest.fixture
def s():
    """Session annulée à la fin du test."""
    session = db.Fabrique()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture(scope="session")
def profil():
    from app import profil as p

    return p.par_defaut()


@pytest.fixture
def exemple():
    """La personne fictive livrée avec le code, pour les tests qui citent un profil précis."""
    from app import config
    from app.profil import Profil

    return Profil.model_validate_json((config.SEED / "profil.exemple.json").read_text(encoding="utf-8"))
