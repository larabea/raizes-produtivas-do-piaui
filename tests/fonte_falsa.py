"""Fonte FALSA e determinística usada apenas em testes automatizados.

Imita o formato das respostas do IBGE (Localidades, Malhas, SIDRA, Agregados) e do BCB
(Olinda/SICOR) para exercitar parsing, validação, idempotência e o site. Os municípios,
culturas e valores são FICTÍCIOS ("Município Teste NNN", "Cultura Teste A"...). Nada
gerado por este módulo pode ser publicado: o manifesto resultante é marcado com
"fixture": true e o promotor recusa essa marcação.
"""
from __future__ import annotations

import random
import re
from urllib.parse import parse_qs, unquote, urlparse

N_MUN = 224
UF = "22"


def codigo(i: int) -> str:
    return f"{UF}{i:05d}"


MUNICIPIOS = [(codigo(i + 1), f"Município Teste {i + 1:03d}") for i in range(N_MUN)]
# culturas fictícias: código, nome, unidade de quantidade
CULTURAS = [("90001", "Cultura Teste A", "Toneladas"), ("90002", "Cultura Teste B", "Toneladas"),
            ("90003", "Cultura Teste C", "Mil frutos"), ("90004", "Cultura Teste D", "Toneladas")]
ANOS_PAM = list(range(2010, 2025))


def _rng(*chave) -> random.Random:
    return random.Random("|".join(map(str, chave)))


def _pam_mun(ano: int, cd: str, prod: str) -> tuple[str, str, str]:
    """(área, quantidade, valor) como texto SIDRA."""
    r = _rng("pam", ano, cd, prod)
    i = int(cd[2:])
    if prod == "90004" and i % 3:          # cultura concentrada em poucos municípios
        return "-", "-", "-"
    if prod == "90003" and i == 7:          # dado suprimido
        return "X", "X", "X"
    if prod == "90002" and i == 11 and ano == ANOS_PAM[-1]:
        return "...", "...", "..."           # dado indisponível
    if r.random() < 0.15:
        return "-", "-", "-"
    area = r.randint(5, 4000) * (1 + (ano - 2010) * 0.02)
    area = int(area)
    q = int(area * r.uniform(0.5, 3.0))
    v = int(q * r.uniform(0.4, 1.5) * (1 + (ano - 2010) * 0.06))
    return str(area), str(q), str(v)


def _sidra_pam(caminho: dict) -> list[dict]:
    ano = int(caminho["p"])
    cab = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)",
           "MN": "Unidade de Medida", "V": "Valor", "D2C": "Variável (Código)", "D2N": "Variável",
           "D3C": "Ano (Código)", "D3N": "Ano",
           "D4C": "Produto das lavouras temporárias e permanentes (Código)", "D4N": "Produto das lavouras temporárias e permanentes"}
    municipal = "n6" in caminho
    cab["D1C"] = "Município (Código)" if municipal else "Unidade da Federação (Código)"
    cab["D1N"] = "Município" if municipal else "Unidade da Federação"
    linhas = [cab]
    vars_ = [("216", "Área colhida", "Hectares", 0), ("214", "Quantidade produzida", None, 1), ("215", "Valor da produção", "Mil Reais", 2)]
    prods = [("0", "Total", None)] + CULTURAS
    if municipal:
        dados = {cd: {p: _pam_mun(ano, cd, p) for p, _, _ in CULTURAS} for cd, _ in MUNICIPIOS}
        terr = MUNICIPIOS
    else:
        terr = [(UF, "Piauí")]
    for cd, nm in terr:
        for vcod, vnome, un, idx in vars_:
            for pcod, pnome, uq in prods:
                if municipal:
                    if pcod == "0":
                        vals = [dados[cd][p][idx] for p, _, _ in CULTURAS]
                        if idx == 1:
                            v = "..."
                        elif any(x in ("X",) for x in vals):
                            v = "X"
                        elif any(x == "..." for x in vals):
                            v = "..."
                        else:
                            s = sum(int(x) for x in vals if x not in ("-",))
                            v = str(s) if s else "-"
                    else:
                        v = dados[cd][pcod][idx]
                else:
                    if pcod == "0" and idx == 1:
                        v = "..."
                    else:
                        tot = 0
                        for mcd, _ in MUNICIPIOS:
                            for p, _, _ in CULTURAS:
                                if pcod in ("0", p):
                                    x = _pam_mun(ano, mcd, p)[idx]
                                    tot += int(x) if x.isdigit() else (37 if x == "X" else 0)
                        if idx == 2 and tot:
                            tot = round(tot * 1.003)   # IBGE: valor estadual difere levemente da soma municipal
                        v = str(tot) if tot else "-"
                unidade = un or (uq or "Toneladas")
                linhas.append({"NC": "6" if municipal else "3", "NN": "Município" if municipal else "Unidade da Federação",
                               "MC": "0", "MN": unidade, "V": v, "D1C": cd, "D1N": nm, "D2C": vcod, "D2N": vnome,
                               "D3C": str(ano), "D3N": str(ano), "D4C": pcod, "D4N": pnome})
    return linhas


