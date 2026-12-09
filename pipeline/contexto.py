"""Objeto compartilhado entre os módulos de coleta."""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .http import ClienteHttp


def normalizar_nome(nome: str) -> str:
    s = unicodedata.normalize("NFKD", nome or "").encode("ascii", "ignore").decode()
    s = s.upper().replace("'", "").replace("’", "").replace("-", " ")
    return " ".join(s.split())


@dataclass
class Contexto:
    cfg: dict
    http: ClienteHttp
    dir_saida: Path          # diretório em preparação (staging)
    agora: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(microsecond=0))
    con: duckdb.DuckDBPyConnection = field(default_factory=lambda: duckdb.connect(":memory:"))
    municipios: dict[str, str] = field(default_factory=dict)  # código IBGE 7 dígitos -> nome

    @property
    def agora_iso(self) -> str:
        return self.agora.isoformat().replace("+00:00", "Z")

    def caminho(self, *partes: str) -> Path:
        return self.dir_saida.joinpath(*partes)
