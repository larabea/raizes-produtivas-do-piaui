"""Territórios de Desenvolvimento (TD) do Piauí.

A composição municipal oficial é estabelecida em legislação estadual e não é publicada
como API. O projeto só habilita o filtro territorial quando existe a tabela versionada
config/territorios_desenvolvimento.csv acompanhada de config/territorios_desenvolvimento.meta.toml
com referência legal, data, URL da fonte oficial e registro de verificação. Sem isso,
o recorte territorial fica desabilitado no site com justificativa.
"""
from __future__ import annotations

import csv
import tomllib

from ..config import RAIZ
from ..contexto import Contexto, normalizar_nome
from ..saida import escrever_json
from ..validacao import Validacao

MOTIVO_PADRAO = (
    "A composição municipal dos Territórios de Desenvolvimento ainda não foi verificada "
    "na fonte oficial do Estado do Piauí. O filtro territorial permanece desabilitado e "
    "o painel mostra apenas o recorte municipal e o total do estado."
)
COMO_HABILITAR = (
    "Preencha config/territorios_desenvolvimento.csv (colunas codigo_ibge;municipio;territorio_codigo;"
    "territorio_nome) a partir do texto legal vigente publicado pelo Estado do Piauí e crie "
    "config/territorios_desenvolvimento.meta.toml com referencia_legal, data_referencia, url_fonte, "
    "verificado_por e data_verificacao. Depois execute o workflow 'Atualizar dados'."
)


def executar(ctx: Contexto) -> dict:
    arq = RAIZ / ctx.cfg["territorios"]["arquivo"]
    meta_arq = arq.with_suffix(".meta.toml")
    destino = ctx.caminho("geo", "territorios.json")
    if not arq.exists() or not meta_arq.exists():
        h = escrever_json(destino, {"disponivel": False, "motivo": MOTIVO_PADRAO, "como_habilitar": COMO_HABILITAR})
        return {
            "status": "indisponivel",
            "motivo": MOTIVO_PADRAO,
            "como_habilitar": COMO_HABILITAR,
            "arquivos": {"geo/territorios.json": h},
            "linhas": 0,
            "validacao": {"ok": True, "verificacoes": []},
        }
    if not ctx.municipios:
        raise RuntimeError("Lista de municípios indisponível para validar os territórios")
    meta = tomllib.loads(meta_arq.read_text(encoding="utf-8"))
    with open(arq, encoding="utf-8") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    val = Validacao("territorios")
    for campo in ("referencia_legal", "data_referencia", "url_fonte", "verificado_por", "data_verificacao"):
        val.checar(f"metadado {campo}", bool(str(meta.get(campo, "")).strip()), "")
    codigos = [r["codigo_ibge"].strip() for r in linhas]
    val.checar("sem duplicatas", len(codigos) == len(set(codigos)), f"{len(codigos)} linhas")
    val.checar("cobertura 224", set(codigos) == set(ctx.municipios), f"{len(set(codigos) & set(ctx.municipios))} reconhecidos")
    nomes_div = [
        r["codigo_ibge"] for r in linhas
        if r["codigo_ibge"] in ctx.municipios
        and normalizar_nome(r["municipio"]) != normalizar_nome(ctx.municipios[r["codigo_ibge"]])
    ]
    val.checar("nome confere com o IBGE", not nomes_div, f"divergentes: {nomes_div[:5]}")
    val.checar("território preenchido", all(r["territorio_codigo"].strip() and r["territorio_nome"].strip() for r in linhas), "")
    val.exigir()
    territorios = sorted({(r["territorio_codigo"].strip(), r["territorio_nome"].strip()) for r in linhas})
    saida = {
        "disponivel": True,
        "referencia_legal": meta["referencia_legal"],
        "data_referencia": str(meta["data_referencia"]),
        "url_fonte": meta["url_fonte"],
        "verificado_por": meta["verificado_por"],
        "data_verificacao": str(meta["data_verificacao"]),
        "territorios": [{"cod": c, "nm": n} for c, n in territorios],
        "municipio_td": {r["codigo_ibge"].strip(): r["territorio_codigo"].strip() for r in sorted(linhas, key=lambda r: r["codigo_ibge"])},
    }
    h = escrever_json(destino, saida)
    return {
        "competencia": f"{meta['referencia_legal']} ({meta['data_referencia']})",
        "linhas": len(linhas),
        "validacao": val.resumo(),
        "arquivos": {"geo/territorios.json": h},
        "metodo": f"Tabela versionada {ctx.cfg['territorios']['arquivo']} conferida com {meta['url_fonte']}",
    }
