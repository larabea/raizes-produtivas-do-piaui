"""Orquestração da atualização.

Uso:
    python -m pipeline.run                     # coleta tudo em data/staging (partindo de public/data)
    python -m pipeline.run --modulos pam sicor # apenas alguns módulos
    python -m pipeline.run --simular-falha sicor   # testa a preservação da última versão válida

Fluxo:
 1. Copia a última versão publicada (public/data) para o diretório de preparação.
 2. Executa cada módulo em uma cópia isolada; se o lote passar na validação, substitui
    os arquivos do módulo; se falhar, mantém os arquivos anteriores e registra a falha.
 3. Recalcula destaques e grava o manifesto.
 4. A promoção para public/data é feita por `python -m pipeline.promover` somente depois
    que o build do site também passar (ver .github/workflows/atualizar-dados.yml).

Códigos de saída: 0 = todos os módulos ok; 3 = falha parcial (preparação válida com os
dados anteriores dos módulos que falharam); 4 = nenhum dado válido disponível.
"""
from __future__ import annotations

import argparse
import logging
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

from . import __version__, destaques
from .config import RAIZ, carregar_config
from .contexto import Contexto
from .http import ClienteHttp, FonteIndisponivel
from .modulos import censo, ipca, localidades, malhas, pam, sicor, territorios
from .saida import escrever_json, ler_json

log = logging.getLogger("pipeline")

# nome -> (módulo, pastas que ele controla, dependências, descrição)
MODULOS = {
    "localidades": (localidades, ["geo/municipios.json"], [], "Municípios (IBGE Localidades)"),
    "territorios": (territorios, ["geo/territorios.json"], [], "Territórios de Desenvolvimento"),
    "malhas": (malhas, ["geo/municipios-pi.geojson"], ["localidades"], "Malha municipal (IBGE Malhas)"),
    "ipca": (ipca, ["ipca"], [], "IPCA (IBGE SIDRA 1737)"),
    "censo": (censo, ["censo"], ["localidades"], "Censo Agropecuário 2017 – agricultura familiar (SIDRA 6778)"),
    "pam": (pam, ["pam"], ["localidades"], "Produção Agrícola Municipal (SIDRA 5457)"),
    "sicor": (sicor, ["credito", "meta/conversao_municipios_sicor.csv"], ["localidades"], "Pronaf – BCB/SICOR"),
}
FONTES_URL = {
    "localidades": "https://servicodados.ibge.gov.br/api/docs/localidades",
    "territorios": "https://www.pi.gov.br",
    "malhas": "https://servicodados.ibge.gov.br/api/docs/malhas?versao=3",
    "ipca": "https://sidra.ibge.gov.br/tabela/1737",
    "censo": "https://sidra.ibge.gov.br/tabela/6778",
    "pam": "https://sidra.ibge.gov.br/tabela/5457",
    "sicor": "https://dadosabertos.bcb.gov.br/dataset/matrizdadoscreditorural",
}
COMO_HABILITAR = (
    "Execute o workflow 'Atualizar dados' (aba Actions do repositório) ou rode localmente "
    "`python -m pipeline.run` seguido de `python -m pipeline.promover`. Não há credencial a configurar: "
    "todas as fontes deste módulo são públicas e sem autenticação."
)


class ClienteFalho:
    """Simula indisponibilidade da fonte (usado em --simular-falha)."""

    def get_json(self, url: str, usar_cache: bool = True):
        raise FonteIndisponivel(f"falha simulada: {url}")


def _base_falha(ant: dict, nome: str, desc: str) -> dict:
    """Mantém a última versão válida do módulo; sem ela, declara indisponibilidade explícita."""
    if ant.get("status") == "disponivel":
        return ant
    return {
        "status": "indisponivel", "descricao": desc, "fonte_url": FONTES_URL[nome],
        "motivo": "A coleta ainda não foi concluída com sucesso; não há versão válida publicada.",
        "como_habilitar": COMO_HABILITAR,
    }


def _copiar(origem: Path, destino: Path, rel: str) -> None:
    o, d = origem / rel, destino / rel
    if d.is_dir():
        shutil.rmtree(d)
    elif d.exists():
        d.unlink()
    if o.is_dir():
        shutil.copytree(o, d)
    elif o.exists():
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(o, d)


