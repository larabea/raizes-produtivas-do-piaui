"""Montagem de consultas e interpretação das respostas da API SIDRA (apisidra.ibge.gov.br).

Formato da resposta (documentado em https://apisidra.ibge.gov.br/home/ajuda): lista JSON
em que o primeiro elemento é o cabeçalho, mapeando chaves (NC, NN, MC, MN, V, D1C, D1N...)
para os rótulos das dimensões. Os valores chegam como texto e podem conter símbolos
especiais do IBGE:
  "-"   zero absoluto, não resultante de arredondamento
  "0"   zero resultante de arredondamento de um valor positivo
  ".."  não se aplica dado numérico
  "..." dado numérico não disponível
  "X"   dado numérico omitido a fim de evitar a individualização da informação
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

ZERO = "zero"
OK = "ok"
INDISPONIVEL = "indisponivel"
SUPRIMIDO = "suprimido"


def montar_url(base: str, partes: list[tuple[str, str]]) -> str:
    """partes: [("t", "5457"), ("n6", "in n3 22"), ...]"""
    caminho = "/".join(f"{k}/{quote(v, safe=',')}" for k, v in partes)
    return f"{base.rstrip('/')}/{caminho}"


def interpretar_valor(bruto: str | None) -> tuple[float | None, str]:
    if bruto is None:
        return None, INDISPONIVEL
    s = str(bruto).strip()
    if s == "-":
        return 0.0, ZERO
    if s.upper() == "X":
        return None, SUPRIMIDO
    if s in ("..", "...", ""):
        return None, INDISPONIVEL
    try:
        v = float(s)
    except ValueError:
        return None, INDISPONIVEL
    return v, (ZERO if v == 0 else OK)


@dataclass
class LinhaSidra:
    territorio: str
    territorio_nome: str
    variavel: str
    periodo: str
    categoria: str | None
    categoria_nome: str | None
    unidade: str
    valor: float | None
    situacao: str
    bruto: str


def _localizar(cabecalho: dict, prefixo: str) -> str | None:
    for chave, rotulo in cabecalho.items():
        if chave.startswith("D") and chave.endswith("C") and str(rotulo).startswith(prefixo):
            return chave
    return None


def parsear(
    resposta: list[dict],
    prefixo_territorio: str = "Município",
    prefixo_categoria: str | None = None,
) -> list[LinhaSidra]:
    if not isinstance(resposta, list) or len(resposta) < 1:
        raise ValueError("Resposta SIDRA vazia ou em formato inesperado")
    cab = resposta[0]
    k_terr = _localizar(cab, prefixo_territorio) or _localizar(cab, "Brasil") or _localizar(cab, "Unidade da Federação")
    k_var = _localizar(cab, "Variável")
    k_per = _localizar(cab, "Ano") or _localizar(cab, "Mês")
    if not (k_terr and k_var and k_per):
        raise ValueError(f"Cabeçalho SIDRA sem dimensões esperadas: {cab}")
    conhecidas = {k_terr, k_var, k_per}
    if prefixo_categoria:
        k_cat = _localizar(cab, prefixo_categoria)
        if not k_cat:
            raise ValueError(f"Cabeçalho SIDRA sem a classificação '{prefixo_categoria}': {cab}")
    else:
        k_cat = next(
            (k for k in sorted(cab) if k.startswith("D") and k.endswith("C") and k not in conhecidas),
            None,
        )
    linhas: list[LinhaSidra] = []
    for r in resposta[1:]:
        valor, situacao = interpretar_valor(r.get("V"))
        linhas.append(
            LinhaSidra(
                territorio=str(r[k_terr]),
                territorio_nome=str(r.get(k_terr[:-1] + "N", "")),
                variavel=str(r[k_var]),
                periodo=str(r[k_per]),
                categoria=str(r[k_cat]) if k_cat else None,
                categoria_nome=str(r.get(k_cat[:-1] + "N", "")) if k_cat else None,
                unidade=str(r.get("MN", "")),
                valor=valor,
                situacao=situacao,
                bruto=str(r.get("V")),
            )
        )
    return linhas
