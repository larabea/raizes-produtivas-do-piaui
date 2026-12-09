"""Compila os sites usados nos testes de interface, no subcaminho do GitHub Pages.

    python tests/e2e/preparar.py

Gera tests/_saida/www-fixture/raizes-produtivas-do-piaui/ (dados fictícios) e
tests/_saida/www-vazio/raizes-produtivas-do-piaui/ (dados de public/data).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SAIDA = RAIZ / "tests" / "_saida"
REPO = "raizes-produtivas-do-piaui"
sys.path.insert(0, str(RAIZ / "tests"))


def compilar(destino: Path, dados: Path | None) -> None:
    env = dict(os.environ, BASE_PATH=f"/{REPO}/", SITE_URL="https://exemplo.github.io")
    if dados:
        env["DADOS_DIR"] = str(dados)
    alvo = destino / REPO
    if destino.exists():
        shutil.rmtree(destino)
    npx = "npx.cmd" if os.name == "nt" else "npx"
    subprocess.run([npx, "astro", "build", "--outDir", str(alvo)], cwd=RAIZ, env=env, check=True)
    if dados:
        shutil.rmtree(alvo / "data", ignore_errors=True)
        shutil.copytree(dados, alvo / "data")


def main() -> None:
    from gerar_fixture import gerar
    dados = SAIDA / "dados-fixture"
    if dados.exists():
        shutil.rmtree(dados)
    gerar(dados)
    compilar(SAIDA / "www-fixture", dados)
    compilar(SAIDA / "www-vazio", None)
    print("Sites de teste prontos em", SAIDA)


if __name__ == "__main__":
    main()
