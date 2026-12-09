"""IPCA (número-índice, dez/1993 = 100), SIDRA 1737, variável 2266, para valores reais.

Deflator: fator(t) = I(mês-base) / I(t), em que o mês-base é o último mês publicado.
Para dados anuais (PAM) usa-se a média aritmética dos 12 índices mensais do ano.
"""
from __future__ import annotations

from collections import defaultdict

from .. import sidra
from ..contexto import Contexto
from ..saida import arredondar, escrever_json
from ..validacao import Validacao

ANO_MINIMO = 2009


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["ipca"]
    url = sidra.montar_url(
        c["endpoint_base"],
        [("t", str(c["tabela"])), ("n1", "all"), ("v", str(c["variavel"])), ("p", "all")],
    )
    linhas = sidra.parsear(ctx.http.get_json(url), prefixo_territorio="Brasil")
    val = Validacao("ipca")
    serie = {}
    for l in linhas:
        if l.valor is None or len(l.periodo) != 6:
            continue
        ano = int(l.periodo[:4])
        if ano >= ANO_MINIMO:
            serie[f"{l.periodo[:4]}-{l.periodo[4:]}"] = l.valor
    meses = sorted(serie)
    val.checar("série não vazia", len(meses) > 12, f"{len(meses)} meses")
    val.exigir()
    # continuidade mensal
    lacunas = []
    for a, b in zip(meses, meses[1:]):
        ya, ma = map(int, a.split("-"))
        esperado = f"{ya + (ma == 12)}-{(ma % 12) + 1:02d}"
        if b != esperado:
            lacunas.append(f"{a}->{b}")
    val.checar("meses contínuos", not lacunas, f"lacunas: {lacunas[:3]}")
    val.checar("índices positivos", all(v > 0 for v in serie.values()), "")
    val.exigir()
    base = meses[-1]
    ib = serie[base]
    por_ano = defaultdict(list)
    for m in meses:
        por_ano[m[:4]].append(serie[m])
    saida = {
        "mes_base": base,
        "indice_base": ib,
        "unidade": "número-índice (dez/1993 = 100)",
        "indice": {m: serie[m] for m in meses},
        "fator_mensal": {m: arredondar(ib / serie[m], 6) for m in meses},
        "fator_anual_media": {a: arredondar(ib / (sum(v) / 12), 6) for a, v in sorted(por_ano.items()) if len(v) == 12},
    }
    h = escrever_json(ctx.caminho("ipca", "ipca.json"), saida)
    return {
        "competencia": base,
        "linhas": len(meses),
        "validacao": val.resumo(),
        "arquivos": {"ipca/ipca.json": h},
        "metodo": f"API SIDRA: GET {url}",
    }
