#!/bin/bash
# Prépare Tremplin sur ce Mac. Tout reste dans ce dossier : rien n'est installé dans le système.
set -euo pipefail
cd "$(dirname "$0")"

VERSION="0.17.0"
MOTEUR="outils/tectonic"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "Tremplin ne fonctionne que sur Mac pour l'instant." >&2
  exit 1
fi

# L'interface est à construire si elle manque, ou si son code a changé depuis (après un « git pull »).
INTERFACE_PRETE=""
if [ -f frontend/dist/index.html ] && [ -z "$(find frontend/src frontend/public frontend/index.html frontend/package-lock.json -type f ! -name .DS_Store -newer frontend/dist/index.html -print -quit)" ]; then
  INTERFACE_PRETE=1
fi

# Dit tout de suite ce qui manque, avant les téléchargements.
MANQUE=""
command -v uv >/dev/null 2>&1 || MANQUE=" uv"
[ -n "$INTERFACE_PRETE" ] || command -v npm >/dev/null 2>&1 || MANQUE="$MANQUE node"
if [ -n "$MANQUE" ]; then
  echo "Il manque de quoi installer Tremplin. Lance d'abord : brew install$MANQUE" >&2
  exit 1
fi

echo "1/4  Environnement Python"
uv sync --quiet

echo "2/4  Moteur LaTeX (Tectonic $VERSION)"
if [ -x "$MOTEUR" ] && "$MOTEUR" --version 2>/dev/null | grep -qi "tectonic"; then
  echo "     déjà présent"
else
  case "$(uname -m)" in
    arm64)  CIBLE="aarch64-apple-darwin"; EMPREINTE="a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667" ;;
    x86_64) CIBLE="x86_64-apple-darwin";  EMPREINTE="7c90ef5b6ddb1eb1937e4337add5237b79338e4b9676459fa91187d24d6cdf80" ;;
    *) echo "     Processeur non pris en charge : $(uname -m)" >&2; exit 1 ;;
  esac
  ARCHIVE="tectonic-$VERSION-$CIBLE.tar.gz"
  TRAVAIL="$(mktemp -d)"
  trap 'rm -rf "$TRAVAIL"' EXIT
  curl -fsSL --proto '=https' -o "$TRAVAIL/$ARCHIVE" \
    "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40$VERSION/$ARCHIVE"
  if ! echo "$EMPREINTE  $TRAVAIL/$ARCHIVE" | shasum -a 256 -c - >/dev/null; then
    echo "     L'empreinte du fichier ne correspond pas : installation arrêtée." >&2
    exit 1
  fi
  mkdir "$TRAVAIL/extrait"
  tar -xzf "$TRAVAIL/$ARCHIVE" -C "$TRAVAIL/extrait"
  mkdir -p outils
  mv "$TRAVAIL/extrait/tectonic" "$MOTEUR"
  chmod +x "$MOTEUR"
  echo "     installé dans outils/"
fi

echo "3/4  Polices et extensions LaTeX"
if [ -d outils/cache-latex/formats ]; then
  echo "     déjà présentes"
else
  echo "     téléchargement, environ deux minutes, une seule fois"
  uv run --quiet python -m app --preparer-latex || echo "     Pas de connexion ? Le premier PDF s'en chargera, il sera juste plus long."
fi

echo "4/4  Interface web"
if [ -n "$INTERFACE_PRETE" ]; then
  echo "     déjà construite"
else
  (cd frontend && npm ci --no-fund --no-audit --silent && npm run build --silent -- --logLevel warn)
  echo "     construite"
fi

echo
echo "C'est prêt. Pour ouvrir Tremplin : double-clique sur Tremplin.command"
