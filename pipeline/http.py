"""Cliente HTTP com tentativas limitadas, espera progressiva, cache em disco
e intervalo mínimo entre requisições para respeitar os limites das fontes."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import requests

log = logging.getLogger("pipeline.http")


class FonteIndisponivel(RuntimeError):
    """A fonte não respondeu com sucesso após todas as tentativas."""


class RequisicaoInvalida(RuntimeError):
    """A fonte recusou a requisição (erro 4xx que não deve ser repetido)."""

    def __init__(self, msg: str, status: int):
        super().__init__(msg)
        self.status = status


class ClienteHttp:
    def __init__(self, cfg_http: dict, user_agent: str, dir_cache: Path | None = None):
        self.timeout = cfg_http.get("timeout_segundos", 60)
        self.max_tentativas = cfg_http.get("max_tentativas", 4)
        self.espera_inicial = cfg_http.get("espera_inicial_segundos", 2)
        self.fator = cfg_http.get("fator_espera", 2.0)
        self.espera_maxima = cfg_http.get("espera_maxima_segundos", 60)
        self.intervalo = cfg_http.get("intervalo_minimo_entre_requisicoes", 1.0)
        self.cache_segundos = cfg_http.get("cache_horas", 0) * 3600
        self.dir_cache = dir_cache
        self.sessao = requests.Session()
        self.sessao.headers.update({"User-Agent": user_agent, "Accept": "application/json"})
        self._ultima = 0.0

    # ------------------------------------------------------------------ cache
    def _arquivo_cache(self, url: str) -> Path | None:
        if not self.dir_cache or self.cache_segundos <= 0:
            return None
        chave = hashlib.sha256(url.encode()).hexdigest()[:32]
        return self.dir_cache / f"{chave}.json"

    def _ler_cache(self, url: str) -> Any | None:
        arq = self._arquivo_cache(url)
        if arq and arq.exists() and time.time() - arq.stat().st_mtime < self.cache_segundos:
            log.info("cache: %s", url)
            return json.loads(arq.read_text(encoding="utf-8"))
        return None

    def _gravar_cache(self, url: str, dados: Any) -> None:
        arq = self._arquivo_cache(url)
        if arq:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    # ---------------------------------------------------------------- request
    def get_json(self, url: str, usar_cache: bool = True) -> Any:
        if usar_cache:
            em_cache = self._ler_cache(url)
            if em_cache is not None:
                return em_cache
        espera = self.espera_inicial
        ultimo_erro: str = ""
        for tentativa in range(1, self.max_tentativas + 1):
            decorrido = time.monotonic() - self._ultima
            if decorrido < self.intervalo:
                time.sleep(self.intervalo - decorrido)
            self._ultima = time.monotonic()
            try:
                log.info("GET (%d/%d) %s", tentativa, self.max_tentativas, url)
                r = self.sessao.get(url, timeout=self.timeout)
                if r.status_code == 200:
                    dados = r.json()
                    self._gravar_cache(url, dados)
                    return dados
                if r.status_code in (429, 500, 502, 503, 504):
                    ultimo_erro = f"HTTP {r.status_code}: {r.text[:200]!r}"
                    retry_after = r.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        espera = max(espera, min(int(retry_after), self.espera_maxima))
                else:
                    raise RequisicaoInvalida(
                        f"HTTP {r.status_code} em {url}: {r.text[:300]}", r.status_code
                    )
            except (requests.ConnectionError, requests.Timeout, ValueError) as e:
                ultimo_erro = f"{type(e).__name__}: {e}"[:300]
            if tentativa < self.max_tentativas:
                log.warning("falha (%s); nova tentativa em %.0fs", ultimo_erro, espera)
                time.sleep(espera)
                espera = min(espera * self.fator, self.espera_maxima)
        raise FonteIndisponivel(f"{ultimo_erro} – fonte indisponível após {self.max_tentativas} tentativas: {url}")
