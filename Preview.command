#!/bin/zsh
cd "${0:A:h}" || exit 1
exec .venv312/bin/python kishin-ai/offline.py
