"""Testes de interface no caminho de subdiretório do GitHub Pages (/raizes-produtivas-do-piaui/).

Pré-requisito: executar `python tests/e2e/preparar.py`, que compila dois sites:
  - www-fixture: dados FICTÍCIOS de teste (marcados como fixture, nunca publicados);
  - www-vazio:   os dados reais versionados em public/data (estado sem dados, se ainda não houve coleta).
Rodar: python -m pytest tests/e2e -q
"""
from __future__ import annotations

import csv
import functools
import http.server
import io
import os
import threading
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import Page, expect, sync_playwright

SAIDA = Path(__file__).resolve().parent.parent / "_saida"
CAMINHO = "/raizes-produtivas-do-piaui/"
CAPTURAS = SAIDA / "capturas"


def servir(raiz: Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(raiz))
    h.log_message = lambda *a, **k: None  # type: ignore[assignment]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


@pytest.fixture(scope="session")
def servidores():
    s1, u1 = servir(SAIDA / "www-fixture")
    s2, u2 = servir(SAIDA / "www-vazio")
    yield {"fixture": u1 + CAMINHO, "vazio": u2 + CAMINHO}
    s1.shutdown()
    s2.shutdown()


@pytest.fixture(scope="session")
def navegador():
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH")
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def pagina(navegador):
    ctx = navegador.new_context(viewport={"width": 1366, "height": 900}, accept_downloads=True, locale="pt-BR")
    pg = ctx.new_page()
    pg.erros = []  # type: ignore[attr-defined]
    pg.falhas_rede = []  # type: ignore[attr-defined]
    pg.on("pageerror", lambda e: pg.erros.append(str(e)))
    pg.on("console", lambda m: pg.erros.append(m.text) if m.type == "error" else None)
    pg.on("response", lambda r: pg.falhas_rede.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    yield pg
    ctx.close()


def pronto(pg: Page):
    pg.wait_for_function("document.body.dataset.painelPronto === '1'", timeout=30000)
    pg.wait_for_timeout(400)


def params(pg: Page) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(pg.url).query).items()}


def captura(pg: Page, nome: str):
    CAPTURAS.mkdir(parents=True, exist_ok=True)
    pg.screenshot(path=str(CAPTURAS / f"{nome}.png"), full_page=True)


def test_home_subcaminho_e_mapa(pagina, servidores):
    pagina.goto(servidores["fixture"])
    pronto(pagina)
    expect(pagina.locator("h1")).to_have_text("Raízes Produtivas do Piauí")
    expect(pagina.locator(".aviso.teste")).to_be_visible()                # fixture sinalizada
    n = pagina.locator(".mudou-lista > li").count()
    assert 1 <= n <= 3
    expect(pagina.locator("#mapa1 canvas")).to_be_visible()
    expect(pagina.locator("#mapa1-titulo")).to_contain_text("Participação da agricultura familiar")
    expect(pagina.locator("#mapa1-sub")).to_contain_text("%")
    expect(pagina.locator("#mapa1-legenda")).to_contain_text("Suprimido pela fonte")
    assert pagina.locator("#tabela tbody tr").count() == 224
    assert not pagina.erros, pagina.erros
    assert not [f for f in pagina.falhas_rede if "favicon" not in f], pagina.falhas_rede
    captura(pagina, "01-home-familiar")


def test_clique_no_mapa_seleciona(pagina, servidores):
    pagina.goto(servidores["fixture"])
    pronto(pagina)
    pagina.locator("#mapa1").scroll_into_view_if_needed()
    pagina.wait_for_timeout(300)
    caixa = pagina.locator("#mapa1 canvas").bounding_box()
    pagina.mouse.click(caixa["x"] + caixa["width"] * 0.43, caixa["y"] + caixa["height"] * 0.47)
    pagina.wait_for_timeout(600)
    assert "m" in params(pagina)
    expect(pagina.locator("#resumo-titulo")).to_contain_text("Município Teste")
    expect(pagina.locator("#tabela tbody tr.selecionado")).to_have_count(1)


