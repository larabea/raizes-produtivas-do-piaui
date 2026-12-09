"""Produção Agrícola Municipal (PAM/IBGE), SIDRA 5457: área colhida, quantidade e valor
por cultura e município. Cada ano é uma partição; os anos mais recentes são recoletados
a cada execução para incorporar revisões do IBGE.

Codificação publicada por cultura e município: [área colhida, quantidade, valor].
Municípios ausentes em uma cultura têm os três valores iguais a zero ("-" na fonte).
"""
from __future__ import annotations

import logging
from pathlib import Path

from .. import sidra
from ..contexto import Contexto
from ..saida import codificar, escrever_json, hash_arquivo, ler_json
from ..validacao import Validacao, quase_igual

log = logging.getLogger("pipeline.pam")
IDX = {"area_colhida": 0, "quantidade": 1, "valor": 2}


def anos_publicados(ctx: Contexto) -> list[int]:
    try:
        per = ctx.http.get_json(ctx.cfg["pam"]["periodos"])
        return sorted(int(p["id"]) for p in per if str(p.get("id", "")).isdigit())
    except Exception as e:
        log.warning("Não foi possível ler os períodos pela API de Agregados (%s); usando SIDRA 'last'", e)
        c = ctx.cfg["pam"]
        url = sidra.montar_url(c["endpoint_base"], [("t", str(c["tabela"])), ("n3", ctx.cfg["projeto"]["uf_codigo"]),
                                                   ("v", str(c["variaveis"]["valor"])), ("p", "last"), (f"c{c['classificacao_produto']}", "0")])
        ls = sidra.parsear(ctx.http.get_json(url), prefixo_territorio="Unidade da Federação")
        ultimo = int(ls[0].periodo)
        return list(range(c["ano_inicial"], ultimo + 1))


