"""Banque de profil : la seule source de vérité des CV et des lettres.

Tout ce qui sort dans un CV vient d'ici. Les générateurs choisissent, réordonnent
et raccourcissent, mais n'ajoutent rien.
"""

from __future__ import annotations

import json
import re
from zlib import crc32

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from . import config
from .competences import PAR_NOM, etendre, reconnaitre, sans_accents
from .modeles import Reglage

NIVEAUX = {3: "En entreprise", 2: "En projet", 1: "Notions"}
FORCE = {3: 1.0, 2: 0.8, 1: 0.4}  # part des points obtenue dans le score


class Modele(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Texte(Modele):
    fr: str = ""
    en: str = ""

    def dans(self, langue: str) -> str:
        return (self.en or self.fr) if langue == "en" else (self.fr or self.en)


class Identite(Modele):
    prenom: str = ""
    nom: str = ""
    telephone: str = ""
    email: str = ""
    linkedin: str = ""
    github: str = ""
    site: str = ""
    ville: str = ""
    permis: str = ""


class Accroche(Modele):
    id: str
    familles: list[str] = []
    titre: Texte = Texte()
    texte: Texte = Texte()


class Groupe(Modele):
    cle: str
    libelle: Texte


class Competence(Modele):
    nom: str
    nom_en: str = ""
    groupe: str = "outils"
    niveau: int = Field(2, ge=1, le=3)
    cles: list[str] | None = None  # noms du référentiel ; déduits du libellé si absent

    def libelle(self, langue: str) -> str:
        return self.nom_en if langue == "en" and self.nom_en else self.nom

    def references(self) -> list[str]:
        return [c for c in self.cles if c in PAR_NOM] if self.cles is not None else reconnaitre(self.nom)


class Point(Modele):
    id: str = ""
    fr: str = ""
    en: str = ""
    tags: list[str] = []

    def dans(self, langue: str) -> str:
        return (self.en or self.fr) if langue == "en" else (self.fr or self.en)


class Experience(Modele):
    id: str
    poste: Texte
    entreprise: str = ""
    lieu: str = ""
    debut: str = ""  # AAAA-MM
    fin: str = ""  # vide = en cours
    optionnel: bool = False
    points: list[Point] = []


class Projet(Modele):
    id: str
    nom: Texte
    contexte: Texte = Texte()
    stack: str = ""
    lien: str = ""
    familles: list[str] = []
    actif: bool = True
    points: list[Point] = []


class Formation(Modele):
    id: str
    diplome: Texte
    etablissement: str = ""
    lieu: str = ""
    debut: str = ""
    fin: str = ""
    optionnel: bool = False


class Certification(Modele):
    id: str = ""
    nom: str
    organisme: str = ""
    date: str = ""  # AAAA ou AAAA-MM ; pour une certification en cours, la date visée
    lien: str = ""
    en_cours: bool = False  # préparée mais pas encore obtenue : le CV le dit


class Langue(Modele):
    nom: Texte
    niveau: Texte


class Reponse(Modele):
    id: str
    question: str
    reponse: str = ""


class Profil(Modele):
    identite: Identite = Identite()
    situation: Texte = Texte()  # la suite de « Je suis… », dans les lettres et les e-mails
    accroches: list[Accroche] = []
    groupes: list[Groupe] = []
    competences: list[Competence] = []
    experiences: list[Experience] = []
    projets: list[Projet] = []
    formations: list[Formation] = []
    certifications: list[Certification] = []
    langues: list[Langue] = []
    interets: Texte = Texte()
    motivation: Texte = Texte()  # une ou deux phrases à toi, reprises dans les lettres
    reponses: list[Reponse] = []

    # -------------------------------------------------------------- lectures

    def niveaux(self) -> dict[str, float]:
        """Compétences du référentiel couvertes par le profil -> force entre 0 et 1."""
        directes: dict[str, float] = {}
        for c in self.competences:
            for ref in c.references():
                directes[ref] = max(directes.get(ref, 0), FORCE[c.niveau])
        for lot in (self.experiences, self.projets):
            force = FORCE[3] if lot is self.experiences else FORCE[2]
            for element in lot:
                for p in element.points:
                    for tag in p.tags:
                        if tag in PAR_NOM:
                            directes[tag] = max(directes.get(tag, 0), force)
        for c in self.certifications:
            for ref in [] if c.en_cours else reconnaitre(f"{c.organisme} {c.nom}"):
                directes[ref] = max(directes.get(ref, 0), FORCE[2])
        anglais = next((x for x in self.langues if x.nom.fr.lower().startswith("anglais")), None)
        if anglais:
            bon = re.search(r"b2|c1|c2|bilingue|courant|natif|maternelle", anglais.niveau.fr, re.I)
            directes["Anglais"] = 0.8 if bon else 0.4
        return etendre(directes)

    def corpus(self) -> str:
        """Tout le texte du profil : sert à vérifier qu'un texte généré n'invente rien."""
        return json.dumps(self.model_dump(), ensure_ascii=False)

    def accroche(self, famille: str | None) -> Accroche | None:
        for a in self.accroches:
            if famille in a.familles:
                return a
        return self.accroches[0] if self.accroches else None

    def en_poste(self) -> Experience | None:
        return next((e for e in self.experiences if not e.fin), None)

    def dire_situation(self, langue: str) -> str:
        """« data analyst en alternance chez X… » : écrit par toi, sinon déduit de ton poste actuel."""
        if self.situation.dans(langue).strip():
            return self.situation.dans(langue).strip().rstrip(".")
        xp = self.en_poste()
        if not xp:
            return ""
        poste = xp.poste.dans(langue).split(",")[0].strip()
        if langue == "en":
            return f"{'an' if poste[:1].lower() in set('aeiou') else 'a'} {poste}{f' at {xp.entreprise}' if xp.entreprise else ''}"
        return " ".join(m if m.isupper() else m.lower() for m in poste.split()) + (f" chez {xp.entreprise}" if xp.entreprise else "")

    def reponse(self, ident: str) -> str:
        """Réponse type du profil, par exemple ta disponibilité."""
        return next((r.reponse.strip() for r in self.reponses if r.id == ident), "")

    def nom_complet(self) -> str:
        return f"{self.identite.prenom} {self.identite.nom}".strip()

    def manques(self) -> list[dict[str, str]]:
        """Ce qui reste à compléter pour que les CV soient au point."""
        sortie = []
        for champ, texte in (("telephone", "ton téléphone"), ("email", "ton e-mail"), ("linkedin", "ton profil LinkedIn")):
            if not getattr(self.identite, champ):
                sortie.append({"section": "identite", "texte": f"Il manque {texte}."})
        if not self.situation.fr.strip():
            sortie.append({"section": "identite", "texte": "Il manque ta situation en une phrase, pour les lettres et les e-mails."})
        for r in self.reponses:
            if not r.reponse.strip():
                sortie.append({"section": "reponses", "texte": f"« {r.question} » n'a pas encore de réponse."})
        for e in self.experiences:
            if not e.points:
                sortie.append({"section": "experiences", "texte": f"{e.entreprise} : aucune réalisation décrite."})
        return sortie


# --------------------------------------------------------------- stockage


def exemple() -> Profil:
    """La personne fictive livrée avec le code."""
    return Profil.model_validate_json((config.SEED / "profil.exemple.json").read_text(encoding="utf-8"))


def par_defaut() -> Profil:
    """Ton profil de départ. Sans lui (code copié depuis GitHub, par exemple), une personne fictive prend sa place."""
    fichier = config.SEED / "profil.json"
    return Profil.model_validate_json(fichier.read_text(encoding="utf-8")) if fichier.exists() else exemple()


def est_exemple(p: Profil) -> bool:
    """Vrai tant que la personne fictive n'est pas remplacée."""
    return p.identite.email.endswith("@example.com")


def vierge() -> Profil:
    """Un profil à remplir : les rubriques de l'exemple, sans rien de sa personne fictive."""
    p = exemple()
    return Profil(groupes=p.groupes, accroches=[a.model_copy(update={"texte": Texte()}) for a in p.accroches],
                  reponses=[Reponse(id=r.id, question=r.question) for r in p.reponses])


def lire(s: Session) -> Profil:
    ligne = s.get(Reglage, "profil")
    return Profil.model_validate(ligne.valeur) if ligne else par_defaut()


def ecrire(s: Session, profil: Profil) -> Profil:
    for groupe, prefixe in ((profil.experiences, "xp"), (profil.projets, "pr")):
        for element in groupe:  # chaque réalisation garde un identifiant stable
            vus: set[str] = set()
            for i, p in enumerate(element.points):
                if not p.id or p.id in vus:
                    p.id = f"{prefixe}_{element.id}_{i}_{crc32(p.fr.encode()) % 99991}"
                vus.add(p.id)
    for i, c in enumerate(profil.certifications):
        c.id = c.id or f"certif_{i}_{crc32(c.nom.encode()) % 99991}"
    ligne = s.get(Reglage, "profil")
    if ligne:
        ligne.valeur = profil.model_dump()
    else:
        s.add(Reglage(cle="profil", valeur=profil.model_dump()))
    s.flush()
    return profil


def cle(texte: str) -> str:
    """Forme simplifiée pour comparer deux libellés."""
    return re.sub(r"[^a-z0-9+#]+", " ", sans_accents(texte).lower()).strip()


def cle_entreprise(nom: str) -> str:
    """« Groupe SII SAS » et « SII » désignent la même entreprise."""
    return re.sub(r"\b(sas|sa|sarl|group|groupe|france|inc|ltd|gmbh)\b", "", cle(nom)).strip() or cle(nom)
