"""Crédito rural do Pronaf por município, mês e finalidade – BCB/SICOR, API Olinda OData v2.

Recurso municipal: CusteioInvestimentoComercialIndustrialSemFiltros, que traz no mesmo
registro município (cdMunicipio, codMunicIbge), período (AnoEmissao, MesEmissao),
programa (cdPrograma) e finalidade (Qtd/Vl de Custeio, Investimento, Comercialização e
Industrialização). O código do Pronaf é confirmado em ProgramaSubprogramaRegiaoUF pelo
nome do programa. A soma municipal é conferida com o total estadual desse segundo recurso.

Nunca se atribui total estadual a municípios nem se usa crédito rural total como Pronaf.
"""
from __future__ import annotations

import csv
import io
import logging
from collections import defaultdict
from urllib.parse import quote

from ..contexto import Contexto, normalizar_nome
from ..http import FonteIndisponivel, RequisicaoInvalida
from ..saida import arredondar, escrever_json, hash_arquivo, ler_json
from ..validacao import Validacao, quase_igual

log = logging.getLogger("pipeline.sicor")
FINALIDADES = {"cus": "Custeio", "inv": "Investimento", "com": "Comercializacao", "ind": "Industrializacao"}
CANDIDATOS_UF = [("nomeUF", "PI"), ("cdEstado", "PI"), ("nomeUF", "Piauí"), ("nomeUF", "PIAUI"), ("cdEstado", "22")]


def _url(base: str, recurso: str, params: dict[str, str]) -> str:
    seguros = "',()"
    q = "&".join(f"{k}={quote(str(v), safe=seguros)}" for k, v in params.items())
    return f"{base.rstrip('/')}/{recurso}?{q}"


def _lit(valor: str, como_texto: bool) -> str:
    return f"'{valor}'" if como_texto else str(int(valor))


