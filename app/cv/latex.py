"""LaTeX : échappement, rendu des gabarits, compilation avec Tectonic, aperçu et mesure de la page."""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import jinja2
import pypdfium2 as pdfium

from .. import config, systeme

GABARITS = {
    "classique": "Classique, nom centré et rubriques soulignées",
    "moderne": "Moderne, dates en marge",
    "sobre": "Sobre, noir et blanc, sans icône",
}
# Le strict nécessaire arrive au moteur, jamais une clé. Les six derniers servent à Windows, qui en a besoin pour le réseau et les fichiers.
ENVIRONNEMENT = ("PATH", "HOME", "SystemRoot", "TEMP", "TMP", "USERPROFILE", "APPDATA", "LOCALAPPDATA")
_compilations = threading.Semaphore(2)
_pdfium = threading.Lock()  # PDFium ne supporte pas les appels simultanés


class ErreurLatex(Exception):
    def __init__(self, message: str, journal: str = "", ligne: int | None = None):
        super().__init__(message)
        self.journal, self.ligne = journal, ligne


class Latex(str):
    """Texte déjà en LaTeX, à ne pas échapper."""


# -------------------------------------------------------------- échappement

_SPECIAUX = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%",
    "_": r"\_", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}",
    "|": r"\textbar{}", '"': "''", "→": r"$\rightarrow$", "≥": r"$\geq$", "≤": r"$\leq$", "×": r"$\times$",
    "\u00a0": "~", "\u202f": "~", "\u2011": "-", "\u200b": "", "\u2028": " ", "\t": " ",
}


def _caractere(c: str) -> str:
    if c in _SPECIAUX:
        return _SPECIAUX[c]
    code = ord(c)
    # La police couvre le latin et la ponctuation ; le reste (emojis...) donnerait des carrés vides.
    if code < 0x250 or 0x2010 <= code <= 0x203A or c in "€™\n":
        return "" if unicodedata.category(c) == "Cc" and c != "\n" else c
    return ""


def echapper(texte: object, langue: str = "fr") -> str:
    """Rend un texte sans danger pour LaTeX et pose les espaces insécables du français."""
    if isinstance(texte, Latex):
        return str(texte)
    t = unicodedata.normalize("NFC", str(texte if texte is not None else ""))
    if langue == "fr":
        t = re.sub(r" ([:;!?»%€])", "\u00a0\\1", t).replace("« ", "«\u00a0")
        t = re.sub(r"(?<=\d) (?=\d{3}\b)", "\u00a0", t)
    return "".join(map(_caractere, t))


# -------------------------------------------------------------------- rendu


def _environnement() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(Path(__file__).parent / "gabarits"),
        block_start_string="((*", block_end_string="*))", variable_start_string="(((", variable_end_string=")))",
        comment_start_string="((=", comment_end_string="=))", trim_blocks=True, lstrip_blocks=True,
        keep_trailing_newline=True, undefined=jinja2.StrictUndefined,
        finalize=lambda v: echapper(v),
    )
    env.filters["brut"] = Latex
    env.filters["lien"] = lambda u: Latex(re.sub(r"[^\w:/.?=&@+~#%-]", "", u).replace("%", r"\%").replace("#", r"\#"))
    return env


_env = _environnement()


def rendre(gabarit: str, **contexte) -> str:
    source = _env.get_template(f"{gabarit}.tex.j2").render(**contexte)
    return re.sub(r"\n{3,}", "\n\n", source)


