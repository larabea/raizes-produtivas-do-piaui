"""Gravação determinística de arquivos publicáveis (mesma entrada → mesmos bytes)."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

SUPRIMIDO_JSON = "X"


def arredondar(v: float | None, casas: int = 3) -> float | int | None:
    if v is None:
        return None
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    r = round(float(v), casas)
    return int(r) if r == int(r) else r


def codificar(valor: float | None, situacao: str, casas: int = 3) -> Any:
    """Codificação única usada no navegador: número (inclusive 0), null = indisponível,
    "X" = suprimido pela fonte."""
    if situacao == "suprimido":
        return SUPRIMIDO_JSON
    if situacao == "indisponivel" or valor is None:
        return None
    return arredondar(valor, casas)


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def escrever_json(caminho: Path, obj: Any) -> str:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    texto = dumps(obj)
    caminho.write_text(texto, encoding="utf-8")
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def ler_json(caminho: Path, padrao: Any = None) -> Any:
    if not caminho.exists():
        return padrao
    return json.loads(caminho.read_text(encoding="utf-8"))


def hash_arquivo(caminho: Path) -> str:
    return hashlib.sha256(caminho.read_bytes()).hexdigest()