class Sicor:
    def __init__(self, ctx: Contexto):
        self.ctx = ctx
        self.c = ctx.cfg["sicor"]
        self.filtro_uf: tuple[str, str, bool] | None = None   # (campo, valor, ano_como_texto)
        self.pronaf: str | None = None
        self.nome_pronaf: str | None = None
        self.variante: dict | None = None
        self.formato_mes: str | None = None

    def _get(self, recurso: str, filtro: str, select: list[str] | None = None, orderby: str | None = None) -> list[dict]:
        """Busca paginada com variantes progressivamente mais leves.

        A API respondeu HTTP 500 ("Erro desconhecido") a consultas anuais paginadas, embora aceite
        consultas pequenas sem $skip. Por isso: (1) a primeira página nunca envia $skip;
        (2) se a consulta anual falhar, ela é dividida por mês de emissão."""
        maior = int(self.c["pagina"])
        variantes = [("ano", maior, select, orderby), ("ano", 1000, None, None),
                     ("mes", maior, None, None), ("mes", 1000, None, None)]
        erros = []
        for modo, tam, sel, ordem in variantes:
            try:
                if modo == "ano":
                    linhas = self._paginar(recurso, filtro, tam, sel, ordem)
                else:
                    linhas = []
                    for m in range(1, 13):
                        linhas += self._paginar(recurso, f"{filtro} and MesEmissao eq {self._mes(recurso, filtro, m)}", tam, None, None)
                if erros:
                    log.warning("consulta aceita (%s, página %d) após: %s", modo, tam, " | ".join(erros))
                self.variante = {"divisao": modo, "pagina": tam, "select": bool(sel), "orderby": bool(ordem)}
                return linhas
            except (FonteIndisponivel, RequisicaoInvalida) as e:
                erros.append(f"[{modo}/{tam}] {str(e)[:140]}")
                log.warning("variante %s página=%d select=%s falhou: %s", modo, tam, bool(sel), str(e)[:200])
        raise FonteIndisponivel("todas as variantes de consulta falharam: " + " | ".join(erros))

    def _mes(self, recurso: str, filtro: str, mes: int) -> str:
        """Descobre uma vez como a fonte representa MesEmissao ('01', '1' ou número)."""
        if self.formato_mes is None:
            for fmt in ("'{:02d}'", "'{}'", "{}"):
                try:
                    url = _url(self.c["endpoint_base"], recurso,
                               {"$format": "json", "$filter": f"{filtro} and MesEmissao eq {fmt.format(1)}", "$top": "5"})
                    dados = self.ctx.http.get_json(url)
                except RequisicaoInvalida:
                    continue
                if isinstance(dados, dict) and dados.get("value"):
                    self.formato_mes = fmt
                    break
            if self.formato_mes is None:
                raise FonteIndisponivel("formato de MesEmissao não identificado")
        return self.formato_mes.format(mes)

    def _paginar(self, recurso: str, filtro: str, tam: int, select: list[str] | None, orderby: str | None) -> list[dict]:
        saida: list[dict] = []
        skip = 0
        while True:
            params = {"$format": "json", "$filter": filtro, "$top": str(tam)}
            if skip:
                params["$skip"] = str(skip)
            if select:
                params["$select"] = ",".join(select)
            if orderby:
                params["$orderby"] = orderby
            dados = self.ctx.http.get_json(_url(self.c["endpoint_base"], recurso, params))
            pagina = dados.get("value", []) if isinstance(dados, dict) else []
            saida.extend(pagina)
            if len(pagina) < tam:
                return saida
            skip += tam

    def descobrir_filtro_uf(self, ano: int) -> None:
        """Identifica empiricamente como a fonte representa a UF e o ano (texto ou número)."""
        recurso = self.c["recurso_programas_uf"]
        for campo, valor in CANDIDATOS_UF:
            for ano_txt in (True, False):
                filtro = f"{campo} eq '{valor}' and AnoEmissao eq {_lit(str(ano), ano_txt)}"
                try:
                    url = _url(self.c["endpoint_base"], recurso, {"$format": "json", "$filter": filtro, "$top": "5"})
                    dados = self.ctx.http.get_json(url)
                except RequisicaoInvalida:
                    continue
                if isinstance(dados, dict) and dados.get("value"):
                    self.filtro_uf = (campo, valor, ano_txt)
                    log.info("Filtro de UF confirmado: %s eq '%s' (ano como %s)", campo, valor, "texto" if ano_txt else "número")
                    return
        raise RuntimeError("Não foi possível confirmar o filtro do Piauí na API do SICOR")

    def _filtro(self, ano: int, extra: str = "") -> str:
        campo, valor, ano_txt = self.filtro_uf
        f = f"{campo} eq '{valor}' and AnoEmissao eq {_lit(str(ano), ano_txt)}"
        return f + (f" and {extra}" if extra else "")

    def programas_uf(self, ano: int) -> list[dict]:
        campos = ["cdPrograma", "nomePrograma", "MesEmissao", "AnoEmissao"] + [
            f"{p}{FINALIDADES[k]}" for k in FINALIDADES for p in ("Qtd", "Vl")]
        return self._get(self.c["recurso_programas_uf"], self._filtro(ano), campos)

    def resolver_pronaf(self, linhas: list[dict]) -> None:
        padrao = self.c["padrao_nome_programa"].upper()
        cods = sorted({(str(l["cdPrograma"]).strip(), str(l.get("nomePrograma", "")).strip()) for l in linhas
                       if padrao in str(l.get("nomePrograma", "")).upper()})
        codigos = sorted({c for c, _ in cods})
        if len(codigos) != 1:
            raise RuntimeError(f"Código do Pronaf não identificado de forma única: {cods}")
        self.pronaf, self.nome_pronaf = codigos[0], cods[0][1]

    def municipal(self, ano: int) -> list[dict]:
        campo_prog = f"cdPrograma eq '{self.pronaf}'"
        filtro = self._filtro(ano, campo_prog)
        rec = self.c["recurso_municipal"]
        # se a ordenação for recusada, as variantes seguintes dispensam; a totalização confere a paginação
        return self._get(rec, filtro, self.c["campos_municipal"], orderby="MesEmissao,cdMunicipio")