def test_producao_cultura_busca_comparacao(pagina, servidores):
    pagina.goto(servidores["fixture"])
    pronto(pagina)
    pagina.click("#aba-producao")
    pagina.wait_for_timeout(500)
    assert params(pagina)["v"] == "producao"
    pagina.select_option("#f-cult", "90003")
    pagina.select_option("#f-ind", "q")
    pagina.wait_for_timeout(500)
    expect(pagina.locator("#mapa1-sub")).to_contain_text("Mil frutos")          # unidade original
    # busca + comparação de até três municípios
    for nome in ["Município Teste 010", "Município Teste 020", "Município Teste 030", "Município Teste 040"]:
        pagina.fill("#f-busca", nome)
        pagina.press("#f-busca", "Enter")
        pagina.wait_for_timeout(300)
        if pagina.locator("#b-comparar").is_enabled():
            pagina.click("#b-comparar")
            pagina.wait_for_timeout(300)
    expect(pagina.locator("#comparados li")).to_have_count(3)
    assert params(pagina)["cmp"] == "2200010,2200020,2200030"
    expect(pagina.locator("#b-comparar")).to_be_disabled()
    # séries de área, quantidade e valor com os municípios comparados
    expect(pagina.locator(".graficos-linha .grafico svg")).to_have_count(3)
    expect(pagina.locator("#graficos")).to_contain_text("concentram a produção")
    pagina.select_option("#f-ind", "v")
    pagina.select_option("#f-mon", "real")
    pagina.wait_for_timeout(400)
    expect(pagina.locator("#mapa1-sub")).to_contain_text("Mil R$ de out/2026")
    captura(pagina, "02-producao-comparacao")
    assert not pagina.erros, pagina.erros


def test_estados_sem_dado(pagina, servidores):
    pagina.goto(servidores["fixture"] + "?v=producao&cult=90003&ano=2024")
    pronto(pagina)
    linha = pagina.locator("#tabela tbody tr", has_text="2200007")
    expect(linha).to_contain_text("suprimido pela fonte")
    pagina.goto(servidores["fixture"] + "?v=producao&cult=90002&ano=2024")
    pronto(pagina)
    expect(pagina.locator("#tabela tbody tr", has_text="2200011")).to_contain_text("indisponível")
    pagina.goto(servidores["fixture"] + "?v=producao&cult=90004&ano=2024")
    pronto(pagina)
    expect(pagina.locator("#tabela tbody tr", has_text="2200001")).to_contain_text("zero")


def test_credito_intervalos_e_csv(pagina, servidores):
    pagina.goto(servidores["fixture"] + "?v=credito")
    pronto(pagina)
    expect(pagina.locator("#f-ano option").first).to_have_text("2026 (incompleto)")
    expect(pagina.locator("#resumo")).to_contain_text("Ano incompleto")
    pagina.select_option("#f-int", "equiv")
    pagina.wait_for_timeout(400)
    expect(pagina.locator("#mapa1-sub")).to_contain_text("jan–out/2026")
    pagina.select_option("#f-fin", "inv")
    pagina.wait_for_timeout(400)
    expect(pagina.locator("#mapa1-titulo")).to_contain_text("Investimento")
    expect(pagina.locator("#graficos .grafico svg")).to_have_count(4)
    with pagina.expect_download() as d:
        pagina.click("#b-csv")
    conteudo = Path(d.value.path()).read_bytes().decode("utf-8")
    assert conteudo.startswith("﻿")
    linhas = list(csv.reader(io.StringIO(conteudo.lstrip("﻿")), delimiter=";"))
    assert linhas[0][:6] == ["codigo_ibge", "municipio", "indicador", "unidade", "periodo", "valor"]
    assert len(linhas) == 1 + 224 + 1
    assert all(l[4] == "jan–out/2026" for l in linhas[1:])
    captura(pagina, "03-credito")


def test_dois_mapas_escala_comum(pagina, servidores):
    pagina.goto(servidores["fixture"] + "?v=credito&ind=q")
    pronto(pagina)
    pagina.check("#f-dup")
    pagina.wait_for_timeout(600)
    expect(pagina.locator("#bloco-mapa-2")).to_be_visible()
    pagina.select_option("#f-l2", "ano")
    pagina.select_option("#f-a2", "2015")
    pagina.wait_for_timeout(600)
    expect(pagina.locator("#nota-escala")).to_contain_text("Escala comum")
    assert pagina.locator("#mapa1-legenda").inner_text() == pagina.locator("#mapa2-legenda").inner_text()
    pagina.select_option("#f-l2", "familiar")
    pagina.wait_for_timeout(600)
    expect(pagina.locator("#nota-escala")).to_contain_text("Escalas independentes")
    captura(pagina, "04-dois-mapas")
    assert params(pagina)["dup"] == "1"


