# Fontes de dados

Configuração executável correspondente: [`config/fontes.toml`](../config/fontes.toml).
Nenhuma fonte exige chave, token ou cadastro; por isso não há segredos no GitHub Actions nem `.env`.
Todas as requisições passam por `pipeline/http.py`: até 5 tentativas, espera progressiva
(3 s, 6 s, 12 s, 24 s; teto de 60 s), respeito a `Retry-After`, intervalo mínimo de 1 s entre
requisições e cache local opcional de 20 h (desligado no GitHub Actions com `--sem-cache`).

Estado da verificação: os metadados abaixo foram conferidos na documentação e nos endpoints de
metadados oficiais em 08/12/2026. O ambiente em que o pacote foi gerado **não tinha acesso de rede
às APIs** (IBGE e BCB recusados pelo proxy), por isso nenhum dado foi baixado nem publicado ainda;
a primeira coleta real acontece no workflow “Atualizar dados”.

## 1. IBGE – Localidades (municípios)

| Item | Valor |
|---|---|
| Documentação | https://servicodados.ibge.gov.br/api/docs/localidades |
| Endpoint | `GET https://servicodados.ibge.gov.br/api/v1/localidades/estados/22/municipios` |
| Campos usados | `id` (código IBGE de 7 dígitos), `nome` |
| Paginação | não há (lista completa) |
| Autenticação | nenhuma |
| Validação | 224 municípios, sem duplicatas, códigos de 7 dígitos iniciados por 22 |

## 2. IBGE – Malhas geográficas v3

| Item | Valor |
|---|---|
| Documentação | https://servicodados.ibge.gov.br/api/docs/malhas?versao=3 |
| Endpoint | `GET https://servicodados.ibge.gov.br/api/v3/malhas/estados/22?formato=application/vnd.geo+json&qualidade=minima&intrarregiao=municipio` |
| Metadados | `GET https://servicodados.ibge.gov.br/api/v3/malhas/estados/22/metadados` |
| Campo-chave | `properties.codarea` (código IBGE de 7 dígitos) |
| Simplificação | qualidade `minima` (generalização do IBGE) + coordenadas com 4 casas decimais |
| Versão | hash SHA-256 do GeoJSON publicado (`versao` no manifesto) |
| Autenticação | nenhuma |

## 3. IBGE – Produção Agrícola Municipal (SIDRA 5457)

| Item | Valor |
|---|---|
| Documentação | https://apisidra.ibge.gov.br/home/ajuda · metadados: https://servicodados.ibge.gov.br/api/v3/agregados/5457/metadados |
| Períodos | `GET https://servicodados.ibge.gov.br/api/v3/agregados/5457/periodos` (série anual 1974–2025 nos metadados consultados) |
| Endpoint municipal | `GET https://apisidra.ibge.gov.br/values/t/5457/n6/in%20n3%2022/v/216,214,215/p/{ano}/c782/all` |
| Endpoint estadual | `GET https://apisidra.ibge.gov.br/values/t/5457/n3/22/v/216,214,215/p/{ano}/c782/all` |
| Variáveis | 216 Área colhida (Hectares); 214 Quantidade produzida (unidade da resposta, campo `MN`); 215 Valor da produção (Mil Reais a partir de 1994) |
| Classificação | 782 Produto das lavouras temporárias e permanentes (85 produtos + Total = 0) |
| Recorte | 2010 até o último ano publicado; os 2 últimos anos são recoletados a cada execução |
| Limite | a API SIDRA aceita até 100 mil valores por consulta; cada consulta anual tem cerca de 224 × 3 × 86 ≈ 58 mil |
| Autenticação | nenhuma |

Variáveis também disponíveis mas não usadas: 8331 (área plantada), 112 (rendimento médio) e os percentuais 1008331, 1000216, 1000215.

## 4. IBGE – Censo Agropecuário 2017 (SIDRA 6778)

