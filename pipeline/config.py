"""Leitura da configuração versionada (config/fontes.toml)."""
from __future__ import annotations

import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARQUIVO_CONFIG = RAIZ / "config" / "fontes.toml"


def carregar_config(caminho: Path | None = None) -> dict:
    with open(caminho or ARQUIVO_CONFIG, "rb") as f:
        return tomllib.load(f)