def test_url_compartilhavel_e_limpar(pagina, servidores):
    url = servidores["fixture"] + "?v=credito&ano=2020&ind=q&fin=cus&m=2200005&cmp=2200006,2200007"
    pagina.goto(url)
    pronto(pagina)
    assert pagina.input_value("#f-ano") == "2020"
    assert pagina.input_value("#f-fin") == "cus"
    assert pagina.input_value("#f-busca") == "Município Teste 005"
    expect(pagina.locator("#comparados li")).to_have_count(2)
    pagina.click("#b-limpar")
    pagina.wait_for_timeout(400)
    assert params(pagina) == {"v": "credito"}
    assert pagina.input_value("#f-fin") == "total"


def test_comparacao_territorial(pagina, servidores):
    pagina.goto(servidores["fixture"] + "?v=comparacao")
    pronto(pagina)
    expect(pagina.locator("#graficos")).to_contain_text("Padrões que merecem investigação")
    expect(pagina.locator("#resumo")).to_contain_text("Contratos não equivalem a agricultores")
    captura(pagina, "05-comparacao")


def test_teclado(pagina, servidores):
    pagina.goto(servidores["fixture"])
    pronto(pagina)
    pagina.focus("#aba-familiar")
    pagina.keyboard.press("ArrowRight")
    pagina.wait_for_timeout(400)
    assert params(pagina)["v"] == "producao"
    assert pagina.evaluate("document.activeElement.id") == "aba-producao"
    # seleção pela tabela com teclado
    pagina.locator("#tabela tbody .link-mun").first.focus()
    pagina.keyboard.press("Enter")
    pagina.wait_for_timeout(400)
    assert "m" in params(pagina)
    assert pagina.locator(".pular").count() == 1


def test_ficha_impressao(pagina, servidores):
    pagina.goto(servidores["fixture"] + "ficha/?m=2200005")
    pagina.wait_for_function("document.body.dataset.fichaPronta === '1'", timeout=30000)
    expect(pagina.locator("#ficha-nome")).to_have_text("Município Teste 005")
    expect(pagina.locator("header.topo")).to_have_count(0)
    expect(pagina.locator("#b-imprimir")).to_have_text("Imprimir / salvar em PDF")
    expect(pagina.locator("#ficha-corpo")).to_contain_text("suprimido")
    expect(pagina.locator("#ficha-corpo")).to_contain_text("incompleto")
    pagina.emulate_media(media="print")
    expect(pagina.locator("#b-imprimir")).to_be_hidden()
    SAIDA.mkdir(exist_ok=True)
    pagina.pdf(path=str(SAIDA / "ficha-exemplo.pdf"), format="A4")
    pagina.emulate_media(media="screen")
    captura(pagina, "06-ficha")
    assert not pagina.erros, pagina.erros


def test_paginas_textuais(pagina, servidores):
    for rel, texto in [("metodologia/", "Valores nominais e reais"), ("dados/", "Situação de cada fonte")]:
        r = pagina.goto(servidores["fixture"] + rel)
        assert r.status == 200
        expect(pagina.locator("main")).to_contain_text(texto)
    pagina.click("nav >> text=Painel")
    pronto(pagina)
    assert urlparse(pagina.url).path == CAMINHO
    assert not [f for f in pagina.falhas_rede if "favicon" not in f], pagina.falhas_rede


def test_celular(navegador, servidores):
    ctx = navegador.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    pg = ctx.new_page()
    pg.goto(servidores["fixture"] + "?v=producao")
    pronto(pg)
    assert pg.evaluate("document.getElementById('filtros').open") is False
    pg.click("#filtros > summary")
    expect(pg.locator("#f-cult")).to_be_visible()
    mapa = pg.locator("#mapa1").bounding_box()
    resumo = pg.locator("#resumo").bounding_box()
    assert resumo["y"] > mapa["y"] + mapa["height"] - 1      # empilhado
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    captura(pg, "07-celular")
    ctx.close()


def test_estado_sem_dados(pagina, servidores):
    pagina.goto(servidores["vazio"])
    pronto(pagina)
    expect(pagina.locator(".abertura .aviso")).to_contain_text("Ainda não há dados publicados")
    expect(pagina.locator("#vazio-mapas")).to_be_visible()
    expect(pagina.locator("#vazio-mapas")).to_contain_text("Como habilitar")
    expect(pagina.locator("#f-td")).to_be_disabled()
    pagina.click("#aba-credito")
    pagina.wait_for_timeout(300)
    expect(pagina.locator("#vazio-mapas")).to_contain_text("Pronaf")
    pagina.goto(servidores["vazio"] + "ficha/?m=2211001")
    expect(pagina.locator("#ficha-nome")).to_have_text("Município não encontrado")
    captura(pagina, "08-sem-dados")
    assert not pagina.erros, pagina.erros
