"""Testes do pipeline com a fonte FALSA (tests/fonte_falsa.py).

Cobrem: parsing SIDRA/OData, validações, conversão de códigos, totalizações,
idempotência, reprocessamento de revisões, falha simulada e promoção atômica.
"""
from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

from fonte_falsa import FonteFalsa, codigo  # noqa: E402
from pipeline import promover, run, sidra  # noqa: E402
from pipeline.config import carregar_config  # noqa: E402
from pipeline.saida import ler_json  # noqa: E402

AGORA = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def cfg_teste() -> dict:
    cfg = copy.deepcopy(carregar_config())
    cfg["sicor"]["pagina"] = 1500   # força paginação
    return cfg


def rodar(tmp: Path, publicado: Path, fonte: FonteFalsa, **kw) -> int:
    return run.executar(tmp, publicado, list(run.MODULOS), set(kw.pop("simular", set())), False,
                        cfg=cfg_teste(), http=fonte, agora=kw.pop("agora", AGORA), fixture=True)


def ler_tudo(d: Path) -> dict[str, bytes]:
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file() and p.name != "manifest.json"}


@pytest.fixture(scope="module")
def primeira(tmp_path_factory):
    base = tmp_path_factory.mktemp("base")
    pub = base / "publicado"
    stg = base / "staging"
    codigo_saida = rodar(stg, pub, FonteFalsa())
    return codigo_saida, stg, base


def test_sidra_valores_especiais():
    assert sidra.interpretar_valor("-") == (0.0, "zero")
    assert sidra.interpretar_valor("X") == (None, "suprimido")
    assert sidra.interpretar_valor("...") == (None, "indisponivel")
    assert sidra.interpretar_valor("..") == (None, "indisponivel")
    assert sidra.interpretar_valor("12.5") == (12.5, "ok")
    assert sidra.interpretar_valor("0") == (0.0, "zero")


def test_url_sidra():
    u = sidra.montar_url("https://apisidra.ibge.gov.br/values", [("t", "5457"), ("n6", "in n3 22"), ("v", "216,214")])
    assert u == "https://apisidra.ibge.gov.br/values/t/5457/n6/in%20n3%2022/v/216,214"


def test_execucao_completa(primeira):
    codigo_saida, stg, _ = primeira
    assert codigo_saida == 0
    man = ler_json(stg / "meta" / "manifest.json")
    for nome in ("localidades", "malhas", "ipca", "censo", "pam", "sicor"):
        assert man["modulos"][nome]["status"] == "disponivel", nome
        assert man["modulos"][nome]["validacao"]["ok"]
    assert man["modulos"]["territorios"]["status"] == "indisponivel"
    assert man["ultima_coleta_bem_sucedida"] == "2026-12-01T12:00:00Z"


def test_geometria_e_chaves(primeira):
    _, stg, _ = primeira
    geo = ler_json(stg / "geo" / "municipios-pi.geojson")
    cds = [f["properties"]["cd"] for f in geo["features"]]
    assert len(cds) == 224 == len(set(cds))
    assert all(len(c) == 7 for c in cds)


def test_censo_codificacao(primeira):
    _, stg, _ = primeira
    c = ler_json(stg / "censo" / "2017.json")
    assert len(c["m"]) == 224
    assert c["m"][codigo(5)]["pronaf_v"] == "X"     # suprimido preservado
    r = c["m"][codigo(1)]
    assert r["total"] == r["familiar"] + r["nao_familiar"]


def test_pam_unidades_e_estados(primeira):
    _, stg, _ = primeira
    cat = ler_json(stg / "pam" / "culturas.json")
    assert cat["ultimo_ano"] == 2024
    c = {x["cod"]: x for x in cat["culturas"]}
    assert c["90003"]["uq_ultimo"] == "Mil frutos"   # unidade original preservada
    y = ler_json(stg / "pam" / "ano" / "2024.json")
    assert y["culturas"]["90003"]["m"][codigo(7)] == ["X", "X", "X"]
    assert y["culturas"]["90002"]["m"][codigo(11)] == [None, None, None]
    assert y["culturas"]["0"]["pi"][1] is None        # quantidade total não é somada
    serie = ler_json(stg / "pam" / "cultura" / "90001.json")
    assert serie["anos"] == list(range(2010, 2025))
    assert all(len(v["a"]) == 15 for v in serie["m"].values())


def test_sicor_conversao_totais_e_incompleto(primeira):
    _, stg, _ = primeira
    an = ler_json(stg / "credito" / "pronaf" / "anual.json")
    assert an["ultimo_mes"] == "2026-10"
    assert an["completo"]["2026"] is False and an["completo"]["2025"] is True
    y = ler_json(stg / "credito" / "pronaf" / "2026.json")
    assert y["pi"]["v"]["cus"][10] is None and y["pi"]["v"]["cus"][9] is not None   # nov/dez não publicados
    soma = sum(x for k in y["pi"]["v"] for x in y["pi"]["v"][k] if x)
    fonte = sum(x for x in y["pi_total_fonte_uf"]["v"] if x)
    assert abs(soma - fonte) < 1
    assert codigo(17) not in y["m"]                   # município sem Pronaf = zero (ausente)
    conv = (stg / "meta" / "conversao_municipios_sicor.csv").read_text(encoding="utf-8").splitlines()
    assert len(conv) == 1 + 224 - len([i for i in range(1, 225) if i % 17 == 0])
    assert any("6 dígitos" in l for l in conv) and any("7 dígitos" in l for l in conv)


