"""Gera um conjunto de dados FICTÍCIO para os testes de interface (nunca publicado).

    python tests/gerar_fixture.py <diretório de saída>
"""
from __future__ import annotations

import copy
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

from fonte_falsa import FonteFalsa  # noqa: E402
from pipeline import run  # noqa: E402
from pipeline.config import carregar_config  # noqa: E402


def gerar(destino: Path) -> int:
    cfg = copy.deepcopy(carregar_config())
    vazio = destino.parent / (destino.name + "-vazio")
    vazio.mkdir(parents=True, exist_ok=True)
    return run.executar(destino, vazio, list(run.MODULOS), set(), False, cfg=cfg, http=FonteFalsa(),
                        agora=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc), fixture=True)


if __name__ == "__main__":
    sys.exit(gerar(Path(sys.argv[1])))
