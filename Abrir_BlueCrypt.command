#!/bin/zsh
# Abrir desde Finder después de seguir la instalación del README.
set -eu
cd -- "${0:A:h}"
if [[ ! -x .venv/bin/python ]]; then
    print -r -- 'Primero instala BlueCrypt desde esta carpeta:'
    print -r -- 'python3.12 -m venv .venv'
    print -r -- 'source .venv/bin/activate'
    print -r -- 'python -m pip install -r requirements-gui.txt'
    read -r '?Pulsa Enter para cerrar. '
    exit 1
fi
exec .venv/bin/python -m bluecrypt --gui "$@"
