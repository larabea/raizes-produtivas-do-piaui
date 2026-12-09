"""“O que mudou”: até três destaques calculados exclusivamente a partir dos dados publicados.

Cada destaque informa período, território, indicador e comparação aplicável. Nenhum texto
é escrito à mão: se um módulo não estiver disponível, o destaque correspondente não é gerado.
"""
from __future__ import annotations

from .contexto import Contexto
from .saida import escrever_json, ler_json

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _fmt_brl(v: float) -> str:
    if abs(v) >= 1e9:
        s, suf = v / 1e9, " bi"
    elif abs(v) >= 1e6:
        s, suf = v / 1e6, " mi"
    elif abs(v) >= 1e3:
        s, suf = v / 1e3, " mil"
    else:
        s, suf = v, ""
    return "R$ " + f"{s:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + suf


def _mes(c: str) -> str:
    a, m = c.split("-")
    return f"{MESES[int(m) - 1]}/{a}"


def _fmt_num(v: float, casas: int) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_pct(v: float) -> str:
    return f"{v:+.1f}%".replace(".", ",")


def _num(x) -> float | None:
    return float(x) if isinstance(x, (int, float)) else None


def calcular(ctx: Contexto) -> list[dict]:
    d = ctx.dir_saida
    ipca = ler_json(d / "ipca" / "ipca.json")
    destaques: list[dict] = []

    # 1. PAM – cultura com maior variação absoluta do valor da produção no Piauí
    cat = ler_json(d / "pam" / "culturas.json")
    if cat and len(cat.get("anos", [])) >= 2:
        a1, a0 = cat["anos"][-1], cat["anos"][-2]
        y1 = ler_json(d / "pam" / "ano" / f"{a1}.json")
        y0 = ler_json(d / "pam" / "ano" / f"{a0}.json")
        f1 = (ipca or {}).get("fator_anual_media", {}).get(str(a1))
        f0 = (ipca or {}).get("fator_anual_media", {}).get(str(a0))
        real = bool(f1 and f0)
        melhor = None
        for prod, c1 in y1["culturas"].items():
            if prod == "0":
                continue
            v1 = _num(c1["pi"][2])
            c0 = y0["culturas"].get(prod)
            v0 = _num(c0["pi"][2]) if c0 else 0.0
            if v1 is None or v0 is None or v0 <= 0:
                continue
            if real:
                v1r, v0r = v1 * f1, v0 * f0
            else:
                v1r, v0r = v1, v0
            delta = v1r - v0r
            if melhor is None or abs(delta) > abs(melhor[1]):
                melhor = (prod, delta, v1r, v0r, c1["nm"])
        if melhor:
            prod, delta, v1r, v0r, nm = melhor
            var = 100 * delta / v0r
            rot = f"valores reais, R$ de {_mes(ipca['mes_base'])}" if real else "valores nominais"
            destaques.append({
                "id": "pam-variacao",
                "titulo": f"{nm}: maior variação no valor da produção",
                "texto": f"{_fmt_brl(v1r * 1000)} em {a1}, {_fmt_pct(var)} em relação a {a0} ({rot}).",
                "periodo": f"{a1} × {a0}", "territorio": "Piauí", "indicador": f"Valor da produção – {nm} ({rot})",
                "comparacao": f"ano anterior ({a0})", "fonte": "IBGE – PAM, tabela 5457",
                "link": f"?v=producao&cult={prod}&ano={a1}",
            })

    # 2 e 3. Pronaf – acumulado do ano mais recente × mesmo intervalo do ano anterior
    an = ler_json(d / "credito" / "pronaf" / "anual.json")
    if an and an.get("ultimo_mes") and len(an["anos"]) >= 2:
        a1 = int(an["ultimo_mes"][:4])
        m1 = int(an["ultimo_mes"][5:])
        if a1 - 1 in an["anos"]:
            y1 = ler_json(d / "credito" / "pronaf" / f"{a1}.json")
            y0 = ler_json(d / "credito" / "pronaf" / f"{a1 - 1}.json")
            fat = (ipca or {}).get("fator_mensal", {})
            def acum(reg: dict, ano: int, chave: str, real: bool) -> float | None:
                tot = 0.0
                for k in reg[chave]:
                    for i in range(m1):
                        x = reg[chave][k][i]
                        if x is None:
                            return None
                        f = fat.get(f"{ano}-{i + 1:02d}") if real else 1.0
                        if real and not f:
                            return None
                        tot += x * (f if chave == "v" else 1.0)
                return tot
            real = all(fat.get(f"{a}-{i + 1:02d}") for a in (a1, a1 - 1) for i in range(m1))
            v1, v0 = acum(y1["pi"], a1, "v", real), acum(y0["pi"], a1 - 1, "v", real)
            q1, q0 = acum(y1["pi"], a1, "q", False), acum(y0["pi"], a1 - 1, "q", False)
            intervalo = f"jan–{MESES[m1 - 1]}" if m1 > 1 else "jan"
            rot = f"valores reais, R$ de {_mes(ipca['mes_base'])}" if real else "valores nominais"
            if v1 is not None and v0:
                destaques.append({
                    "id": "pronaf-acumulado",
                    "titulo": "Pronaf no Piauí: acumulado do ano",
                    "texto": (f"{_fmt_brl(v1)} contratados em {intervalo}/{a1}, {_fmt_pct(100 * (v1 - v0) / v0)} frente a "
                              f"{intervalo}/{a1 - 1}; {_fmt_num(q1 or 0, 0)} contratos "
                              f"({_fmt_pct(100 * ((q1 or 0) - q0) / q0) + ' no número de contratos' if q0 else 'sem base de comparação para contratos'})."),
                    "periodo": f"{intervalo}/{a1} × {intervalo}/{a1 - 1}", "territorio": "Piauí",
                    "indicador": f"Valor contratado e número de contratos do Pronaf ({rot})",
                    "comparacao": "mesmo intervalo do ano anterior", "fonte": "BCB – SICOR (Matriz de Dados do Crédito Rural)",
                    "link": f"?v=credito&ano={a1}",
                })
            if v1:
                melhor = None
                for cd, reg in y1["m"].items():
                    x = acum(reg, a1, "v", real)
                    if x is not None and (melhor is None or x > melhor[1]):
                        melhor = (cd, x)
                if melhor:
                    nomes = {m["cd"]: m["nm"] for m in ler_json(d / "geo" / "municipios.json", [])}
                    destaques.append({
                        "id": "pronaf-municipio",
                        "titulo": f"{nomes.get(melhor[0], melhor[0])}: maior valor do Pronaf no ano",
                        "texto": f"{_fmt_brl(melhor[1])} em {intervalo}/{a1}, {_fmt_num(100 * melhor[1] / v1, 1)}% do total do Piauí no mesmo intervalo.",
                        "periodo": f"{intervalo}/{a1}", "territorio": nomes.get(melhor[0], melhor[0]),
                        "indicador": f"Valor contratado do Pronaf ({rot})",
                        "comparacao": "participação no total estadual", "fonte": "BCB – SICOR (Matriz de Dados do Crédito Rural)",
                        "link": f"?v=credito&ano={a1}&m={melhor[0]}",
                    })
    return destaques[:3]


def gravar(ctx: Contexto) -> str:
    return escrever_json(ctx.dir_saida / "meta" / "destaques.json", {"destaques": calcular(ctx)})