def executar(saida: Path, publicado: Path, selecionados: list[str], simular_falha: set[str], usar_cache: bool,
             cfg: dict | None = None, http=None, agora=None, fixture: bool = False) -> int:
    cfg = cfg or carregar_config()
    if http is None:
        http = ClienteHttp(cfg["http"], cfg["projeto"]["user_agent"], RAIZ / "data" / "cache" if usar_cache else None)
    if saida.exists():
        shutil.rmtree(saida)
    if publicado.exists():
        shutil.copytree(publicado, saida)
    saida.mkdir(parents=True, exist_ok=True)
    manifesto = ler_json(saida / "meta" / "manifest.json", {}) or {}
    mods_ant = manifesto.get("modulos", {})
    ctx = Contexto(cfg=cfg, http=http, dir_saida=saida)
    if agora is not None:
        ctx.agora = agora
    # municípios conhecidos da última versão válida (para módulos dependentes)
    ctx.municipios = {m["cd"]: m["nm"] for m in ler_json(saida / "geo" / "municipios.json", [])}
    resultados: dict[str, dict] = {}
    falhas: list[str] = []

    for nome, (mod, pastas, deps, desc) in MODULOS.items():
        ant = mods_ant.get(nome, {})
        if nome not in selecionados:
            resultados[nome] = ant or {"status": "pendente", "descricao": desc}
            continue
        if any(d in falhas and not ctx.municipios for d in deps):
            falhas.append(nome)
            resultados[nome] = {**_base_falha(ant, nome, desc),
                                "ultima_tentativa": {"em": ctx.agora_iso, "ok": False, "erro": "dependência indisponível"}}
            continue
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for p in pastas:                       # parte da versão anterior (partições incrementais)
                _copiar(saida, tmp_dir, p)
            ctx_mod = Contexto(cfg=cfg, http=ClienteFalho() if nome in simular_falha or "todos" in simular_falha else http,
                               dir_saida=tmp_dir, agora=ctx.agora, con=ctx.con, municipios=ctx.municipios)
            try:
                log.info("=== módulo %s ===", nome)
                info = mod.executar(ctx_mod)
                for p in pastas:
                    _copiar(tmp_dir, saida, p)
                if nome == "localidades":
                    ctx.municipios = ctx_mod.municipios
                status = info.pop("status", "disponivel")
                hashes_ant = ant.get("arquivos", {})
                alterado = info.get("arquivos") != hashes_ant
                resultados[nome] = {
                    "status": status, "descricao": desc, "fonte_url": FONTES_URL[nome],
                    **info,
                    "coletado_em": ctx.agora_iso,
                    "dados_alterados_em": ctx.agora_iso if alterado else ant.get("dados_alterados_em", ctx.agora_iso),
                    "ultima_tentativa": {"em": ctx.agora_iso, "ok": True},
                }
            except Exception as e:  # preserva a última versão válida do módulo
                log.error("módulo %s falhou: %s", nome, e)
                log.debug(traceback.format_exc())
                falhas.append(nome)
                erro = str(e)[:400]
                resultados[nome] = {**_base_falha(ant, nome, desc), "ultima_tentativa": {"em": ctx.agora_iso, "ok": False, "erro": erro}}

    ctx.dir_saida = saida
    h_dest = destaques.gravar(ctx)
    sucesso = [r.get("coletado_em") for r in resultados.values() if r.get("status") == "disponivel" and r.get("coletado_em")]
    manifesto = {
        "projeto": "Raízes Produtivas do Piauí",
        "versao_pipeline": __version__,
        "fixture": fixture,
        "gerado_em": ctx.agora_iso,
        "ultima_coleta_bem_sucedida": max(sucesso) if sucesso else None,
        "modulos": resultados,
        "destaques_sha256": h_dest,
    }
    escrever_json(saida / "meta" / "manifest.json", manifesto)
    disponiveis = [n for n, r in resultados.items() if r.get("status") == "disponivel"]
    log.info("Módulos disponíveis: %s | falhas nesta execução: %s", disponiveis, falhas)
    if not disponiveis:
        return 4
    return 3 if falhas else 0


def estado_inicial(saida: Path) -> None:
    """Grava um manifesto sem dados, com todos os módulos pendentes da primeira coleta."""
    from .modulos.territorios import COMO_HABILITAR as TD_COMO, MOTIVO_PADRAO as TD_MOTIVO
    mods = {}
    for nome, (_, _, _, desc) in MODULOS.items():
        mods[nome] = {
            "status": "indisponivel", "descricao": desc, "fonte_url": FONTES_URL[nome],
            "motivo": TD_MOTIVO if nome == "territorios" else (
                "Aguardando a primeira coleta: o pacote foi gerado em um ambiente sem acesso às APIs "
                "oficiais, por isso nenhum dado foi incluído."),
            "como_habilitar": TD_COMO if nome == "territorios" else COMO_HABILITAR,
        }
    escrever_json(saida / "meta" / "manifest.json", {
        "projeto": "Raízes Produtivas do Piauí", "versao_pipeline": __version__, "fixture": False,
        "gerado_em": None, "ultima_coleta_bem_sucedida": None, "modulos": mods,
    })
    escrever_json(saida / "meta" / "destaques.json", {"destaques": []})
    escrever_json(saida / "geo" / "territorios.json", {"disponivel": False, "motivo": TD_MOTIVO, "como_habilitar": TD_COMO})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default=str(RAIZ / "data" / "staging"))
    ap.add_argument("--publicado", default=str(RAIZ / "public" / "data"))
    ap.add_argument("--modulos", nargs="*", default=list(MODULOS))
    ap.add_argument("--simular-falha", nargs="*", default=[], help="módulos (ou 'todos') cuja fonte será simulada como fora do ar")
    ap.add_argument("--sem-cache", action="store_true")
    ap.add_argument("--estado-inicial", action="store_true", help="grava em --publicado um manifesto vazio (sem dados)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if a.estado_inicial:
        estado_inicial(Path(a.publicado))
        return 0
    desconhecidos = set(a.modulos) - set(MODULOS)
    if desconhecidos:
        ap.error(f"módulos desconhecidos: {desconhecidos}")
    return executar(Path(a.saida), Path(a.publicado), a.modulos, set(a.simular_falha), not a.sem_cache)


if __name__ == "__main__":
    sys.exit(main())
