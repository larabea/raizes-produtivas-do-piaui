<div align="center">

# Raízes Produtivas do Piauí

**Monitor da agricultura familiar, da produção agrícola municipal e do crédito Pronaf nos 224 municípios do Piauí**

[![Painel](https://img.shields.io/badge/painel-larabea.github.io-4f7a3a?style=flat-square)](https://larabea.github.io/raizes-produtivas-do-piaui/)
[![Dados](https://img.shields.io/badge/dados-IBGE%20%C2%B7%20Banco%20Central-a0783c?style=flat-square)](https://larabea.github.io/raizes-produtivas-do-piaui/dados/)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-6b6b6b?style=flat-square)](LICENSE)

### [Acessar o painel →](https://larabea.github.io/raizes-produtivas-do-piaui/)

</div>

## Sobre

O **Raízes Produtivas do Piauí** reúne em um só lugar três retratos do campo piauiense, município por município:

- **quem produz:** o peso da agricultura familiar entre os estabelecimentos agropecuários (Censo Agropecuário 2017);
- **o que se produz:** área colhida, quantidade e valor de cada lavoura, de 2010 até o ano mais recente (Produção Agrícola Municipal);
- **quanto crédito chega:** contratos e valores do Pronaf por mês, programa e finalidade, de 2013 até o mês mais recente publicado (SICOR/Banco Central).

Todos os números vêm de fontes públicas oficiais do **IBGE** e do **Banco Central**, coletadas e validadas automaticamente. Valores ausentes ou sigilosos não são estimados.

Projeto independente de **Lara Beatriz de Carvalho Silva**. Não é publicação oficial do governo e não tem vínculo com as instituições produtoras dos dados.

## O que o painel oferece

**Páginas:** Painel · Metodologia · Dados e fontes.

O **Painel** tem quatro abas:

| Aba | O que mostra |
|---|---|
| **Agricultura familiar** | número de estabelecimentos agropecuários e participação da agricultura familiar (Pronaf B, Pronaf V e não Pronaf) por município |
| **Produção municipal** | área colhida, quantidade e valor da produção de cada lavoura temporária e permanente, em valores correntes ou corrigidos pela inflação |
| **Crédito Pronaf** | contratos e valor contratado por município, mês, programa e finalidade (custeio, investimento, comercialização, industrialização) |
| **Comparação territorial** | relação entre a participação da agricultura familiar e a intensidade do crédito Pronaf, com uma lista de padrões que merecem investigação |

**Recursos**

- **Mapa interativo** dos municípios: clique para selecionar e veja os destaques do recorte.
- **Filtros** de período, abrangência, indicador e busca por município.
- **Comparação** de municípios e de **dois mapas lado a lado**, com escolha do ano do segundo mapa.
- **Tabela acessível por teclado** como alternativa ao mapa.
- **Baixar CSV do recorte**, **Copiar link** da visão escolhida e **Limpar filtros**.
- **Valores reais**, corrigidos pelo IPCA até o mês mais recente publicado.
- **Arquivos abertos:** todos os dados agregados podem ser baixados em JSON na página [Dados e fontes](https://larabea.github.io/raizes-produtivas-do-piaui/dados/).

## Cobertura dos dados

| Módulo | Fonte | Período | Situação |
|---|---|---|---|
| Agricultura familiar | IBGE, Censo Agropecuário 2017 (SIDRA 6778) | referência 2016–2017 | disponível |
| Produção Agrícola Municipal | IBGE, PAM (SIDRA 5457) | 2010 até o ano mais recente publicado | disponível |
| Crédito Pronaf | Banco Central, SICOR (API Olinda) | janeiro de 2013 até o mês mais recente publicado | disponível |
| Inflação | IBGE, IPCA (SIDRA 1737) | série mensal | disponível |
| Municípios e malha | IBGE, Localidades e Malhas | 224 municípios | disponível |
| Territórios de Desenvolvimento | Governo do Estado do Piauí | — | **desativado:** a composição municipal ainda não foi verificada na fonte oficial (ver seção 6) |

A página [Dados e fontes](https://larabea.github.io/raizes-produtivas-do-piaui/dados/) mostra, para cada módulo, a data da última coleta, o número de linhas e o resultado das verificações de validação.

## Como ler os números

- **As três fontes têm datas diferentes:** o Censo retrata 2017, a PAM é anual e o crédito é mensal.
- **Contratos não são agricultores.** Uma pessoa pode ter vários contratos no mesmo ano.
- **O crédito é atribuído ao município do cadastro**, que pode não ser o mesmo do estabelecimento.
- **A PAM é estimativa** de agentes locais do IBGE e pode ser revisada.
- **Lavouras diferentes não são somadas em quantidade**, porque as unidades mudam (toneladas, mil frutos etc.).
- **Na comparação territorial**, a razão entre crédito anual e estabelecimentos de 2017 é um ponto de partida para investigação, não prova de exclusão.
- **Mês sem registro de crédito** conta como zero contratos; mês ainda não publicado aparece como indisponível.

Fórmulas e regras completas em [Metodologia](https://larabea.github.io/raizes-produtivas-do-piaui/metodologia/).

## Tecnologia

| Camada | Ferramentas |
|---|---|
| Site estático | [Astro](https://astro.build/) + TypeScript |
| Mapas | [MapLibre GL JS](https://maplibre.org/) com malha local do IBGE, sem token nem provedor comercial |
| Gráficos | [Apache ECharts](https://echarts.apache.org/) |
| Dados | Python + [DuckDB](https://duckdb.org/) para ingestão, validação e agregação |
| Automação e hospedagem | GitHub Actions + GitHub Pages |

Sem servidor próprio, banco de dados, login, serviços pagos ou credenciais: todas as fontes são públicas e sem chave.

## Atualização automática

O workflow **Atualizar dados** roda às **terças e sextas, às 07h23** (horário de Brasília), e também sob demanda:

1. coleta e valida cada fonte em uma área de preparação, com tentativas limitadas e espera progressiva, respeitando os limites das fontes;
2. confere a integridade e promove os dados para `public/data`;
3. compila o site e só então faz commit dos dados e publica;
4. se uma fonte falhar, aquele módulo mantém a última versão válida, a execução é marcada como falha para avisar a mantenedora, e o restante é publicado normalmente. Se nada for obtido, nada é publicado.

Quando a fonte não publicou nada novo, os arquivos de dados não mudam (a geração é determinística) e só o manifesto registra a verificação.

Para forçar uma atualização: *Actions → Atualizar dados → Run workflow* (deixe "Módulos" em branco para coletar tudo).

## Qualidade e testes

- **Pipeline** testado com uma fonte fictícia, sem rede, incluindo simulação de fonte fora do ar.
- **Interface** testada com Playwright no subcaminho do GitHub Pages: mapa, filtros, comparação, CSV e impressão.
- **Proteção contra dados de teste:** a fonte fictícia ("Município Teste NNN", "Cultura Teste A") gera um manifesto marcado `fixture: true`; o site exibe um alerta e o promotor se recusa a publicar.
- **Validação a cada coleta:** cobertura dos 224 municípios, chaves, unidades e consistência de cada módulo.

## Estrutura do repositório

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

- [Node.js 22 LTS](https://nodejs.org) (22.23.4 ou mais recente)
- [Python 3.12](https://www.python.org) (marque *Add python.exe to PATH*)
- [Git](https://git-scm.com)
- [VS Code](https://code.visualstudio.com) (opcional): *Arquivo → Abrir pasta*

```powershell
git clone https://github.com/larabea/raizes-produtivas-do-piaui.git
cd raizes-produtivas-do-piaui
npm ci
npm run dev
```

Abra o endereço mostrado (normalmente `http://localhost:4321/raizes-produtivas-do-piaui/`). O site local simula o subcaminho do GitHub Pages.

Versão de produção:

```powershell
npm run build
npm run preview
```

## 2. Atualizar os dados no seu computador

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m pipeline.run          # coleta e valida em data\staging, partindo de public\data
python -m pipeline.promover     # confere hashes e substitui public\data de forma atômica
npm run build
```

| Opção | Efeito |
|---|---|
| `python -m pipeline.run --modulos pam sicor` | coleta só alguns módulos |
| `python -m pipeline.run --simular-falha sicor` | simula fonte fora do ar (o módulo mantém a última versão válida) |

Códigos de saída: `0` tudo certo; `3` falha parcial (dados anteriores preservados); `4` nenhum dado válido.

Se o PowerShell bloquear a ativação do ambiente virtual, rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 3. Publicar em outra conta do GitHub

1. Crie um repositório **público** chamado `raizes-produtivas-do-piaui`, sem README.
2. Na pasta do projeto:

   ```powershell
   git init -b main
   git add .
   git commit -m "Primeira versão"
   git remote add origin https://github.com/SEU_USUARIO/raizes-produtivas-do-piaui.git
   git push -u origin main
   ```

3. Em *Settings → Pages → Build and deployment*, escolha *Source: GitHub Actions*.
4. Em *Settings → Actions → General → Workflow permissions*, marque *Read and write permissions* (o workflow de atualização faz commit de `public/data`).
5. Em *Actions*, abra **Publicar no GitHub Pages** e clique em *Run workflow*.

O site fica em `https://SEU_USUARIO.github.io/raizes-produtivas-do-piaui/`. `BASE_PATH` e `SITE_URL` são obtidos automaticamente pelo `actions/configure-pages`, então o site funciona mesmo com outro nome de repositório.

## 4. Primeira coleta

Em *Actions → Atualizar dados → Run workflow*, deixe "Módulos" em branco. A partir daí, as atualizações seguem o calendário automático descrito acima.

## 5. Testes

```powershell
pip install -r requirements-dev.txt
python -m pytest tests/test_pipeline.py -q   # pipeline com fonte fictícia, sem rede
python -m playwright install chromium
python tests/e2e/preparar.py                  # compila sites de teste no subcaminho do Pages
python -m pytest tests/e2e -q                 # interface: mapa, filtros, comparação, CSV, impressão
```

## 6. Habilitar o filtro por Território de Desenvolvimento

O filtro fica desativado até que a composição dos territórios seja conferida na fonte oficial. Para ativá-lo:

1. Transcreva a composição municipal do texto legal vigente do Estado do Piauí para `config/territorios_desenvolvimento.csv` (modelo: `territorios_desenvolvimento.modelo.csv`).
2. Crie `config/territorios_desenvolvimento.meta.toml` a partir do modelo, com referência legal, data, URL oficial e quem verificou.
3. Rode **Atualizar dados**. O pipeline confere a cobertura dos 224 municípios, duplicidades e nomes antes de habilitar o filtro.

## Documentação

- [Fontes](docs/fontes.md): endpoints, parâmetros, unidades, paginação e autenticação
- [Dicionário de dados](docs/dicionario-de-dados.md): formato de cada arquivo publicado
- [Metodologia](docs/metodologia.md): regras implementadas
- [Licenças e atribuições](docs/licencas-e-atribuicoes.md)

## Como citar

SILVA, Lara Beatriz de Carvalho. **Raízes Produtivas do Piauí**: monitor da agricultura familiar, da produção municipal e do crédito Pronaf. [*S. l.*]: [*s. n.*], 2026. Painel de dados. Disponível em: https://larabea.github.io/raizes-produtivas-do-piaui/. Acesso em: 12 dez. 2026. Dados: IBGE e Banco Central do Brasil (SICOR).

## Licença

Código sob licença [MIT](LICENSE). Dados do IBGE: informação pública (citar "Fonte: IBGE", com pesquisa e tabela). Dados do Banco Central (SICOR): licença ODbL; os arquivos derivados de crédito seguem a mesma licença. Bibliotecas e fontes tipográficas sob suas próprias licenças: Astro, MapLibre GL JS, Apache ECharts, DuckDB, Source Sans 3 e Source Serif 4. Ver [docs/licencas-e-atribuicoes.md](docs/licencas-e-atribuicoes.md).