def test_destaques(primeira):
    _, stg, _ = primeira
    d = ler_json(stg / "meta" / "destaques.json")["destaques"]
    assert 1 <= len(d) <= 3
    for x in d:
        for campo in ("periodo", "territorio", "indicador", "comparacao", "fonte"):
            assert x[campo]


def test_idempotencia_e_promocao(primeira, tmp_path):
    _, stg, base = primeira
    pub = tmp_path / "public_data"
    promover.promover(stg, pub, permitir_fixture=True)
    stg2 = tmp_path / "staging2"
    assert rodar(stg2, pub, FonteFalsa()) == 0
    assert ler_tudo(stg2) == ler_tudo(pub)          # mesma competência → mesmos bytes
    m2 = ler_json(stg2 / "meta" / "manifest.json")
    assert m2["modulos"]["pam"]["anos_coletados_nesta_execucao"] == [2023, 2024]   # apenas janela de revisão
    assert m2["modulos"]["pam"]["anos_alterados_nesta_execucao"] == []


def test_revisao_reaplicada(primeira, tmp_path):
    _, stg, _ = primeira
    pub = tmp_path / "pub"
    promover.promover(stg, pub, permitir_fixture=True)
    stg2 = tmp_path / "stg"
    assert rodar(stg2, pub, FonteFalsa(alterar_pam=True)) == 0
    m2 = ler_json(stg2 / "meta" / "manifest.json")
    assert m2["modulos"]["pam"]["anos_alterados_nesta_execucao"] == [2024]
    antes = ler_json(pub / "pam" / "ano" / "2024.json")["culturas"]["90001"]["m"][codigo(1)][2]
    depois = ler_json(stg2 / "pam" / "ano" / "2024.json")["culturas"]["90001"]["m"][codigo(1)][2]
    assert depois == antes + 1


def test_falha_preserva_ultima_versao(primeira, tmp_path):
    _, stg, _ = primeira
    pub = tmp_path / "pub"
    promover.promover(stg, pub, permitir_fixture=True)
    stg2 = tmp_path / "stg"
    cod = rodar(stg2, pub, FonteFalsa(falhar={"olinda.bcb.gov.br"}))
    assert cod == 3
    man = ler_json(stg2 / "meta" / "manifest.json")
    assert man["modulos"]["sicor"]["status"] == "disponivel"            # versão anterior mantida
    assert man["modulos"]["sicor"]["ultima_tentativa"]["ok"] is False
    assert (stg2 / "credito" / "pronaf" / "anual.json").read_bytes() == (pub / "credito" / "pronaf" / "anual.json").read_bytes()
    assert promover.verificar(stg2) == ["manifesto marcado como fixture de teste – não pode ser publicado"]


def test_falha_total_sem_versao_anterior(tmp_path):
    cod = rodar(tmp_path / "stg", tmp_path / "vazio", FonteFalsa(), simular={"todos"})
    assert cod == 4
    man = ler_json(tmp_path / "stg" / "meta" / "manifest.json")
    assert man["modulos"]["pam"]["status"] == "indisponivel"
    assert "como_habilitar" in man["modulos"]["pam"]


def test_promocao_recusa_arquivo_corrompido(primeira, tmp_path):
    _, stg, _ = primeira
    import shutil
    copia = tmp_path / "c"
    shutil.copytree(stg, copia)
    man = json.loads((copia / "meta" / "manifest.json").read_text())
    man["fixture"] = False
    (copia / "meta" / "manifest.json").write_text(json.dumps(man))
    (copia / "censo" / "2017.json").write_text("{}")
    destino = tmp_path / "pub"
    destino.mkdir()
    (destino / "marcador").write_text("versão anterior")
    with pytest.raises(SystemExit):
        promover.promover(copia, destino)
    assert (destino / "marcador").read_text() == "versão anterior"


def test_estado_inicial(tmp_path):
    run.estado_inicial(tmp_path)
    man = ler_json(tmp_path / "meta" / "manifest.json")
    assert all(m["status"] == "indisponivel" and m["como_habilitar"] for m in man["modulos"].values())


def test_sicor_reduz_pagina_quando_fonte_recusa(primeira, tmp_path):
    _, stg, _ = primeira
    pub = tmp_path / "pub"
    promover.promover(stg, pub, permitir_fixture=True)
    stg2 = tmp_path / "stg"
    assert rodar(stg2, pub, FonteFalsa(recusar_paginas_grandes=True)) == 0
    man = ler_json(stg2 / "meta" / "manifest.json")
    assert man["modulos"]["sicor"]["status"] == "disponivel"
    assert man["modulos"]["sicor"]["consulta_aceita"]["pagina"] <= 1000
    assert (stg2 / "credito" / "pronaf" / "anual.json").read_bytes() == (pub / "credito" / "pronaf" / "anual.json").read_bytes()


def test_sicor_divide_por_mes_quando_ano_falha(primeira, tmp_path):
    _, stg, _ = primeira
    pub = tmp_path / "pub"
    promover.promover(stg, pub, permitir_fixture=True)
    stg2 = tmp_path / "stg"
    assert rodar(stg2, pub, FonteFalsa(exigir_mes=True)) == 0
    man = ler_json(stg2 / "meta" / "manifest.json")
    assert man["modulos"]["sicor"]["consulta_aceita"]["divisao"] == "mes"
    assert (stg2 / "credito" / "pronaf" / "anual.json").read_bytes() == (pub / "credito" / "pronaf" / "anual.json").read_bytes()
