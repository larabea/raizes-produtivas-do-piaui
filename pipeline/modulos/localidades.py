"""Municípios do Piauí pela API de Localidades do IBGE (chave canônica: código de 7 dígitos)."""
from __future__ import annotations

from ..contexto import Contexto
from ..saida import escrever_json
from ..validacao import Validacao


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["localidades"]
    uf = ctx.cfg["projeto"]["uf_codigo"]
    esperado = ctx.cfg["projeto"]["municipios_esperados"]
    dados = ctx.http.get_json(c["endpoint"])
    val = Validacao("localidades")
    val.checar("formato", isinstance(dados, list), f"tipo {type(dados).__name__}")
    val.exigir()
    municipios = {str(d["id"]): str(d["nome"]) for d in dados}
    codigos = [str(d["id"]) for d in dados]
    val.checar("cobertura", len(municipios) == esperado, f"{len(municipios)} municípios (esperado {esperado})")
    val.checar("sem duplicatas", len(codigos) == len(set(codigos)), f"{len(codigos)} registros")
    invalidos = [k for k in municipios if not (len(k) == 7 and k.isdigit() and k.startswith(uf))]
    val.checar("chave de 7 dígitos da UF", not invalidos, f"inválidos: {invalidos[:5]}")
    val.checar("nomes preenchidos", all(v.strip() for v in municipios.values()), "")
    val.exigir()
    ctx.municipios = dict(sorted(municipios.items()))
    lista = [{"cd": k, "nm": v} for k, v in ctx.municipios.items()]
    h = escrever_json(ctx.caminho("geo", "municipios.json"), lista)
    return {
        "competencia": "vigente na data da coleta",
        "linhas": len(lista),
        "validacao": val.resumo(),
        "arquivos": {"geo/municipios.json": h},
        "metodo": f"API REST JSON: GET {c['endpoint']}",
    }