def _coletar_ano(ctx: Contexto, ano: int) -> tuple[dict, Validacao, int]:
    c = ctx.cfg["pam"]
    uf = ctx.cfg["projeto"]["uf_codigo"]
    vars_ = ",".join(str(v) for v in c["variaveis"].values())
    var_para_nome = {str(v): k for k, v in c["variaveis"].items()}
    cls = f"c{c['classificacao_produto']}"
    url_m = sidra.montar_url(c["endpoint_base"], [("t", str(c["tabela"])), ("n6", f"in n3 {uf}"), ("v", vars_), ("p", str(ano)), (cls, "all")])
    url_e = sidra.montar_url(c["endpoint_base"], [("t", str(c["tabela"])), ("n3", uf), ("v", vars_), ("p", str(ano)), (cls, "all")])
    lm = sidra.parsear(ctx.http.get_json(url_m), "Município", "Produto")
    le = sidra.parsear(ctx.http.get_json(url_e), "Unidade da Federação", "Produto")
    con = ctx.con
    con.execute("CREATE OR REPLACE TABLE pam (cd VARCHAR, prod VARCHAR, nm VARCHAR, var VARCHAR, unidade VARCHAR, valor DOUBLE, situacao VARCHAR, ano INTEGER)")
    con.executemany("INSERT INTO pam VALUES (?,?,?,?,?,?,?,?)",
                    [(l.territorio, l.categoria, l.categoria_nome, var_para_nome.get(l.variavel, l.variavel), l.unidade, l.valor, l.situacao, int(l.periodo)) for l in lm])
    val = Validacao(f"pam {ano}")
    val.checar("ano da resposta", {l.periodo for l in lm} == {str(ano)}, f"{ {l.periodo for l in lm} }")
    dup = con.execute("SELECT count(*) FROM (SELECT cd, prod, var FROM pam GROUP BY ALL HAVING count(*)>1)").fetchone()[0]
    val.checar("sem duplicatas (município × cultura × variável)", dup == 0, f"{dup}")
    muns = {r[0] for r in con.execute("SELECT DISTINCT cd FROM pam").fetchall()}
    val.checar("cobertura municipal", muns == set(ctx.municipios), f"{len(muns)} municípios na resposta")
    vars_ok = {r[0] for r in con.execute("SELECT DISTINCT var FROM pam").fetchall()}
    val.checar("variáveis esperadas", vars_ok == set(c["variaveis"]), f"{sorted(vars_ok)}")
    un_area = {r[0] for r in con.execute("SELECT DISTINCT unidade FROM pam WHERE var='area_colhida'").fetchall()}
    un_valor = {r[0] for r in con.execute("SELECT DISTINCT unidade FROM pam WHERE var='valor'").fetchall()}
    val.checar("unidade da área", un_area == {"Hectares"}, f"{un_area}")
    val.checar("unidade do valor", un_valor == {c["unidade_valor_esperada"]}, f"{un_valor}")
    multi = con.execute("SELECT prod FROM pam WHERE var='quantidade' GROUP BY prod HAVING count(DISTINCT unidade)>1").fetchall()
    val.checar("unidade da quantidade única por cultura", not multi, f"{multi[:3]}")
    neg = con.execute("SELECT count(*) FROM pam WHERE valor < 0").fetchone()[0]
    val.checar("sem valores negativos", neg == 0, f"{neg}")
    val.exigir()

    # Totalização: soma municipal = total estadual (quando não há supressões)
    estado = {(l.categoria, var_para_nome.get(l.variavel)): (l.valor, l.situacao, l.unidade) for l in le}
    somas = con.execute("""
        SELECT prod, var, sum(valor) FILTER (WHERE situacao IN ('ok','zero')),
               count(*) FILTER (WHERE situacao NOT IN ('ok','zero'))
        FROM pam GROUP BY 1,2
    """).fetchall()
    divergentes = []
    checados = 0
    maior = {"valor": 0.0, "outras": 0.0}
    for prod, var, soma, nao_num in somas:
        if prod == "0" and var == "quantidade":
            continue  # quantidades de culturas com unidades diferentes não são somáveis
        ev, es, _ = estado.get((prod, var), (None, "indisponivel", ""))
        if nao_num == 0 and es in ("ok", "zero") and ev is not None:
            soma = soma or 0.0
            rel = abs(soma - ev) / max(abs(ev), 1.0)
            if var == "valor":
                # O IBGE calcula o valor estadual da PAM de forma independente (não é a soma
                # dos municípios). A diferença é registrada, mas não reprova o lote.
                maior["valor"] = max(maior["valor"], rel)
                continue
            checados += 1
            maior["outras"] = max(maior["outras"], rel)
            if not quase_igual(soma, ev, rel=c["tolerancia_area_quantidade"], abs_=2.0):
                divergentes.append(f"{prod}/{var}: {soma} × {ev}")
    val.checar("soma municipal = total estadual (área e quantidade)", not divergentes,
               f"{checados} combinações verificadas; maior diferença {maior['outras']:.2%}; divergências: {divergentes[:3]}")
    val.checar("valor estadual × soma municipal (informativo)", True,
               f"maior diferença relativa {maior['valor']:.2%}; o total do Piauí exibido é o valor estadual oficial")
    val.exigir()

    culturas: dict[str, dict] = {}
    linhas = con.execute("""
        SELECT prod, any_value(nm), cd,
               any_value(valor) FILTER (WHERE var='area_colhida'), any_value(situacao) FILTER (WHERE var='area_colhida'),
               any_value(valor) FILTER (WHERE var='quantidade'), any_value(situacao) FILTER (WHERE var='quantidade'),
               any_value(valor) FILTER (WHERE var='valor'), any_value(situacao) FILTER (WHERE var='valor'),
               any_value(unidade) FILTER (WHERE var='quantidade')
        FROM pam GROUP BY prod, cd ORDER BY prod, cd
    """).fetchall()
    for prod, nm, cd, a, sa, q, sq, v, sv, uq in linhas:
        ep = estado.get((prod, "valor"), (None, "indisponivel", ""))
        ea = estado.get((prod, "area_colhida"), (None, "indisponivel", ""))
        if prod != "0" and ep[1] == "zero" and ea[1] == "zero":
            continue  # cultura sem produção no estado no ano
        cult = culturas.setdefault(prod, {"nm": nm, "uq": None if prod == "0" else uq, "m": {}})
        trio = [codificar(a, sa, 0), None if prod == "0" else codificar(q, sq, 0), codificar(v, sv, 0)]
        if trio != [0, 0, 0]:
            cult["m"][cd] = trio
    for prod, cult in culturas.items():
        trio = []
        for var in ("area_colhida", "quantidade", "valor"):
            ev, es, _ = estado.get((prod, var), (None, "indisponivel", ""))
            trio.append(None if (prod == "0" and var == "quantidade") else codificar(ev, es, 0))
        cult["pi"] = trio
    saida = {"ano": ano, "unidades": {"a": "Hectares", "v": c["unidade_valor_esperada"]}, "culturas": culturas}
    return saida, val, len(lm)