TIPOS = {"46302": "Total", "46303": "Agricultura familiar - não", "46304": "Agricultura familiar - sim",
         "46305": "Agricultura familiar - Pronaf B", "46306": "Agricultura familiar - Pronaf V",
         "46307": "Agricultura familiar - não pronafiano"}


def _censo_mun(cd: str) -> dict[str, int]:
    r = _rng("censo", cd)
    pb, pv, npf = r.randint(50, 3000), r.randint(10, 800), r.randint(0, 200)
    fam = pb + pv + npf
    nf = r.randint(5, 600)
    return {"46302": fam + nf, "46303": nf, "46304": fam, "46305": pb, "46306": pv, "46307": npf}


def _sidra_censo(caminho: dict) -> list[dict]:
    municipal = "n6" in caminho
    cab = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida",
           "V": "Valor", "D1C": "Município (Código)" if municipal else "Unidade da Federação (Código)",
           "D1N": "Município" if municipal else "Unidade da Federação", "D2C": "Variável (Código)", "D2N": "Variável",
           "D3C": "Ano (Código)", "D3N": "Ano", "D4C": "Tipologia (Código)", "D4N": "Tipologia",
           "D5C": "Existência de energia elétrica (Código)", "D5N": "Existência de energia elétrica"}
    linhas = [cab]
    terr = MUNICIPIOS if municipal else [(UF, "Piauí")]
    for cd, nm in terr:
        if municipal:
            vals = _censo_mun(cd)
        else:
            vals = {k: sum(_censo_mun(m)[k] for m, _ in MUNICIPIOS) for k in TIPOS}
        for t, tn in TIPOS.items():
            v = str(vals[t])
            if municipal and cd == codigo(5) and t in ("46306", "46307"):
                v = "X"
            linhas.append({"NC": "6", "NN": "Município", "MC": "1020", "MN": "Unidades", "V": v, "D1C": cd, "D1N": nm,
                           "D2C": "183", "D2N": "Número de estabelecimentos agropecuários", "D3C": "2017", "D3N": "2017",
                           "D4C": t, "D4N": tn, "D5C": "10969", "D5N": "Total"})
    return linhas


def _ipca() -> list[dict]:
    cab = {"NC": "Nível Territorial (Código)", "NN": "Nível Territorial", "MC": "Unidade de Medida (Código)", "MN": "Unidade de Medida",
           "V": "Valor", "D1C": "Brasil (Código)", "D1N": "Brasil", "D2C": "Variável (Código)", "D2N": "Variável",
           "D3C": "Mês (Código)", "D3N": "Mês"}
    linhas = [cab]
    idx = 3000.0
    for ano in range(2005, 2027):
        for mes in range(1, 13):
            if ano == 2026 and mes > 10:
                break
            idx *= 1.004
            linhas.append({"NC": "1", "NN": "Brasil", "MC": "30", "MN": "Número-índice", "V": f"{idx:.2f}",
                           "D1C": "1", "D1N": "Brasil", "D2C": "2266", "D2N": "IPCA - Número-índice",
                           "D3C": f"{ano}{mes:02d}", "D3N": f"{mes} {ano}"})
    return linhas


ANOS_SICOR = list(range(2013, 2027))


def _meses(ano: int) -> int:
    return 10 if ano == 2026 else 12


def _sicor_linhas(ano: int) -> list[dict]:
    linhas = []
    for cd, nm in MUNICIPIOS:
        i = int(cd[2:])
        if i % 17 == 0:
            continue  # municípios sem Pronaf
        for mes in range(1, _meses(ano) + 1):
            r = _rng("sicor", ano, mes, cd)
            for sub in ("0101", "0102"):
                if r.random() < 0.4:
                    continue
                qc, qi = r.randint(0, 12), r.randint(0, 6)
                linhas.append({
                    "cdEstado": "PI", "nomeUF": "PI", "cdMunicipio": f"B{i:04d}", "Municipio": nm.upper(),
                    "codMunicIbge": cd if i % 2 else cd[:6], "MesEmissao": f"{mes:02d}", "AnoEmissao": str(ano),
                    "cdPrograma": "0001", "cdSubPrograma": sub, "cdFonteRecurso": "0300", "Atividade": "1",
                    "QtdCusteio": qc, "VlCusteio": round(qc * r.uniform(3000, 9000), 2),
                    "QtdInvestimento": qi, "VlInvestimento": round(qi * r.uniform(5000, 20000), 2),
                    "QtdComercializacao": 0, "VlComercializacao": 0.0, "QtdIndustrializacao": 0, "VlIndustrializacao": 0.0,
                })
    return linhas


