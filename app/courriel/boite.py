"""Accès à la boîte mail : lecture en IMAP (sans rien marquer comme lu) et envoi en SMTP."""

from __future__ import annotations

import email
import email.policy
import imaplib
import re
import smtplib
import ssl
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import formataddr, getaddresses, make_msgid, parsedate_to_datetime

import nh3
from bs4 import BeautifulSoup

from .. import coffre
from ..config import maintenant

imaplib._MAXLINE = 10_000_000  # certaines boîtes renvoient des lignes très longues
TAILLE_MAX = 300_000


class ErreurBoite(Exception):
    """Message lisible par l'utilisateur."""


@dataclass
class Message:
    uid: int
    message_id: str
    de_nom: str
    de_adresse: str
    a_adresse: str
    sujet: str
    quand: datetime
    references: list[str] = field(default_factory=list)
    masse: bool = False  # lettre d'information, envoi en nombre
    corps: str = ""
    site: str | None = None  # site d'emploi qui écrit, voir alertes.py
    page: str = ""  # sa version HTML : c'est elle qui porte les liens


def _mot_de_passe() -> str:
    mdp = coffre.lire("courriel_mdp")
    if not mdp:
        raise ErreurBoite("Mot de passe d'application manquant. Ajoute-le dans Réglages.")
    return mdp.replace("\u00a0", " ").strip()


def _local(hote: str) -> bool:
    return hote in ("127.0.0.1", "localhost")


def _expliquer(e: Exception, regl: dict) -> str:
    t = str(e).lower()
    if any(m in t for m in ("application-specific", "authenticationfailed", "invalid credentials", "auth", "login failed", "username and password not accepted")):
        if "gmail" in regl["imap_hote"]:
            return "Gmail refuse la connexion. Il faut un mot de passe d'application à 16 lettres, pas ton mot de passe habituel."
        return "Adresse ou mot de passe refusé par la messagerie."
    if isinstance(e, TimeoutError) or "timed out" in t:
        return "La messagerie ne répond pas."
    if any(m in t for m in ("nodename", "name or service", "getaddrinfo", "refused", "unreachable")):
        return "Serveur de messagerie introuvable. Vérifie l'adresse du serveur et ta connexion."
    return f"Erreur de messagerie : {str(e)[:160]}"


# ----------------------------------------------------------------- lecture


@contextmanager
def _imap(regl: dict) -> Iterator[imaplib.IMAP4]:
    c = None
    try:
        if regl["securite"] == "aucune":
            if not _local(regl["imap_hote"]):
                raise ErreurBoite("Une connexion non chiffrée n'est permise que sur cet ordinateur.")
            c = imaplib.IMAP4(regl["imap_hote"], regl["imap_port"], timeout=20)
        else:
            c = imaplib.IMAP4_SSL(regl["imap_hote"], regl["imap_port"], ssl_context=ssl.create_default_context(), timeout=30)
        c.login(regl["adresse"], _mot_de_passe())
    except (ErreurBoite, imaplib.IMAP4.error, OSError) as e:
        if c is not None:
            c.shutdown()
        raise e if isinstance(e, ErreurBoite) else ErreurBoite(_expliquer(e, regl)) from e
    try:
        yield c
    except (imaplib.IMAP4.error, OSError) as e:
        raise ErreurBoite(_expliquer(e, regl)) from e
    finally:
        try:
            c.logout()
        except (imaplib.IMAP4.error, OSError):
            pass


def _identifiants(entete: str | None) -> list[str]:
    return re.findall(r"<[^<>\s]+>", entete or "")