| Item | Valor |
|---|---|
| Tabela | 6778 – Número de estabelecimentos agropecuários, por tipologia, existência de energia elétrica, condição do produtor em relação às terras, residência da pessoa que dirige, grupos de atividade econômica e grupos de área total |
| Documentação | https://sidra.ibge.gov.br/tabela/6778 · metadados: https://servicodados.ibge.gov.br/api/v3/agregados/6778/metadados |
| Endpoint municipal | `GET https://apisidra.ibge.gov.br/values/t/6778/n6/in%20n3%2022/v/183/p/2017/c829/46302,46303,46304,46305,46306,46307/c309/10969/c218/46502/c12553/46523/c12517/113601/c220/110085` |
| Variável | 183 Número de estabelecimentos agropecuários (Unidades) |
| Classificação 829 (Tipologia) | 46302 Total; 46303 Agricultura familiar – não; 46304 Agricultura familiar – sim; 46305 Pronaf B; 46306 Pronaf V; 46307 Agricultura familiar – não pronafiano |
| Demais classificações | fixadas no Total (10969, 46502, 46523, 113601, 110085) |
| Autenticação | nenhuma |

## 5. IBGE – IPCA (SIDRA 1737)

| Item | Valor |
|---|---|
| Endpoint | `GET https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/2266/p/all` |
| Variável | 2266 IPCA – número-índice (dezembro de 1993 = 100) |
| Uso | deflator mensal (crédito) e média anual (PAM); mês-base = último mês publicado |

## 6. Banco Central – Matriz de Dados do Crédito Rural (SICOR), API Olinda OData v2

| Item | Valor |
|---|---|
| Conjunto | https://dadosabertos.bcb.gov.br/dataset/matrizdadoscreditorural (licença ODbL; periodicidade mensal; desde 2013) |
| Base OData | `https://olinda.bcb.gov.br/olinda/servico/SICOR/versao/v2/odata/` (`$metadata` lista 17 recursos) |
| Recurso municipal | `CusteioInvestimentoComercialIndustrialSemFiltros` – campos `cdEstado, nomeUF, cdMunicipio, Municipio, codMunicIbge, MesEmissao, AnoEmissao, cdPrograma, cdSubPrograma, cdFonteRecurso, Atividade, Qtd/Vl Custeio, Investimento, Comercializacao, Industrializacao, AreaCusteio, AreaInvestimento` |
| Cruzamento município × período × programa × finalidade | **sim, no mesmo registro** deste recurso |
| Recurso de controle | `ProgramaSubprogramaRegiaoUF` – `cdPrograma, nomePrograma, cdSubPrograma, nomeSubPrograma, MesEmissao, AnoEmissao, Qtd/Vl por finalidade` por UF |
| Consulta | `…/CusteioInvestimentoComercialIndustrialSemFiltros?$format=json&$filter=<UF> and AnoEmissao eq '<ano>' and cdPrograma eq '<código Pronaf>'&$select=…&$orderby=MesEmissao,cdMunicipio&$top=10000&$skip=<n>` |
| Paginação | `$top` (5 000) e `$skip` só a partir da 2ª página. Na coleta real de 09/12/2026 a API respondeu HTTP 500 (“Erro desconhecido”) às consultas anuais paginadas; se isso ocorrer, o pipeline tenta página de 1 000 e depois divide a consulta por mês (`MesEmissao`, formato detectado automaticamente). A variante aceita fica no manifesto (`consulta_aceita`) |
| Código do Pronaf | não fixado: resolvido a cada execução em `ProgramaSubprogramaRegiaoUF` pelo `nomePrograma` contendo “PRONAF”; precisa ser único |
| Representação da UF e do ano | detectada empiricamente na primeira consulta (`nomeUF eq 'PI'`, `cdEstado eq 'PI'`… e ano como texto ou número) e registrada no manifesto (`filtro_uf`) |
| Conversão de códigos | `cdMunicipio` (código do BCB) → código IBGE de 7 dígitos via `codMunicIbge` (7 ou 6 dígitos) ou, na falta, nome normalizado; tabela publicada em `public/data/meta/conversao_municipios_sicor.csv` |
| Totalização | soma municipal mensal do Pronaf = total do Pronaf no PI em `ProgramaSubprogramaRegiaoUF` (tolerância 0,5%) |
| Autenticação | nenhuma |

Outros recursos com município (`CusteioMunicipioProduto`, `InvestMunicipioProduto`) trazem produto, mas
não quantidade de contratos; por isso não são usados para o Pronaf municipal.

## 7. Territórios de Desenvolvimento do Piauí

Não há API oficial. A composição precisa ser transcrita do texto legal vigente do Estado do Piauí
para `config/territorios_desenvolvimento.csv`, com metadados em
`config/territorios_desenvolvimento.meta.toml` (modelos `*.modelo.*` na mesma pasta). Enquanto isso não
for feito e verificado, o filtro territorial fica desabilitado no site.
