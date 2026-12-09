"""Geometria municipal do Piauí pela API de Malhas v3 do IBGE.

Simplificação: usamos a qualidade "minima" da própria API (generalização topológica do
IBGE, sem frestas entre vizinhos) e arredondamos as coordenadas para 4 casas decimais
(~11 m). A versão publicada é identificada pelo hash SHA-256 do arquivo gerado.
"""
from __future__ import annotations

from urllib.parse import urlencode

from ..contexto import Contexto
from ..saida import escrever_json
from ..validacao import Validacao


def _arredondar_coords(coords, casas: int):
    if isinstance(coords, (int, float)):
        return round(float(coords), casas)
    return [_arredondar_coords(c, casas) for c in coords]


def _remover_repetidos(anel: list) -> list:
    saida = []
    for p in anel:
        if not saida or saida[-1] != p:
            saida.append(p)
    return saida


def _limpar(geom: dict, casas: int) -> dict:
    tipo = geom["type"]
    coords = _arredondar_coords(geom["coordinates"], casas)
    if tipo == "Polygon":
        coords = [_remover_repetidos(a) for a in coords]
    elif tipo == "MultiPolygon":
        coords = [[_remover_repetidos(a) for a in pol] for pol in coords]
    return {"type": tipo, "coordinates": coords}


def executar(ctx: Contexto) -> dict:
    c = ctx.cfg["malhas"]
    url = f"{c['endpoint']}?{urlencode(c['parametros'])}"
    geo = ctx.http.get_json(url)
    try:
        meta = ctx.http.get_json(c["metadados"])
    except Exception as e:  # metadados são complementares
        meta = {"erro": str(e)[:200]}
    val = Validacao("malhas")
    feats = geo.get("features", []) if isinstance(geo, dict) else []
    val.checar("formato GeoJSON", isinstance(geo, dict) and geo.get("type") == "FeatureCollection", "")
    codigos = [str(f.get("properties", {}).get("codarea", "")) for f in feats]
    val.checar("sem duplicatas", len(codigos) == len(set(codigos)), f"{len(codigos)} feições")
    faltando = sorted(set(ctx.municipios) - set(codigos))
    sobrando = sorted(set(codigos) - set(ctx.municipios))
    val.checar("chaves = municípios IBGE", not faltando and not sobrando, f"faltando {faltando[:5]} sobrando {sobrando[:5]}")
    tipos_ok = all(f.get("geometry", {}).get("type") in ("Polygon", "MultiPolygon") for f in feats)
    val.checar("geometrias poligonais", tipos_ok, "")
    val.exigir()
    casas = c.get("casas_decimais", 4)
    saida = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"cd": cd, "nm": ctx.municipios[cd]},
                "geometry": _limpar(f["geometry"], casas),
            }
            for cd, f in sorted(zip(codigos, feats), key=lambda t: t[0])
        ],
    }
    h = escrever_json(ctx.caminho("geo", "municipios-pi.geojson"), saida)
    periodo_malha = ""
    if isinstance(meta, list) and meta:
        periodo_malha = str(meta[0].get("ano") or meta[0].get("periodo") or "")
    elif isinstance(meta, dict):
        periodo_malha = str(meta.get("ano") or meta.get("periodo") or "")
    return {
        "competencia": f"malha {periodo_malha}".strip() if periodo_malha else "malha vigente na API",
        "linhas": len(saida["features"]),
        "validacao": val.resumo(),
        "arquivos": {"geo/municipios-pi.geojson": h},
        "versao": f"ibge-malha-minima-{h[:10]}",
        "metodo": f"API REST GeoJSON: GET {url}; coordenadas arredondadas a {casas} casas",
    }