def _sicor_uf(ano: int) -> list[dict]:
    linhas = []
    por_mes: dict[int, list[float]] = {}
    for l in _sicor_linhas(ano):
        m = int(l["MesEmissao"])
        acc = por_mes.setdefault(m, [0.0] * 8)
        for k, n in enumerate(("Custeio", "Investimento", "Comercializacao", "Industrializacao")):
            acc[k] += l[f"Qtd{n}"]
            acc[4 + k] += l[f"Vl{n}"]
    for m in range(1, _meses(ano) + 1):
        acc = por_mes.get(m, [0.0] * 8)
        linhas.append({"cdEstado": "PI", "nomeUF": "PI", "MesEmissao": f"{m:02d}", "AnoEmissao": str(ano), "cdPrograma": "0001",
                       "nomePrograma": "PRONAF", "QtdCusteio": acc[0], "QtdInvestimento": acc[1], "QtdComercializacao": acc[2],
                       "QtdIndustrializacao": acc[3], "VlCusteio": acc[4], "VlInvestimento": acc[5], "VlComercializacao": acc[6],
                       "VlIndustrializacao": acc[7]})
        linhas.append({"cdEstado": "PI", "nomeUF": "PI", "MesEmissao": f"{m:02d}", "AnoEmissao": str(ano), "cdPrograma": "0999",
                       "nomePrograma": "SEM VINCULO A PROGRAMA ESPECIFICO", "QtdCusteio": 99, "QtdInvestimento": 9,
                       "QtdComercializacao": 0, "QtdIndustrializacao": 0, "VlCusteio": 9.9e6, "VlInvestimento": 1e6,
                       "VlComercializacao": 0.0, "VlIndustrializacao": 0.0})
    return linhas


def _grade() -> dict:
    feats = []
    for k, (cd, nm) in enumerate(MUNICIPIOS):
        lin, col = divmod(k, 16)
        x0, y0 = -45.9 + col * 0.35, -10.9 + lin * 0.45
        feats.append({"type": "Feature", "properties": {"codarea": cd},
                      "geometry": {"type": "Polygon", "coordinates": [[[x0, y0], [x0 + 0.34, y0], [x0 + 0.34, y0 + 0.44], [x0, y0 + 0.44], [x0, y0]]]}})
    return {"type": "FeatureCollection", "features": feats}


class FonteFalsa:
    def __init__(self, falhar: set[str] | None = None, alterar_pam: bool = False, recusar_paginas_grandes: bool = False,
                 exigir_mes: bool = False):
        self.falhar = falhar or set()
        self.recusar = recusar_paginas_grandes
        self.exigir_mes = exigir_mes   # simula HTTP 500 em consultas anuais grandes
        self.alterar_pam = alterar_pam
        self.chamadas: list[str] = []

    def get_json(self, url: str, usar_cache: bool = True):
        from pipeline.http import FonteIndisponivel, RequisicaoInvalida
        self.chamadas.append(url)
        u = urlparse(url)
        for f in self.falhar:
            if f in url:
                raise FonteIndisponivel(f"falha simulada em {url}")
        if u.netloc == "servicodados.ibge.gov.br":
            if "/localidades/" in u.path:
                return [{"id": int(cd), "nome": nm} for cd, nm in MUNICIPIOS]
            if u.path.endswith("/metadados") and "/malhas/" in u.path:
                return [{"ano": "2024"}]
            if "/malhas/" in u.path:
                return _grade()
            if u.path.endswith("/5457/periodos"):
                return [{"id": str(a)} for a in ANOS_PAM]
        if u.netloc == "apisidra.ibge.gov.br":
            partes = unquote(u.path).strip("/").split("/")[1:]
            caminho = dict(zip(partes[::2], partes[1::2]))
            t = caminho["t"]
            if t == "5457":
                linhas = _sidra_pam(caminho)
                if self.alterar_pam and caminho["p"] == str(ANOS_PAM[-1]):
                    for l in linhas[1:]:
                        if l["D4C"] == "90001" and l["D2C"] == "215" and l["V"].isdigit():
                            l["V"] = str(int(l["V"]) + 1) if l["D1C"] == codigo(1) or l["D1C"] == UF else l["V"]
                return linhas
            if t == "6778":
                return _sidra_censo(caminho)
            if t == "1737":
                return _ipca()
        if u.netloc == "olinda.bcb.gov.br":
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if self.recusar and "$select" in q and int(q.get("$top", 0)) > 1000:
                raise FonteIndisponivel("HTTP 500: 'erro interno' (simulado)")
            filtro = q.get("$filter", "")
            if "nomeUF eq 'PI'" not in filtro:
                return {"value": []}
            m = re.search(r"AnoEmissao eq '(\d{4})'", filtro)
            if not m:
                raise RequisicaoInvalida("tipo incompatível", 400)
            ano = int(m.group(1))
            if ano not in ANOS_SICOR:
                return {"value": []}
            recurso = u.path.rsplit("/", 1)[-1]
            linhas = _sicor_uf(ano) if recurso == "ProgramaSubprogramaRegiaoUF" else _sicor_linhas(ano)
            mm = re.search(r"MesEmissao eq '(\d{2})'", filtro)
            if mm:
                linhas = [l for l in linhas if l["MesEmissao"] == mm.group(1)]
            elif self.exigir_mes and int(q.get("$top", 0)) > 5:
                raise FonteIndisponivel("HTTP 500: 'Erro desconhecido' (simulado)")
            skip, top = int(q.get("$skip", 0)), int(q.get("$top", 1000))
            return {"value": linhas[skip: skip + top]}
        raise FonteIndisponivel(f"URL não prevista na fonte falsa: {url}")