def _num(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def _conversao(ctx: Contexto, linhas: list[dict]) -> tuple[dict[str, str | None], list[dict]]:
    """Tabela explícita cdMunicipio (SICOR) -> código IBGE de 7 dígitos."""
    por_6 = {cd[:6]: cd for cd in ctx.municipios}
    por_nome = {normalizar_nome(n): cd for cd, n in ctx.municipios.items()}
    pares = sorted({(str(l.get("cdMunicipio", "")).strip(), str(l.get("codMunicIbge", "")).strip(), str(l.get("Municipio", "")).strip()) for l in linhas})
    mapa, tabela = {}, []
    for cd_bcb, cod_ibge, nome in pares:
        cod = cod_ibge.split(".")[0]
        destino, metodo = None, "não identificado"
        if len(cod) == 7 and cod in ctx.municipios:
            destino, metodo = cod, "codMunicIbge (7 dígitos)"
        elif len(cod) == 6 and cod in por_6:
            destino, metodo = por_6[cod], "codMunicIbge (6 dígitos + dígito verificador IBGE)"
        elif normalizar_nome(nome) in por_nome:
            destino, metodo = por_nome[normalizar_nome(nome)], "nome normalizado"
        mapa[cd_bcb] = destino
        tabela.append({"cdMunicipio_sicor": cd_bcb, "codMunicIbge_sicor": cod_ibge, "municipio_sicor": nome,
                       "codigo_ibge": destino or "", "municipio_ibge": ctx.municipios.get(destino, ""), "metodo": metodo})
    return mapa, tabela


def _anos_alvo(ctx: Contexto) -> list[int]:
    ini = ctx.cfg["sicor"]["ano_inicial"]
    return list(range(ini, ctx.agora.year + 1))


def _coletar_ano(ctx: Contexto, s: Sicor, ano: int, conv_total: dict) -> tuple[dict, Validacao, int]:
    val = Validacao(f"sicor {ano}")
    prog = s.programas_uf(ano)
    estado_m = defaultdict(lambda: [0.0, 0.0])
    for l in prog:
        if str(l["cdPrograma"]).strip() == s.pronaf:
            mes = int(str(l["MesEmissao"]))
            estado_m[mes][0] += sum(_num(l.get(f"Vl{n}")) for n in FINALIDADES.values())
            estado_m[mes][1] += sum(_num(l.get(f"Qtd{n}")) for n in FINALIDADES.values())
    meses_fonte = {int(str(l["MesEmissao"])) for l in prog}
    linhas = s.municipal(ano) if meses_fonte else []
    mapa, tabela = _conversao(ctx, linhas)
    for t in tabela:
        conv_total[t["cdMunicipio_sicor"]] = t
    con = ctx.con
    con.execute("""CREATE OR REPLACE TABLE sicor (cd VARCHAR, ano INTEGER, mes INTEGER, prog VARCHAR,
                   vcus DOUBLE, vinv DOUBLE, vcom DOUBLE, vind DOUBLE, qcus DOUBLE, qinv DOUBLE, qcom DOUBLE, qind DOUBLE)""")
    con.executemany("INSERT INTO sicor VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        (mapa.get(str(l.get("cdMunicipio", "")).strip()), int(str(l["AnoEmissao"])), int(str(l["MesEmissao"])), str(l["cdPrograma"]).strip(),
         *[_num(l.get(f"Vl{n}")) for n in FINALIDADES.values()], *[_num(l.get(f"Qtd{n}")) for n in FINALIDADES.values()])
        for l in linhas])
    nao_id = con.execute("SELECT count(*), coalesce(sum(vcus+vinv+vcom+vind),0) FROM sicor WHERE cd IS NULL").fetchone()
    val.checar("municípios identificados", nao_id[0] == 0, f"{nao_id[0]} registros sem município (R$ {nao_id[1]:,.2f})")
    val.checar("somente Pronaf", con.execute("SELECT count(*) FROM sicor WHERE prog <> ?", [s.pronaf]).fetchone()[0] == 0, "")
    val.checar("ano correto", con.execute("SELECT count(*) FROM sicor WHERE ano <> ?", [ano]).fetchone()[0] == 0, "")
    val.checar("meses válidos", con.execute("SELECT count(*) FROM sicor WHERE mes NOT BETWEEN 1 AND 12").fetchone()[0] == 0, "")
    val.checar("sem negativos", con.execute("SELECT count(*) FROM sicor WHERE least(vcus,vinv,vcom,vind,qcus,qinv,qcom,qind) < 0").fetchone()[0] == 0, "")
    fora = con.execute("SELECT count(*) FROM sicor WHERE cd IS NOT NULL AND substr(cd,1,2) <> ?", [ctx.cfg["projeto"]["uf_codigo"]]).fetchone()[0]
    val.checar("municípios do Piauí", fora == 0, f"{fora} fora da UF")
    val.exigir()
    agg = con.execute("""SELECT cd, mes, sum(vcus), sum(vinv), sum(vcom), sum(vind), sum(qcus), sum(qinv), sum(qcom), sum(qind)
                         FROM sicor GROUP BY cd, mes ORDER BY cd, mes""").fetchall()
    tol = float(ctx.cfg["sicor"]["tolerancia_totalizacao"])
    soma_m = defaultdict(lambda: [0.0, 0.0])
    for cd, mes, *vals in agg:
        soma_m[mes][0] += sum(vals[:4])
        soma_m[mes][1] += sum(vals[4:])
    div = [f"{m:02d}: mun R$ {soma_m[m][0]:,.0f} × UF R$ {estado_m[m][0]:,.0f}" for m in sorted(set(estado_m) | set(soma_m))
           if not quase_igual(soma_m[m][0], estado_m[m][0], rel=tol, abs_=1.0)]
    val.checar("soma municipal = total estadual do Pronaf (valor)", not div, "; ".join(div[:3]) or f"{len(estado_m)} meses conferidos")
    divq = [m for m in set(estado_m) | set(soma_m) if not quase_igual(soma_m[m][1], estado_m[m][1], rel=tol, abs_=1.0)]
    val.checar("soma municipal = total estadual do Pronaf (contratos)", not divq, f"meses divergentes: {sorted(divq)[:3]}")
    val.exigir()

    meses = sorted(meses_fonte)
    completo = len(meses) == 12
    def vazio():
        return {"v": {k: [0 if (i + 1) in meses else None for i in range(12)] for k in FINALIDADES},
                "q": {k: [0 if (i + 1) in meses else None for i in range(12)] for k in FINALIDADES}}
    m: dict[str, dict] = {}
    pi = vazio()
    for cd, mes, *vals in agg:
        reg = m.setdefault(cd, vazio())
        for i, k in enumerate(FINALIDADES):
            reg["v"][k][mes - 1] = arredondar(vals[i], 2)
            reg["q"][k][mes - 1] = arredondar(vals[4 + i], 0)
            pi["v"][k][mes - 1] = arredondar((pi["v"][k][mes - 1] or 0) + vals[i], 2)
            pi["q"][k][mes - 1] = arredondar((pi["q"][k][mes - 1] or 0) + vals[4 + i], 0)
    saida = {
        "ano": ano, "programa": {"cd": s.pronaf, "nm": s.nome_pronaf},
        "meses_publicados": meses, "completo": completo,
        "unidades": {"v": "R$ (nominal)", "q": "contratos"},
        "m": dict(sorted(m.items())), "pi": pi,
        "pi_total_fonte_uf": {"v": [arredondar(estado_m[i + 1][0], 2) if (i + 1) in meses else None for i in range(12)],
                              "q": [arredondar(estado_m[i + 1][1], 0) if (i + 1) in meses else None for i in range(12)]},
    }
    return saida, val, len(linhas)


