"""Boîte mail factice : un petit serveur IMAP en mémoire et un SMTP qui garde les messages reçus."""

from __future__ import annotations

import re
import socket
import socketserver
import threading
from email import message_from_bytes
from email.message import EmailMessage

from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult

UTILISATEUR, MDP = "candidat@example.test", "motdepassefactice"


class _Session(socketserver.StreamRequestHandler):
    def _dire(self, texte: str) -> None:
        self.wfile.write(texte.encode() + b"\r\n")

    def handle(self) -> None:
        self._dire("* OK pret")
        while ligne := self.rfile.readline():
            etiquette, _, reste = ligne.decode().strip().partition(" ")
            commande = reste.upper()
            self.server.commandes.append(reste)
            if commande.startswith("CAPABILITY"):
                self._dire("* CAPABILITY IMAP4rev1")
            elif commande.startswith("LOGIN"):
                if MDP not in reste:
                    self._dire(f"{etiquette} NO [AUTHENTICATIONFAILED] Invalid credentials")
                    continue
            elif commande.startswith(("EXAMINE", "SELECT")):
                self._dire(f"* {len(self.server.messages)} EXISTS")
                self._dire(f"* OK [UIDVALIDITY {self.server.validite}] ok")
            elif commande.startswith("UID SEARCH"):
                m = re.search(r"UID (\d+):\*", commande)
                debut = int(m.group(1)) if m else 1
                uids = [u for u in sorted(self.server.messages) if u >= debut] or ([max(self.server.messages)] if m and self.server.messages else [])
                self._dire("* SEARCH " + " ".join(map(str, uids)))
            elif commande.startswith("UID FETCH"):
                for u in map(int, commande.split()[2].split(",")):
                    brut = self.server.messages[u]
                    if "HEADER.FIELDS" in commande:
                        brut = brut.split(b"\n\n", 1)[0].replace(b"\r", b"") + b"\n\n"
                    self.wfile.write(f"* {u} FETCH (UID {u} BODY[] {{{len(brut)}}}\r\n".encode() + brut + b")\r\n")
            elif commande.startswith("LOGOUT"):
                self._dire("* BYE")
                self._dire(f"{etiquette} OK")
                return
            self._dire(f"{etiquette} OK fait")


class FauxImap(socketserver.ThreadingTCPServer):
    allow_reuse_address, daemon_threads = True, True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Session)
        self.messages: dict[int, bytes] = {}
        self.commandes: list[str] = []
        self.validite = 7
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def port(self) -> int:
        return self.server_address[1]

    def deposer(self, de: str, sujet: str, corps: str, date: str, reponse_a: str | None = None, **entetes: str) -> None:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"], m["Date"] = de, UTILISATEUR, sujet, date
        uid = len(self.messages) + 1
        m["Message-ID"] = f"<recu-{uid}@example.test>"
        if reponse_a:
            m["In-Reply-To"] = reponse_a
        for nom, valeur in entetes.items():
            m[nom.replace("_", "-")] = valeur
        m.set_content(corps)
        self.messages[uid] = m.as_bytes()


class FauxSmtp:
    def __init__(self):
        self.recus: list = []

        class Accueil:
            async def handle_DATA(_, serveur, session, enveloppe):  # noqa: N805
                self.recus.append(message_from_bytes(enveloppe.content))
                return "250 OK"

        def verifier(serveur, session, enveloppe, mecanisme, donnees):
            return AuthResult(success=donnees.password == MDP.encode(), handled=False)  # refus : le serveur répond 535

        with socket.socket() as libre:  # aiosmtpd ne sait pas choisir un port libre
            libre.bind(("127.0.0.1", 0))
            self.port = libre.getsockname()[1]
        self._c = Controller(Accueil(), hostname="127.0.0.1", port=self.port, authenticator=verifier, auth_required=True, auth_require_tls=False)
        self._c.start()

    def fermer(self) -> None:
        self._c.stop()
