"""Application web locale : sécurité, routes et interface."""

from __future__ import annotations

import logging
import mimetypes
import threading
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import collecte, config, db, systeme, taches
from .api import (
    candidatures,
    cibles,
    courriels,
    documents,
    entrainement,
    offres,
    pilotage,
    plan,
    questionnaire,
    reglages,
    vitrine,
)
from .courriel.boite import ErreurBoite
from .cv.latex import ErreurLatex
from .ia import IndisponibleIA
from .sources.base import ErreurSource

log = logging.getLogger("tremplin")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; media-src blob:; connect-src 'self'; "
       "frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")
EN_TETES = [(b"content-security-policy", CSP.encode()), (b"x-content-type-options", b"nosniff"), (b"referrer-policy", b"no-referrer"),
            (b"cross-origin-resource-policy", b"same-origin"), (b"x-frame-options", b"SAMEORIGIN")]
HOTES = {"localhost", "127.0.0.1"}

# Windows lit ces types dans son registre, où un autre logiciel a pu les changer : le navigateur refuserait alors l'interface.
for _type, _fin in (("text/html", ".html"), ("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"), ("font/woff2", ".woff2")):
    mimetypes.add_type(_type, _fin)


class Securite:
    """L'application n'écoute que sur cet ordinateur, mais un site ouvert dans le navigateur pourrait
    essayer de lui parler. On vérifie donc l'hôte (contre le DNS rebinding) et l'origine, et
    toute écriture exige un en-tête qu'un autre site ne peut pas ajouter."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        entetes = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        refus = self._refus(scope["method"], scope["path"], entetes)
        if refus:
            return await JSONResponse({"erreur": refus}, 403)(scope, receive, send)

        async def envoyer(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), *EN_TETES]}
            await send(message)

        return await self.app(scope, receive, envoyer)

    @staticmethod
    def _refus(methode: str, chemin: str, entetes: dict[str, str]) -> str | None:
        hote = entetes.get("host", "")
        if hote.rsplit(":", 1)[0] not in HOTES:
            return "Hôte refusé."
        origine = entetes.get("origin")
        if origine and origine != "null" and urlparse(origine).netloc != hote:
            return "Origine refusée."
        if chemin.startswith("/api/") and entetes.get("sec-fetch-site") == "cross-site":
            return "Origine refusée."
        if methode not in ("GET", "HEAD") and (origine == "null" or entetes.get("x-tremplin") != "1"):
            return "Requête refusée."
        return None


def _journal() -> None:
    fichier = RotatingFileHandler(config.JOURNAUX / "tremplin.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fichier.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s : %(message)s"))
    racine = logging.getLogger("tremplin")
    racine.setLevel(logging.INFO)
    if not racine.handlers:
        racine.addHandler(fichier)


def _relire() -> None:
    try:
        if n := collecte.reanalyser():
            log.info("%s offres relues avec les nouvelles règles.", n)
    except Exception:  # les offres restent lisibles avec les anciennes règles
        log.exception("Relecture des offres")


@asynccontextmanager
async def cycle(_: FastAPI):
    config.preparer_dossiers()
    _journal()
    db.creer_tables()
    threading.Thread(target=_relire, name="relecture", daemon=True).start()
    taches.demarrer()
    log.info("Démarré sur http://localhost:%s", config.PORT)
    yield
    taches.arreter()


app = FastAPI(title="Tremplin", docs_url=None, redoc_url=None, openapi_url=None, lifespan=cycle)
app.add_middleware(Securite)
for module in (offres.routeur, candidatures.routeur, candidatures.agenda, cibles.routeur, documents.routeur, courriels.routeur, pilotage.routeur, plan.routeur, entrainement.routeur, questionnaire.routeur, reglages.routeur, vitrine.routeur):
    app.include_router(module, prefix="/api")


# ------------------------------------------------------ erreurs lisibles


@app.exception_handler(HTTPException)
async def _http(_: Request, e: HTTPException) -> JSONResponse:
    return JSONResponse({"erreur": e.detail}, e.status_code)


@app.exception_handler(ErreurSource)
@app.exception_handler(ErreurBoite)
@app.exception_handler(IndisponibleIA)
async def _metier(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"erreur": str(e)}, 409)


@app.exception_handler(ErreurLatex)
async def _latex(_: Request, e: ErreurLatex) -> JSONResponse:
    return JSONResponse({"erreur": str(e), "ligne": e.ligne, "journal": e.journal[-3000:]}, 422)


@app.exception_handler(RequestValidationError)
async def _validation(_: Request, e: RequestValidationError) -> JSONResponse:
    champs = ", ".join(str(x["loc"][-1]) for x in e.errors()[:4])
    return JSONResponse({"erreur": f"Valeur manquante ou invalide : {champs}."}, 422)


@app.exception_handler(PermissionError)
async def _occupe(_: Request, e: PermissionError) -> JSONResponse:
    """Windows interdit de remplacer un fichier ouvert ailleurs, un PDF dans un lecteur par exemple."""
    log.warning("Fichier inaccessible : %s", e)
    return JSONResponse({"erreur": "Un fichier est ouvert dans un autre logiciel. Ferme-le, puis réessaie."}, 409)


@app.exception_handler(Exception)
async def _imprevu(_: Request, e: Exception) -> JSONResponse:
    log.error("Erreur imprévue", exc_info=e)
    return JSONResponse({"erreur": "Erreur inattendue. Le détail est dans donnees/journaux/tremplin.log."}, 500)


# --------------------------------------------------------------- interface


class Figes(StaticFiles):
    """Le nom de ces fichiers change à chaque construction : le navigateur peut les garder pour toujours."""

    def file_response(self, *args, **kwargs):
        reponse = super().file_response(*args, **kwargs)
        reponse.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return reponse


app.mount("/assets", Figes(directory=config.FRONT / "assets", check_dir=False), name="assets")


@app.get("/api/{reste:path}", include_in_schema=False)
def api_inconnue(reste: str) -> None:
    raise HTTPException(404, "Adresse inconnue.")


@app.get("/{chemin:path}", include_in_schema=False)
def interface(chemin: str):
    """Fichiers de l'interface ; toute autre adresse renvoie la page unique, qui affiche le bon écran."""
    fichier = (config.FRONT / chemin).resolve()
    if chemin and fichier.is_relative_to(config.FRONT.resolve()) and fichier.is_file():
        return FileResponse(fichier)
    accueil = config.FRONT / "index.html"
    if not accueil.exists():
        return HTMLResponse(f"<p>L'interface n'est pas construite. Ferme Tremplin, puis rouvre-le avec <code>{systeme.TEXTES['lanceur']}</code>.</p>", 503)
    return FileResponse(accueil, headers={"Cache-Control": "no-cache"})
