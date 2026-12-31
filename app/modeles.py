"""Tables de la base."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import maintenant
from .db import Base


class Offre(Base):
    __tablename__ = "offres"
    __table_args__ = (
        UniqueConstraint("source", "ref_externe", name="uq_offre_source_ref"),
        Index("ix_offres_tri", "active", "etat", "score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(40), index=True)
    ref_externe: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text, default="")
    url_postuler: Mapped[str] = mapped_column(Text, default="")
    titre: Mapped[str] = mapped_column(Text)
    entreprise: Mapped[str] = mapped_column(Text, default="")

    lieu: Mapped[str] = mapped_column(Text, default="")
    ville: Mapped[str | None] = mapped_column(String(120))
    departement: Mapped[str | None] = mapped_column(String(4))
    region: Mapped[str | None] = mapped_column(String(4))
    pays: Mapped[str | None] = mapped_column(String(4))
    lat: Mapped[float | None]
    lon: Mapped[float | None]
    distance_km: Mapped[int | None]
    teletravail: Mapped[str | None] = mapped_column(String(12))  # sur_site | hybride | total

    contrat: Mapped[str | None] = mapped_column(String(14))
    experience_min: Mapped[float | None]
    niveau: Mapped[str | None] = mapped_column(String(12))  # junior | confirme | senior | direction
    salaire_min: Mapped[int | None]
    salaire_max: Mapped[int | None]
    salaire_texte: Mapped[str | None] = mapped_column(Text)
    debut: Mapped[str | None] = mapped_column(String(16))  # 2027-02 | des_que_possible
    jeunes: Mapped[str | None] = mapped_column(Text)  # passage de l'annonce qui vise les jeunes diplômés
    langue: Mapped[str] = mapped_column(String(4), default="fr")
    famille: Mapped[str | None] = mapped_column(String(30), index=True)

    description_html: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    index_texte: Mapped[str] = mapped_column(Text, default="")  # texte simplifié pour la recherche
    email_contact: Mapped[str | None] = mapped_column(String(200))
    competences: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    score: Mapped[int] = mapped_column(default=0)
    score_detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    publiee_le: Mapped[datetime | None]
    collectee_le: Mapped[datetime] = mapped_column(default=maintenant)
    revue_le: Mapped[datetime] = mapped_column(default=maintenant)  # dernière fois vue dans la source
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    etat: Mapped[str] = mapped_column(String(12), default="nouvelle")  # nouvelle | vue | favorite | masquee
    version: Mapped[int] = mapped_column(default=0)  # règles d'analyse appliquées, voir collecte.VERSION
    manuelle: Mapped[bool] = mapped_column(Boolean, default=False)  # ajoutée par lien, par texte ou par le favori
    cle_doublon: Mapped[str] = mapped_column(String(300), index=True, default="")
    doublon_de: Mapped[int | None] = mapped_column(ForeignKey("offres.id"))

    candidatures: Mapped[list[Candidature]] = relationship(back_populates="offre")

    @property
    def resume_seul(self) -> bool:
        """Reçue par une alerte mail : on ne connaît que son intitulé, son entreprise et sa ville."""
        return (self.source or "").startswith("alerte:") and not self.manuelle


class Candidature(Base):
    __tablename__ = "candidatures"

    id: Mapped[int] = mapped_column(primary_key=True)
    offre_id: Mapped[int | None] = mapped_column(ForeignKey("offres.id"), index=True)
    entreprise: Mapped[str] = mapped_column(Text)
    poste: Mapped[str] = mapped_column(Text)
    lieu: Mapped[str] = mapped_column(Text, default="")
    url: Mapped[str] = mapped_column(Text, default="")
    email_contact: Mapped[str | None] = mapped_column(String(200))
    # a_preparer | envoyee | relancee | entretien | proposition | acceptee | refusee | sans_reponse | retiree
    statut: Mapped[str] = mapped_column(String(16), default="a_preparer", index=True)
    canal: Mapped[str | None] = mapped_column(String(20))  # email | site | linkedin | autre
    envoyee_le: Mapped[datetime | None]
    premiere_reponse_le: Mapped[datetime | None]
    relance_le: Mapped[datetime | None]
    nb_relances: Mapped[int] = mapped_column(default=0)
    close_le: Mapped[datetime | None]
    cv_id: Mapped[int | None]
    lettre_id: Mapped[int | None]
    message: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # brouillon d'e-mail {sujet, corps}
    notes: Mapped[str] = mapped_column(Text, default="")
    fiche: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # fiche de préparation d'entretien
    spontanee: Mapped[bool] = mapped_column(Boolean, default=False)  # envoyée sans annonce
    creee_le: Mapped[datetime] = mapped_column(default=maintenant)
    maj_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)

    offre: Mapped[Offre | None] = relationship(back_populates="candidatures")
    evenements: Mapped[list[Evenement]] = relationship(
        back_populates="candidature", cascade="all, delete-orphan", order_by="(Evenement.quand.desc(), Evenement.id.desc())"
    )
    contacts: Mapped[list[Contact]] = relationship(back_populates="candidature", cascade="all, delete-orphan")
    entretiens: Mapped[list[Entretien]] = relationship(
        back_populates="candidature", cascade="all, delete-orphan", order_by="Entretien.debut"
    )
    courriels: Mapped[list[Courriel]] = relationship(
        back_populates="candidature", order_by="Courriel.quand.desc()"
    )


class Evenement(Base):
    """Journal d'une candidature : tout ce qui s'est passé, dans l'ordre."""

    __tablename__ = "evenements"

    id: Mapped[int] = mapped_column(primary_key=True)
    candidature_id: Mapped[int] = mapped_column(ForeignKey("candidatures.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))
    quand: Mapped[datetime] = mapped_column(default=maintenant)
    titre: Mapped[str] = mapped_column(Text)
    detail: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    candidature: Mapped[Candidature] = relationship(back_populates="evenements")


class Document(Base):
    """CV ou lettre générés : contenu structuré, source LaTeX et PDF."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(10))  # cv | lettre
    nom: Mapped[str] = mapped_column(Text)
    offre_id: Mapped[int | None] = mapped_column(ForeignKey("offres.id"), index=True)
    candidature_id: Mapped[int | None] = mapped_column(index=True)
    gabarit: Mapped[str] = mapped_column(String(20), default="classique")
    couleur: Mapped[str] = mapped_column(String(7), default="#1F3A5F")
    langue: Mapped[str] = mapped_column(String(4), default="fr")
    contenu: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    latex: Mapped[str] = mapped_column(Text, default="")
    latex_manuel: Mapped[bool] = mapped_column(Boolean, default=False)
    fichier: Mapped[str | None] = mapped_column(Text)
    pages: Mapped[int] = mapped_column(default=0)
    analyse: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    moteur: Mapped[str] = mapped_column(String(20), default="regles")
    cree_le: Mapped[datetime] = mapped_column(default=maintenant)
    maj_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)


class Courriel(Base):
    __tablename__ = "courriels"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(String(400), unique=True)
    sens: Mapped[str] = mapped_column(String(8))  # recu | envoye
    de_nom: Mapped[str] = mapped_column(Text, default="")
    de_adresse: Mapped[str] = mapped_column(Text, default="")
    a_adresse: Mapped[str] = mapped_column(Text, default="")
    sujet: Mapped[str] = mapped_column(Text, default="")
    corps: Mapped[str] = mapped_column(Text, default="")
    quand: Mapped[datetime] = mapped_column(default=maintenant, index=True)
    # accuse | refus | entretien | test | proposition | infos | autre
    categorie: Mapped[str] = mapped_column(String(14), default="autre")
    confiance: Mapped[int] = mapped_column(default=0)
    indices: Mapped[list[str]] = mapped_column(JSON, default=list)
    candidature_id: Mapped[int | None] = mapped_column(ForeignKey("candidatures.id", ondelete="SET NULL"), index=True)
    rattachement: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    statut_propose: Mapped[str | None] = mapped_column(String(16))
    traite: Mapped[bool] = mapped_column(Boolean, default=False)

    candidature: Mapped[Candidature | None] = relationship(back_populates="courriels")


class Contact(Base):
    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    candidature_id: Mapped[int] = mapped_column(ForeignKey("candidatures.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text, default="")
    email: Mapped[str] = mapped_column(Text, default="")
    telephone: Mapped[str] = mapped_column(Text, default="")
    lien: Mapped[str] = mapped_column(Text, default="")

    candidature: Mapped[Candidature] = relationship(back_populates="contacts")


class Entretien(Base):
    __tablename__ = "entretiens"

    id: Mapped[int] = mapped_column(primary_key=True)
    candidature_id: Mapped[int] = mapped_column(ForeignKey("candidatures.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20), default="visio")  # telephone | visio | sur_place | test
    debut: Mapped[datetime]
    duree_min: Mapped[int] = mapped_column(default=45)
    lieu: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    bilan: Mapped[str] = mapped_column(Text, default="")
    rappel_envoye: Mapped[bool] = mapped_column(Boolean, default=False)

    candidature: Mapped[Candidature] = relationship(back_populates="entretiens")


class Cible(Base):
    """Entreprise suivie en dehors d'une annonce : où en est le contact, avec qui, et la prochaine étape."""

    __tablename__ = "cibles"

    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(Text)
    cle: Mapped[str] = mapped_column(String(300), unique=True)  # nom simplifié, voir profil.cle_entreprise
    etat: Mapped[str] = mapped_column(String(12), default="a_contacter")  # a_contacter | contactee | echange | ecartee
    site: Mapped[str] = mapped_column(Text, default="")  # page carrières ou site
    action: Mapped[str] = mapped_column(Text, default="")  # prochaine étape, à la date relance_le
    relance_le: Mapped[datetime | None]
    fiche: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # registre public, voir registre.py
    contacts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    journal: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")
    creee_le: Mapped[datetime] = mapped_column(default=maintenant)
    maj_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)


class Histoire(Base):
    """Réalisation racontée en quatre temps (situation, tâche, action, résultat), prête pour un entretien."""

    __tablename__ = "histoires"

    id: Mapped[int] = mapped_column(primary_key=True)
    titre: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(120), default="")  # réalisation ou projet du profil dont elle part
    situation: Mapped[str] = mapped_column(Text, default="")
    tache: Mapped[str] = mapped_column(Text, default="")
    action: Mapped[str] = mapped_column(Text, default="")
    resultat: Mapped[str] = mapped_column(Text, default="")
    themes: Mapped[list[str]] = mapped_column(JSON, default=list)  # voir histoires.THEMES
    creee_le: Mapped[datetime] = mapped_column(default=maintenant)
    maj_le: Mapped[datetime] = mapped_column(default=maintenant, onupdate=maintenant)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    genre: Mapped[str] = mapped_column(String(20))  # offre | reponse | relance | entretien | systeme
    titre: Mapped[str] = mapped_column(Text)
    texte: Mapped[str] = mapped_column(Text, default="")
    lien: Mapped[str] = mapped_column(Text, default="")
    niveau: Mapped[str] = mapped_column(String(10), default="info")  # info | succes | alerte
    cle: Mapped[str | None] = mapped_column(String(200), index=True)  # évite les répétitions
    creee_le: Mapped[datetime] = mapped_column(default=maintenant, index=True)
    lue_le: Mapped[datetime | None]


class Reglage(Base):
    __tablename__ = "reglages"

    cle: Mapped[str] = mapped_column(String(60), primary_key=True)
    valeur: Mapped[Any] = mapped_column(JSON)


class Collecte(Base):
    """Un passage de collecte, source par source."""

    __tablename__ = "collectes"

    id: Mapped[int] = mapped_column(primary_key=True)
    debut: Mapped[datetime] = mapped_column(default=maintenant)
    fin: Mapped[datetime | None]
    lues: Mapped[int] = mapped_column(default=0)
    retenues: Mapped[int] = mapped_column(default=0)
    nouvelles: Mapped[int] = mapped_column(default=0)
    detail: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class Revision(Base):
    """Auto-évaluation des questions d'entraînement (répétition espacée)."""

    __tablename__ = "revisions"

    question: Mapped[str] = mapped_column(String(60), primary_key=True)
    niveau: Mapped[int] = mapped_column(default=0)
    vues: Mapped[int] = mapped_column(default=0)
    reussies: Mapped[int] = mapped_column(default=0)
    prochaine_le: Mapped[datetime] = mapped_column(default=maintenant)