def nuance(hexa: str, part: float) -> str:
    """Éclaircit une couleur (part = 0 : inchangée, 1 : blanc)."""
    r, v, b = (int(hexa.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(c + (255 - c) * part):02X}" for c in (r, v, b))


# -------------------------------------------------------------- compilation


@dataclass
class Resultat:
    pdf: bytes
    pages: int
    utilise: float  # hauteur occupée au total, en points
    maximum: float  # hauteur d'une page
    journal: str

    @property
    def libre(self) -> float:
        """Place restante sur la première page (négatif si ça déborde)."""
        return self.maximum - self.utilise


def moteur() -> str | None:
    local = config.OUTILS / ("tectonic.exe" if systeme.WINDOWS else "tectonic")
    return str(local) if local.exists() else shutil.which("tectonic")


def compiler(source: str) -> Resultat:
    binaire = moteur()
    if not binaire:
        raise ErreurLatex(f"Le moteur LaTeX est absent. Ferme Tremplin, puis rouvre-le avec {systeme.TEXTES['lanceur']} : il l'installe tout seul.")
    env = {k: os.environ[k] for k in ENVIRONNEMENT if k in os.environ} | {"TECTONIC_UNTRUSTED_MODE": "1"}
    if binaire.startswith(str(config.OUTILS)):
        env["TECTONIC_CACHE_DIR"] = str(config.OUTILS / "cache-latex")
    with _compilations, tempfile.TemporaryDirectory(prefix="tremplin-", ignore_cleanup_errors=True) as dossier:
        d = Path(dossier)
        (d / "doc.tex").write_text(source, encoding="utf-8")
        commande = [binaire, "-X", "compile", "doc.tex", "--outdir", ".", "--untrusted", "--keep-logs", "--reruns", "0"]
        try:
            p = subprocess.run(commande, cwd=d, env=env, capture_output=True, encoding="utf-8", errors="replace", timeout=240, creationflags=systeme.SANS_FENETRE)
        except subprocess.TimeoutExpired as e:
            raise ErreurLatex("La compilation dure trop longtemps (4 min). Vérifie ta connexion : le premier CV télécharge les paquets LaTeX.") from e
        journal = (d / "doc.log").read_text(encoding="utf-8", errors="replace") if (d / "doc.log").exists() else ""
        if p.returncode != 0 or not (d / "doc.pdf").exists():
            message, ligne = _lire_erreur(p.stderr, journal)
            raise ErreurLatex(message, (p.stderr + "\n" + journal)[-6000:], ligne)
        pdf = (d / "doc.pdf").read_bytes()
    m = re.search(r"TREMPLIN pages=(\d+) utilise=([\d.]+)pt\s+max=([\d.]+)pt", journal)
    with _pdfium:
        doc = pdfium.PdfDocument(pdf)
        pages = len(doc)
        doc.close()
    if m:
        maximum = min(float(m.group(3)), 1200)
        utilise = (int(m.group(1)) - 1) * maximum + float(m.group(2))
    else:
        utilise, maximum = 0.0, 0.0
    return Resultat(pdf, pages, utilise, maximum, journal)


# Les fautes les plus fréquentes quand on retouche le source à la main.
_ERREURS = (
    (r"Undefined control sequence", "commande inconnue"),
    (r"Missing \$ inserted", "caractère réservé (_ ou ^) à écrire avec une barre oblique inverse devant : \\_"),
    (r"Misplaced alignment tab character", "« & » s'écrit \\&"),
    (r"macro parameter character", "« # » s'écrit \\#"),
    (r"Too many \}'s|Extra \}", "une accolade fermante en trop"),
    (r"File ended while scanning|Runaway argument|Missing \} inserted|Paragraph ended before", "une accolade n'est pas refermée"),
    (r"\\begin\{(.+?)\} on input line (\d+) ended by \\end\{(.+?)\}", "\\begin{{{0}}} (ligne {1}) est fermé par \\end{{{2}}}"),
    (r"Environment (.+?) undefined", "l'environnement « {0} » n'existe pas"),
    (r"File [`'](.+?)' not found", "le paquet ou le fichier « {0} » est introuvable"),
    (r"Something's wrong--perhaps a missing \\item", "il manque un \\item dans une liste"),
    (r"There's no line here to end", "un \\\\ ne suit aucune ligne"),
)


def _en_francais(message: str, journal: str) -> str:
    for motif, traduction in _ERREURS:
        if m := re.search(motif, message):
            if traduction == "commande inconnue" and (c := re.search(r"^l\.\d+ .*?(\\[A-Za-z@]+)\s*$", journal, re.M)):
                return f"la commande {c.group(1)} n'existe pas"
            return traduction.format(*m.groups()) if m.groups() else traduction
    return message


def _lire_erreur(sortie: str, journal: str) -> tuple[str, int | None]:
    m = re.search(r"error: doc\.tex:(\d+): (.+)", sortie)
    if m:
        return f"Erreur LaTeX ligne {m.group(1)} : {_en_francais(m.group(2).strip(), journal)}", int(m.group(1))
    m = re.search(r"^! (.+)$", journal, re.M)
    ligne = re.search(r"^l\.(\d+)", journal, re.M)
    if m:
        n = int(ligne.group(1)) if ligne else None
        return f"Erreur LaTeX{f' ligne {n}' if n else ''} : {_en_francais(m.group(1), journal)}", n
    if re.search(r"(?:network|dns|connect|download|resolve)", sortie, re.I):
        return "Le moteur LaTeX n'a pas pu télécharger un paquet. Vérifie ta connexion.", None
    return "La compilation a échoué. Le journal donne le détail.", None


# ------------------------------------------------------------ lecture du PDF


def texte(pdf: bytes) -> str:
    """Texte tel qu'un logiciel de tri le verra."""
    with _pdfium:
        doc = pdfium.PdfDocument(pdf)
        try:
            return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc))).replace("\r\n", "\n")
        finally:
            doc.close()


def apercu(pdf: bytes, page: int = 0, largeur: int = 1000) -> bytes:
    with _pdfium:
        doc = pdfium.PdfDocument(pdf)
        try:
            p = doc[min(max(page, 0), len(doc) - 1)]
            image = p.render(scale=largeur / p.get_width()).to_pil().convert("RGB")
        finally:
            doc.close()
    tampon = io.BytesIO()
    image.save(tampon, "PNG", optimize=True)
    return tampon.getvalue()