def _reconstruir_anual(ctx: Contexto) -> dict[str, str]:
    d = ctx.caminho("credito", "pronaf")
    anos = sorted(int(p.stem) for p in d.glob("[0-9][0-9][0-9][0-9].json"))
    dados = {a: ler_json(d / f"{a}.json") for a in anos}
    def tot(reg, chave):
        return arredondar(sum(x for k in FINALIDADES for x in reg[chave][k] if isinstance(x, (int, float))), 2)
    m: dict[str, dict] = {}
    for i, a in enumerate(anos):
        for cd, reg in dados[a]["m"].items():
            r = m.setdefault(cd, {"v": [0] * len(anos), "q": [0] * len(anos)})
            r["v"][i] = tot(reg, "v")
            r["q"][i] = tot(reg, "q")
    pi_fin = {k: {"v": [arredondar(sum(x for x in dados[a]["pi"]["v"][k] if x), 2) for a in anos],
                  "q": [arredondar(sum(x for x in dados[a]["pi"]["q"][k] if x), 0) for a in anos]} for k in FINALIDADES}
    ultimo = max(((a, max(dados[a]["meses_publicados"])) for a in anos if dados[a]["meses_publicados"]), default=None)
    saida = {
        "anos": anos,
        "meses_publicados": {str(a): dados[a]["meses_publicados"] for a in anos},
        "completo": {str(a): dados[a]["completo"] for a in anos},
        "ultimo_mes": f"{ultimo[0]}-{ultimo[1]:02d}" if ultimo else None,
        "programa": dados[anos[-1]]["programa"] if anos else None,
        "m": dict(sorted(m.items())),
        "pi": {"v": [tot(dados[a]["pi"], "v") for a in anos], "q": [tot(dados[a]["pi"], "q") for a in anos]},
        "pi_fin": pi_fin,
        "finalidades": FINALIDADES,
    }
    return {"credito/pronaf/anual.json": escrever_json(d / "anual.json", saida)}


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["sicor"]
    s = Sicor(ctx)
    anos = _anos_alvo(ctx)
    ref = ctx.agora.year - 1
    s.descobrir_filtro_uf(ref)
    s.resolver_pronaf(s.programas_uf(ref))
    d = ctx.caminho("credito", "pronaf")
    existentes = {int(p.stem) for p in d.glob("[0-9][0-9][0-9][0-9].json")} if d.exists() else set()
    incompletos = {a for a in existentes if not (ler_json(d / f"{a}.json") or {}).get("completo")}
    a_coletar = sorted((set(anos) - existentes) | incompletos | set(anos[-c["anos_revisao"]:]))
    conv_ant = {r["cdMunicipio_sicor"]: r for r in csv.DictReader(io.StringIO(
        (ctx.caminho("meta", "conversao_municipios_sicor.csv").read_text(encoding="utf-8")
         if ctx.caminho("meta", "conversao_municipios_sicor.csv").exists() else "")), delimiter=";")}
    conv = dict(conv_ant)
    verificacoes, linhas, alterados = [], 0, []
    for ano in a_coletar:
        saida, val, n = _coletar_ano(ctx, s, ano, conv)
        if not saida["meses_publicados"]:
            log.info("SICOR %s: nenhum mês publicado ainda", ano)
            continue
        destino = d / f"{ano}.json"
        h_ant = hash_arquivo(destino) if destino.exists() else None
        if escrever_json(destino, saida) != h_ant:
            alterados.append(ano)
        verificacoes += val.verificacoes
        linhas += n
    # tabela de conversão de códigos (publicada e versionada)
    buf = io.StringIO()
    cols = ["cdMunicipio_sicor", "codMunicIbge_sicor", "municipio_sicor", "codigo_ibge", "municipio_ibge", "metodo"]
    w = csv.DictWriter(buf, fieldnames=cols, delimiter=";", lineterminator="\n")
    w.writeheader()
    for k in sorted(conv):
        w.writerow({c_: conv[k].get(c_, "") for c_ in cols})
    arq_conv = ctx.caminho("meta", "conversao_municipios_sicor.csv")
    arq_conv.parent.mkdir(parents=True, exist_ok=True)
    arq_conv.write_text(buf.getvalue(), encoding="utf-8")
    hashes = {f"credito/pronaf/{p.name}": hash_arquivo(p) for p in sorted(d.glob("[0-9][0-9][0-9][0-9].json"))}
    hashes.update(_reconstruir_anual(ctx))
    hashes["meta/conversao_municipios_sicor.csv"] = hash_arquivo(arq_conv)
    anual = ler_json(d / "anual.json")
    return {
        "competencia": anual["ultimo_mes"],
        "periodo_coberto": f"{anual['anos'][0]}-01 a {anual['ultimo_mes']}" if anual["anos"] else "",
        "programa": {"cdPrograma": s.pronaf, "nomePrograma": s.nome_pronaf},
        "filtro_uf": {"campo": s.filtro_uf[0], "valor": s.filtro_uf[1], "ano_como_texto": s.filtro_uf[2]},
        "consulta_aceita": s.variante,
        "anos_coletados_nesta_execucao": a_coletar,
        "anos_alterados_nesta_execucao": alterados,
        "linhas": linhas,
        "validacao": {"ok": True, "verificacoes": verificacoes},
        "arquivos": hashes,
        "metodo": f"API Olinda OData: {c['endpoint_base']}/{c['recurso_municipal']} filtrado por UF, ano e cdPrograma do Pronaf; "
                  f"conferência com {c['recurso_programas_uf']}",
    }
