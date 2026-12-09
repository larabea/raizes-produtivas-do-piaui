"""Promove o diretório de preparação para public/data de forma atômica.

    python -m pipeline.promover [--de data/staging] [--para public/data]

Antes de trocar, verifica o manifesto e a integridade (SHA-256) de todos os arquivos
listados. Se algo não conferir, nada é alterado e a versão pública anterior é mantida.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from .config import RAIZ
from .saida import hash_arquivo, ler_json


def verificar(diretorio: Path, permitir_fixture: bool = False) -> list[str]:
    erros = []
    man = ler_json(diretorio / "meta" / "manifest.json")
    if not man:
        return ["manifesto ausente"]
    if man.get("fixture") and not permitir_fixture:
        erros.append("manifesto marcado como fixture de teste – não pode ser publicado")
    for nome, mod in man.get("modulos", {}).items():
        if mod.get("status") == "disponivel":
            v = mod.get("validacao", {})
            if not v.get("ok", False):
                erros.append(f"{nome}: validação reprovada")
        for rel, h in (mod.get("arquivos") or {}).items():
            p = diretorio / rel
            if not p.exists():
                erros.append(f"{nome}: arquivo ausente {rel}")
            elif hash_arquivo(p) != h:
                erros.append(f"{nome}: hash divergente {rel}")
    return erros


def promover(de: Path, para: Path, permitir_fixture: bool = False) -> None:
    erros = verificar(de, permitir_fixture)
    if erros:
        raise SystemExit("Promoção cancelada; versão pública preservada:\n - " + "\n - ".join(erros))
    novo = para.with_name(para.name + ".novo")
    antigo = para.with_name(para.name + ".anterior")
    for p in (novo, antigo):
        if p.exists():
            shutil.rmtree(p)
    shutil.copytree(de, novo)
    if para.exists():
        para.rename(antigo)
    novo.rename(para)
    if antigo.exists():
        shutil.rmtree(antigo)
    print(f"Publicado: {de} -> {para}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--de", default=str(RAIZ / "data" / "staging"))
    ap.add_argument("--para", default=str(RAIZ / "public" / "data"))
    ap.add_argument("--apenas-verificar", action="store_true")
    a = ap.parse_args(argv)
    if a.apenas_verificar:
        erros = verificar(Path(a.de))
        print("OK" if not erros else "\n".join(erros))
        return 0 if not erros else 1
    promover(Path(a.de), Path(a.para))
    return 0


if __name__ == "__main__":
    sys.exit(main())