def _entetes(uid: int, brut: bytes) -> Message:
    m = email.message_from_bytes(brut, policy=email.policy.default)

    def lire(nom: str) -> str:
        try:
            return str(m[nom] or "")
        except Exception:  # en-tête mal formé : on l'ignore plutôt que de perdre le message
            return ""

    nom, adresse = next(iter(getaddresses([lire("From")])), ("", ""))
    try:
        d = parsedate_to_datetime(lire("Date"))
        quand = d.astimezone(UTC).replace(tzinfo=None, microsecond=0) if d.tzinfo else d
    except (TypeError, ValueError, IndexError):
        quand = maintenant()
    return Message(
        uid=uid, message_id=next(iter(_identifiants(lire("Message-ID"))), f"<uid-{uid}-{int(quand.timestamp())}@sans-id>"),
        de_nom=nom.strip(), de_adresse=adresse.strip(), a_adresse=lire("To")[:300], sujet=re.sub(r"\s+", " ", lire("Subject")).strip(),
        quand=min(quand, maintenant()), references=_identifiants(lire("In-Reply-To") + " " + lire("References")),
        masse=bool(lire("List-Unsubscribe") or lire("List-Id")) or lire("Precedence").lower() in ("bulk", "list"),
    )


def parties(brut: bytes) -> tuple[str, str]:
    """Texte et HTML d'un message, pièces jointes exclues."""
    m = email.message_from_bytes(brut, policy=email.policy.default)
    texte, page = "", ""
    for partie in m.walk():
        if partie.get_content_maintype() != "text" or partie.get_content_disposition() == "attachment":
            continue
        try:
            contenu = partie.get_content()
        except (LookupError, ValueError, KeyError):
            contenu = (partie.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if partie.get_content_subtype() == "plain":
            texte += contenu
        elif partie.get_content_subtype() == "html":
            page += contenu
    return texte, page


def corps_texte(brut: bytes) -> str:
    """Texte d'un message : partie texte si elle existe, sinon HTML nettoyé."""
    texte, page = parties(brut)
    if len(texte.strip()) < 30 and page:
        soupe = BeautifulSoup(nh3.clean(page, tags={"p", "br", "div", "li", "tr", "td", "h1", "h2", "h3"}, attributes={}), "html.parser")
        for br in soupe.find_all("br"):
            br.replace_with("\n")
        for bloc in soupe.find_all(["p", "div", "li", "tr", "h1", "h2", "h3"]):
            bloc.append("\n")
        texte = soupe.get_text()
    texte = re.sub(r"[ \t\u00a0\u200b\u200c\ufeff]+", " ", texte.replace("\r", ""))
    return re.sub(r"\n\s*\n\s*(?:\n\s*)+", "\n\n", texte).strip()[:20_000]


_CHAMPS = "BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES LIST-UNSUBSCRIBE LIST-ID PRECEDENCE)]"


def _paires(reponse: list) -> Iterator[tuple[int, bytes]]:
    for x in reponse or []:
        if isinstance(x, tuple) and len(x) >= 2:
            m = re.search(rb"UID (\d+)", x[0])
            if m:
                yield int(m.group(1)), x[1]


def relever(regl: dict, etat: dict, garder) -> tuple[list[Message], dict]:
    """Nouveaux messages depuis le dernier passage.

    `garder(message)` décide, sur les en-têtes seuls, s'il faut télécharger le corps.
    La boîte est ouverte en lecture seule : rien n'est modifié ni marqué comme lu.
    """
    with _imap(regl) as c:
        ok, _ = c.select(f'"{regl["dossier"]}"', readonly=True)
        if ok != "OK":
            raise ErreurBoite(f"Dossier « {regl['dossier']} » introuvable dans la boîte.")
        validite = (c.response("UIDVALIDITY")[1] or [b"0"])[0]
        validite = (validite or b"0").decode()
        dernier = int(etat.get("dernier_uid", 0)) if etat.get("uidvalidity") == validite else 0
        if dernier:
            ok, rep = c.uid("SEARCH", None, "UID", f"{dernier + 1}:*")
        else:
            depuis = datetime.now(UTC) - timedelta(days=int(regl["historique_jours"]))
            mois = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[depuis.month - 1]
            ok, rep = c.uid("SEARCH", None, "SINCE", f"{depuis.day:02d}-{mois}-{depuis.year}")
        uids = sorted(u for u in map(int, (rep[0] or b"").split()) if u > dernier) if ok == "OK" else []
        uids = uids[-3000:]
        gardes: list[Message] = []
        for i in range(0, len(uids), 200):
            lot = ",".join(map(str, uids[i:i + 200]))
            ok, rep = c.uid("FETCH", lot, f"(UID {_CHAMPS})")
            gardes += [m for m in (_entetes(uid, brut) for uid, brut in _paires(rep)) if garder(m)]
        for m in gardes[-600:]:
            ok, rep = c.uid("FETCH", str(m.uid), f"(UID BODY.PEEK[]<0.{TAILLE_MAX}>)")
            for _, brut in _paires(rep):
                m.corps = corps_texte(brut)
                if m.site:
                    m.page = parties(brut)[1]
        return gardes, {"uidvalidity": validite, "dernier_uid": max(uids, default=dernier)}


# ------------------------------------------------------------------- envoi


@contextmanager
def _smtp(regl: dict) -> Iterator[smtplib.SMTP]:
    c = None
    try:
        if regl["securite"] == "aucune":
            if not _local(regl["smtp_hote"]):
                raise ErreurBoite("Une connexion non chiffrée n'est permise que sur cet ordinateur.")
            c = smtplib.SMTP(regl["smtp_hote"], regl["smtp_port"], timeout=20)
        elif int(regl["smtp_port"]) == 465:
            c = smtplib.SMTP_SSL(regl["smtp_hote"], regl["smtp_port"], context=ssl.create_default_context(), timeout=30)
        else:
            c = smtplib.SMTP(regl["smtp_hote"], regl["smtp_port"], timeout=30)
            c.starttls(context=ssl.create_default_context())
        c.login(regl["adresse"], _mot_de_passe())
    except (ErreurBoite, smtplib.SMTPException, OSError) as e:
        if c is not None:
            c.close()
        raise e if isinstance(e, ErreurBoite) else ErreurBoite(_expliquer(e, regl)) from e
    try:
        yield c
    finally:
        try:
            c.quit()
        except (smtplib.SMTPException, OSError):
            pass


def envoyer(regl: dict, a: str, sujet: str, corps: str, pieces: list[tuple[str, bytes]] | None = None, repond_a: str | None = None) -> str:
    """Envoie un e-mail et renvoie son Message-ID, qui servira à reconnaître la réponse."""
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", a.strip()):
        raise ErreurBoite("Adresse du destinataire invalide.")
    if "\n" in sujet or "\r" in sujet:
        raise ErreurBoite("L'objet doit tenir sur une ligne.")
    m = EmailMessage()
    m["From"] = formataddr((regl.get("nom") or "", regl["adresse"]))
    m["To"] = a.strip()
    m["Subject"] = sujet
    m["Date"] = email.utils.localtime()
    m["Message-ID"] = make_msgid(domain=regl["adresse"].rsplit("@", 1)[-1] or "tremplin.local")
    if repond_a:
        m["In-Reply-To"] = m["References"] = repond_a
    m.set_content(corps)
    for nom, contenu in pieces or []:
        m.add_attachment(contenu, maintype="application", subtype="pdf", filename=nom)
    with _smtp(regl) as c:
        try:
            c.send_message(m)
        except (smtplib.SMTPException, OSError) as e:
            raise ErreurBoite(f"L'e-mail n'est pas parti : {str(e)[:160]}") from e
    return str(m["Message-ID"])


def tester(regl: dict) -> dict[str, str | None]:
    """Vérifie lecture et envoi, sans rien envoyer."""
    sortie: dict[str, str | None] = {"lecture": None, "envoi": None}
    try:
        with _imap(regl) as c:
            c.select(f'"{regl["dossier"]}"', readonly=True)
    except ErreurBoite as e:
        sortie["lecture"] = str(e)
    try:
        with _smtp(regl):
            pass
    except ErreurBoite as e:
        sortie["envoi"] = str(e)
    return sortie
