#!/bin/zsh
# Doble clic en Finder para abrir la app. Cierra la ventana de Terminal para apagarla.
cd "$(dirname "$0")" || exit 1
PYTHONDONTWRITEBYTECODE=1 python3 app.py