def _reconstruir_series(ctx: Contexto) -> dict[str, str]:
    """Gera pam/cultura/<código>.json e pam/culturas.json a partir de todas as partições anuais."""
    dir_ano = ctx.caminho("pam", "ano")
    anos = sorted(int(p.stem) for p in dir_ano.glob("*.json"))
    dados = {a: ler_json(dir_ano / f"{a}.json") for a in anos}
    produtos: dict[str, str] = {}
    for a in anos:
        for prod, cult in dados[a]["culturas"].items():
            produtos[prod] = cult["nm"]
    dir_cult = ctx.caminho("pam", "cultura")
    if dir_cult.exists():
        for p in dir_cult.glob("*.json"):
            p.unlink()
    hashes = {}
    catalogo = []
    for prod, nm in sorted(produtos.items()):
        zero = [0, None, 0] if prod == "0" else [0, 0, 0]
        serie = {"cod": prod, "nm": nm, "anos": anos, "uq": {}, "pi": {"a": [], "q": [], "v": []}, "m": {}}
        por_mun = {cd: {"a": [], "q": [], "v": []} for cd in ctx.municipios}
        for a in anos:
            cult = dados[a]["culturas"].get(prod)
            serie["uq"][str(a)] = cult["uq"] if cult else None
            pi = cult["pi"] if cult else zero
            for k, idx in (("a", 0), ("q", 1), ("v", 2)):
                serie["pi"][k].append(pi[idx])
            for cd, reg in por_mun.items():
                trio = cult["m"].get(cd, zero) if cult else zero
                for k, idx in (("a", 0), ("q", 1), ("v", 2)):
                    reg[k].append(trio[idx])
        serie["m"] = {
            cd: reg for cd, reg in por_mun.items()
            if any(x != 0 for k in (("a", "v") if prod == "0" else ("a", "q", "v")) for x in reg[k])
        }
        serie["m"] = dict(sorted(serie["m"].items()))
        rel = f"pam/cultura/{prod}.json"
        hashes[rel] = escrever_json(ctx.caminho(*rel.split("/")), serie)
        ult = anos[-1]
        cult_ult = dados[ult]["culturas"].get(prod)
        anos_com = sum(1 for a in anos if prod in dados[a]["culturas"])
        catalogo.append({
            "cod": prod, "nm": nm, "anos_com_producao": anos_com,
            "ultimo_ano_com_producao": max((a for a in anos if prod in dados[a]["culturas"]), default=None),
            "uq_ultimo": cult_ult["uq"] if cult_ult else None,
            "valor_pi_ultimo": cult_ult["pi"][2] if cult_ult else 0,
        })
    catalogo.sort(key=lambda x: (x["cod"] != "0", -(x["valor_pi_ultimo"] if isinstance(x["valor_pi_ultimo"], (int, float)) else -1), x["nm"]))
    hashes["pam/culturas.json"] = escrever_json(ctx.caminho("pam", "culturas.json"),
                                                {"anos": anos, "ultimo_ano": anos[-1] if anos else None, "culturas": catalogo})
    return hashes


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["pam"]
    publicados = [a for a in anos_publicados(ctx) if a >= c["ano_inicial"]]
    if not publicados:
        raise RuntimeError("Nenhum ano da PAM disponível na fonte")
    dir_ano = ctx.caminho("pam", "ano")
    existentes = {int(p.stem) for p in dir_ano.glob("*.json")} if dir_ano.exists() else set()
    revisao = set(publicados[-c["anos_revisao"]:])
    a_coletar = sorted((set(publicados) - existentes) | revisao)
    verificacoes, linhas, alterados = [], 0, []
    for ano in a_coletar:
        saida, val, n = _coletar_ano(ctx, ano)
        destino = dir_ano / f"{ano}.json"
        h_ant = hash_arquivo(destino) if destino.exists() else None
        h = escrever_json(destino, saida)
        if h != h_ant:
            alterados.append(ano)
        verificacoes += val.verificacoes
        linhas += n
    hashes = {f"pam/ano/{p.name}": hash_arquivo(p) for p in sorted(dir_ano.glob("*.json"))}
    hashes.update(_reconstruir_series(ctx))
    return {
        "competencia": str(publicados[-1]),
        "periodo_coberto": f"{min(publicados)}–{publicados[-1]}",
        "anos_coletados_nesta_execucao": a_coletar,
        "anos_alterados_nesta_execucao": alterados,
        "linhas": linhas,
        "validacao": {"ok": True, "verificacoes": verificacoes},
        "arquivos": hashes,
        "metodo": f"API SIDRA: {c['endpoint_base']}/t/{c['tabela']}/n6/in n3 22/v/216,214,215/p/<ano>/c782/all (e n3/22 para o total estadual)",
    }
