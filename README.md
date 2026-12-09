# Raízes Produtivas do Piauí

Monitor da agricultura familiar, da produção municipal e do crédito Pronaf.

Site estático (Astro + TypeScript, MapLibre GL JS, Apache ECharts) com pipeline de dados em Python + DuckDB, publicado no GitHub Pages e atualizado pelo GitHub Actions. Cobre os 224 municípios do Piauí com dados oficiais do IBGE e do Banco Central. Projeto independente de Lara Beatriz de Carvalho Silva.

> **Estado inicial do pacote:** o projeto foi gerado em um ambiente sem acesso às APIs do IBGE e do Banco Central. Por isso `public/data/` contém apenas o manifesto, e todos os módulos aparecem como **indisponíveis** até a primeira execução do workflow **Atualizar dados** (passo 4 abaixo). Nenhum dado foi inventado.

## Estrutura

```
config/                 fontes.toml (endpoints, parâmetros, unidades) e modelos dos Territórios de Desenvolvimento
pipeline/               ingestão, validação (DuckDB), agregação, destaques, manifesto e promoção atômica
  modulos/              localidades, malhas, territorios, ipca, censo, pam, sicor
public/data/            dados agregados publicados (versionados; atualizados pelo Actions)
src/                    site Astro: páginas, estilos e scripts do painel, mapa, gráficos e ficha
tests/                  testes do pipeline (fonte fictícia) e de interface (Playwright)
docs/                   fontes, dicionário de dados, metodologia, licenças
.github/workflows/      atualizar-dados.yml, deploy.yml, testes.yml
```

## 1. Rodar localmente no Windows

Instale:
- **Node.js 22 LTS** (22.23.4 ou mais recente) – https://nodejs.org
- **Python 3.12** – https://www.python.org (marque “Add python.exe to PATH”)
- **Git** – https://git-scm.com
- **VS Code** (opcional) – abra a pasta descompactada com *Arquivo → Abrir pasta*.

No terminal do VS Code (PowerShell), dentro da pasta do projeto:

```powershell
npm ci
npm run dev
```

Abra o endereço mostrado (normalmente `http://localhost:4321/raizes-produtivas-do-piaui/`). O site local simula o subcaminho do GitHub Pages.

Para gerar a versão de produção e visualizá-la:

```powershell
npm run build
npm run preview
```

## 2. Atualizar os dados manualmente (no seu computador)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pipeline.run          # coleta e valida em data\staging, partindo de public\data
python -m pipeline.promover     # confere hashes e substitui public\data de forma atômica
npm run build
```

Opções úteis:
- `python -m pipeline.run --modulos pam sicor` – só alguns módulos.
- `python -m pipeline.run --simular-falha sicor` – simula a fonte fora do ar (o módulo mantém a última versão válida; código de saída 3).
- Códigos de saída: `0` tudo certo; `3` falha parcial (dados anteriores preservados); `4` nenhum dado válido.

Se o PowerShell bloquear a ativação do ambiente virtual, rode uma vez:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 3. Publicar no GitHub Pages

1. Crie um repositório **público** chamado `raizes-produtivas-do-piaui` (sem README, para não conflitar).
2. Na pasta do projeto:
   ```powershell
   git init -b main
   git add .
   git commit -m "Primeira versão"
   git remote add origin https://github.com/SEU_USUARIO/raizes-produtivas-do-piaui.git
   git push -u origin main
   ```
3. No GitHub: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
4. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions** (o workflow de atualização faz commit de `public/data`).
5. Em **Actions**, abra **Publicar no GitHub Pages** e clique em **Run workflow** (o push inicial já dispara uma execução; repita se ela rodou antes do passo 3).

O endereço publicado é `https://SEU_USUARIO.github.io/raizes-produtivas-do-piaui/`. Ele também aparece em **Settings → Pages** e no resumo da execução do workflow (job `deploy`, link do ambiente `github-pages`). O `BASE_PATH` e o `SITE_URL` são obtidos automaticamente pelo `actions/configure-pages`, então o site funciona mesmo se você der outro nome ao repositório.

## 4. Primeira coleta e atualização automática

Em **Actions → Atualizar dados → Run workflow** (deixe “Módulos” em branco). O workflow:

1. coleta e valida cada fonte em `data/staging` (tentativas limitadas, espera progressiva, limites das fontes respeitados);
2. confere a integridade e promove os dados para `public/data`;
3. compila o site; só então faz commit dos dados e chama o deploy;
4. se uma fonte falhar, o módulo afetado mantém a última versão válida, a execução é marcada como falha (para você ser avisado) e o restante é publicado normalmente; se nada for obtido, nada é publicado.

A execução agendada roda às terças e sextas, 07h23 (horário de Brasília). Se a fonte não publicou dados novos, os arquivos de dados não mudam (a geração é determinística) e apenas o manifesto registra a verificação. Todas as fontes são públicas e sem chave: não há segredos a configurar.

## 5. Testes

```powershell
pip install -r requirements-dev.txt
python -m pytest tests/test_pipeline.py -q       # pipeline com fonte fictícia, sem rede
python -m playwright install chromium
python tests/e2e/preparar.py                      # compila sites de teste no subcaminho do Pages
python -m pytest tests/e2e -q                     # interface: mapa, filtros, comparação, CSV, impressão
```

Os testes usam uma fonte **fictícia** (`tests/fonte_falsa.py`, “Município Teste NNN”, “Cultura Teste A”) que nunca é publicada: o manifesto gerado é marcado `fixture: true`, o site exibe um alerta e o promotor recusa publicar.

## 6. Habilitar o filtro por Território de Desenvolvimento

Transcreva a composição municipal do texto legal vigente do Estado do Piauí para `config/territorios_desenvolvimento.csv` (modelo: `territorios_desenvolvimento.modelo.csv`) e crie `config/territorios_desenvolvimento.meta.toml` a partir do modelo, com referência legal, data, URL oficial e quem verificou. Rode **Atualizar dados**. O pipeline confere cobertura dos 224 municípios, duplicidades e nomes antes de habilitar o filtro.

## Documentação

- [docs/fontes.md](docs/fontes.md) – endpoints, parâmetros, unidades, paginação e autenticação
- [docs/dicionario-de-dados.md](docs/dicionario-de-dados.md) – formato de cada arquivo publicado
- [docs/metodologia.md](docs/metodologia.md) – regras implementadas
- [docs/licencas-e-atribuicoes.md](docs/licencas-e-atribuicoes.md)

## Licença

Código: MIT. Dados: conforme cada fonte (IBGE; Banco Central sob ODbL). Ver `docs/licencas-e-atribuicoes.md`.
