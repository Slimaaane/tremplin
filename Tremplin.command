#!/bin/bash
# Double-clique sur ce fichier pour ouvrir Tremplin.
# Au premier lancement, il installe ce qu'il faut, seulement dans ce dossier. Après un « git pull », il reconstruit l'interface.
cd "$(dirname "$0")" || exit 1
export PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

if [ ! -x .venv/bin/python ] || [ ! -x outils/tectonic ] || [ ! -f frontend/dist/index.html ] ||
   [ -n "$(find frontend/src frontend/public frontend/index.html frontend/package-lock.json -type f ! -name .DS_Store -newer frontend/dist/index.html -print -quit)" ]; then
  if ! ./installer.sh; then
    echo
    read -n 1 -s -r -p "L'installation n'est pas allée au bout. Appuie sur une touche pour fermer."
    exit 1
  fi
fi
exec uv run python -m app
