"""Registro de verificações de qualidade de cada lote."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

log = logging.getLogger("pipeline.validacao")


class LoteInvalido(RuntimeError):
    def __init__(self, modulo: str, falhas: list[dict]):
        detalhes = "; ".join(f"{f['nome']}: {f['detalhe']}" for f in falhas)
        super().__init__(f"Lote '{modulo}' reprovado na validação: {detalhes}")
        self.modulo = modulo
        self.falhas = falhas


@dataclass
class Validacao:
    modulo: str
    verificacoes: list[dict] = field(default_factory=list)

    def checar(self, nome: str, ok: bool, detalhe: str = "") -> bool:
        self.verificacoes.append({"nome": nome, "ok": bool(ok), "detalhe": detalhe})
        (log.info if ok else log.error)("[%s] %s: %s %s", self.modulo, nome, "OK" if ok else "FALHOU", detalhe)
        return bool(ok)

    @property
    def ok(self) -> bool:
        return all(v["ok"] for v in self.verificacoes)

    def exigir(self) -> None:
        falhas = [v for v in self.verificacoes if not v["ok"]]
        if falhas:
            raise LoteInvalido(self.modulo, falhas)

    def resumo(self) -> dict:
        return {"ok": self.ok, "verificacoes": self.verificacoes}


def quase_igual(a: float, b: float, rel: float = 0.001, abs_: float = 1.0) -> bool:
    return abs(a - b) <= max(abs_, rel * max(abs(a), abs(b)))
