"""Censo Agropecuário 2017 – estabelecimentos por tipologia (agricultura familiar), SIDRA 6778.

Fotografia censitária mantida separada da produção anual e do crédito.
"""
from __future__ import annotations

from .. import sidra
from ..contexto import Contexto
from ..saida import codificar, escrever_json
from ..validacao import Validacao, quase_igual


def _url(c: dict, nivel: tuple[str, str]) -> str:
    tip = ",".join(str(v) for v in c["tipologia"].values())
    partes = [("t", str(c["tabela"])), nivel, ("v", str(c["variavel"])), ("p", c["periodo"]),
              (f"c{c['classificacao_tipologia']}", tip)]
    partes += [(k, str(v)) for k, v in c["outras_classificacoes"].items()]
    return sidra.montar_url(c["endpoint_base"], partes)


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["censo"]
    uf = ctx.cfg["projeto"]["uf_codigo"]
    url_m = _url(c, ("n6", f"in n3 {uf}"))
    url_e = _url(c, ("n3", uf))
    lm = sidra.parsear(ctx.http.get_json(url_m), prefixo_territorio="Município", prefixo_categoria="Tipologia")
    le = sidra.parsear(ctx.http.get_json(url_e), prefixo_territorio="Unidade da Federação", prefixo_categoria="Tipologia")
    cat_para_nome = {str(v): k for k, v in c["tipologia"].items()}
    con = ctx.con
    con.execute("CREATE OR REPLACE TABLE censo (cd VARCHAR, cat VARCHAR, valor DOUBLE, situacao VARCHAR, unidade VARCHAR)")
    con.executemany(
        "INSERT INTO censo VALUES (?,?,?,?,?)",
        [(l.territorio, cat_para_nome.get(l.categoria, l.categoria), l.valor, l.situacao, l.unidade) for l in lm],
    )
    val = Validacao("censo")
    dup = con.execute("SELECT count(*) FROM (SELECT cd, cat FROM censo GROUP BY 1,2 HAVING count(*)>1)").fetchone()[0]
    val.checar("sem duplicatas (município × tipologia)", dup == 0, f"{dup} chaves duplicadas")
    n_mun = con.execute("SELECT count(DISTINCT cd) FROM censo").fetchone()[0]
    fora = [r[0] for r in con.execute("SELECT DISTINCT cd FROM censo").fetchall() if r[0] not in ctx.municipios]
    val.checar("cobertura municipal", n_mun == len(ctx.municipios) and not fora, f"{n_mun} municípios; fora do cadastro: {fora[:3]}")
    unidades = {r[0] for r in con.execute("SELECT DISTINCT unidade FROM censo").fetchall()}
    val.checar("unidade", unidades == {"Unidades"}, f"{unidades}")
    cats = {r[0] for r in con.execute("SELECT DISTINCT cat FROM censo").fetchall()}
    val.checar("tipologias completas", cats == set(c["tipologia"]), f"{sorted(cats)}")
    val.exigir()

    # Regras de totalização (somente quando todos os termos são numéricos)
    piv = con.execute("""
        PIVOT (SELECT cd, cat, CASE WHEN situacao IN ('ok','zero') THEN valor END AS v FROM censo)
        ON cat USING first(v) GROUP BY cd ORDER BY cd
    """).fetchall()
    cols = [d[0] for d in con.description]
    erros_fam, erros_sub = [], []
    for row in piv:
        r = dict(zip(cols, row))
        if None not in (r["total"], r["familiar"], r["nao_familiar"]) and not quase_igual(r["total"], r["familiar"] + r["nao_familiar"], 0, 0.5):
            erros_fam.append(r["cd"])
        if None not in (r["familiar"], r["pronaf_b"], r["pronaf_v"], r["nao_pronafiano"]) and not quase_igual(
            r["familiar"], r["pronaf_b"] + r["pronaf_v"] + r["nao_pronafiano"], 0, 0.5):
            erros_sub.append(r["cd"])
    val.checar("total = familiar + não familiar", not erros_fam, f"divergências: {erros_fam[:5]}")
    val.checar("familiar = Pronaf B + Pronaf V + não pronafiano", not erros_sub, f"divergências: {erros_sub[:5]}")
    estado = {cat_para_nome.get(l.categoria): (l.valor, l.situacao) for l in le}
    soma_total = con.execute("SELECT sum(valor), count(*) FILTER (WHERE situacao NOT IN ('ok','zero')) FROM censo WHERE cat='total'").fetchone()
    if soma_total[1] == 0 and estado.get("total", (None,))[0] is not None:
        val.checar("soma municipal = total estadual", quase_igual(soma_total[0], estado["total"][0], 0, 0.5),
                   f"municípios {soma_total[0]:.0f} × estado {estado['total'][0]:.0f}")
    val.exigir()

    m: dict[str, dict] = {}
    for cd, cat, valor, situacao, _ in con.execute("SELECT * FROM censo ORDER BY cd, cat").fetchall():
        m.setdefault(cd, {})[cat] = codificar(valor, situacao, 0)
    saida = {
        "periodo": c["periodo"],
        "unidade": "estabelecimentos agropecuários",
        "tabela": c["tabela"],
        "m": m,
        "pi": {k: codificar(v[0], v[1], 0) for k, v in sorted(estado.items()) if k},
    }
    h = escrever_json(ctx.caminho("censo", f"{c['periodo']}.json"), saida)
    return {
        "competencia": f"Censo Agropecuário {c['periodo']} (referência 1/10/2016 a 30/9/2017)",
        "linhas": len(lm),
        "validacao": val.resumo(),
        "arquivos": {f"censo/{c['periodo']}.json": h},
        "metodo": f"API SIDRA: GET {url_m} e {url_e}",
    }
