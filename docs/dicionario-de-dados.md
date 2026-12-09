# Dicionário de dados

Arquivos em `public/data/` (publicados em `https://USUARIO.github.io/REPOSITORIO/data/`). Todos em JSON
UTF-8, gerados de forma determinística (chaves ordenadas). Convenção de valores:

| Valor | Significado |
|---|---|
| número (inclusive `0`) | valor informado; `0` = zero (“-” no SIDRA ou ausência de contratos) |
| `null` | indisponível (“...”/“..” no SIDRA, mês ainda não publicado) |
| `"X"` | suprimido pela fonte para evitar identificação |

Códigos de município: código IBGE de 7 dígitos (texto).

## meta/manifest.json
| Campo | Descrição |
|---|---|
| `gerado_em` | data/hora (UTC) da execução que gerou o pacote |
| `ultima_coleta_bem_sucedida` | data/hora da coleta válida mais recente |
| `fixture` | `true` apenas em dados fictícios de teste (o promotor recusa publicar) |
| `modulos.<nome>.status` | `disponivel` ou `indisponivel` |
| `.competencia`, `.periodo_coberto` | referência temporal dos dados |
| `.coletado_em`, `.dados_alterados_em` | última coleta válida; última vez em que os dados mudaram |
| `.linhas` | registros lidos da fonte na execução |
| `.validacao` | `ok` e lista de verificações (`nome`, `ok`, `detalhe`) |
| `.arquivos` | caminho → SHA-256 de cada arquivo do módulo |
| `.metodo` | endpoint e forma de coleta |
| `.motivo`, `.como_habilitar` | presentes quando o módulo está indisponível |
| `.ultima_tentativa` | `em`, `ok`, `erro` da execução mais recente |

## meta/destaques.json
`destaques[]`: `id`, `titulo`, `texto`, `periodo`, `territorio`, `indicador`, `comparacao`, `fonte`, `link`.

## meta/conversao_municipios_sicor.csv
Separador `;`. `cdMunicipio_sicor`, `codMunicIbge_sicor`, `municipio_sicor`, `codigo_ibge`, `municipio_ibge`, `metodo`.

## geo/municipios.json
Lista de `{cd, nm}`.

## geo/municipios-pi.geojson
FeatureCollection com `properties.cd` e `properties.nm`.

## geo/territorios.json
`disponivel`; se falso, `motivo` e `como_habilitar`; se verdadeiro, `referencia_legal`, `data_referencia`, `url_fonte`, `territorios[] {cod, nm}`, `municipio_td {cd: cod}`.

## censo/2017.json
`m[cd]` e `pi` com `total`, `familiar`, `nao_familiar`, `pronaf_b`, `pronaf_v`, `nao_pronafiano` (estabelecimentos).

## pam/culturas.json
`anos`, `ultimo_ano`, `culturas[] {cod, nm, anos_com_producao, ultimo_ano_com_producao, uq_ultimo, valor_pi_ultimo}`. `cod = "0"` é o Total (área e valor apenas).

## pam/ano/{ano}.json
`culturas[cod] = {nm, uq, pi: [a, q, v], m: {cd: [a, q, v]}}` em que `a` = área colhida (ha), `q` = quantidade (unidade `uq`), `v` = valor da produção (mil R$ correntes). Municípios ausentes = `[0, 0, 0]`. Culturas sem produção no estado no ano são omitidas.

## pam/cultura/{cod}.json
Série por cultura: `anos[]`, `uq {ano: unidade}`, `pi {a[], q[], v[]}`, `m {cd: {a[], q[], v[]}}` (arrays alinhados a `anos`; municípios ausentes = zero em todos os anos).

## credito/pronaf/{ano}.json
`programa {cd, nm}`, `meses_publicados[]`, `completo`, `m[cd]` e `pi` com `v` (R$ correntes) e `q` (contratos), cada um com `cus`, `inv`, `com`, `ind` (custeio, investimento, comercialização, industrialização) em arrays de 12 meses. `pi_total_fonte_uf` = total estadual do recurso de controle. Municípios ausentes = zero contratos.

## credito/pronaf/anual.json
`anos[]`, `meses_publicados`, `completo`, `ultimo_mes`, `m[cd] {v[], q[]}`, `pi {v[], q[]}`, `pi_fin[finalidade] {v[], q[]}` (somas nominais dos meses publicados).

## ipca/ipca.json
`mes_base`, `indice_base`, `indice {AAAA-MM}`, `fator_mensal {AAAA-MM}` = I(base)/I(mês), `fator_anual_media {AAAA}` = I(base)/média anual.

## CSV baixado no painel
Separador `;`, decimal com vírgula, UTF-8 com BOM (abre corretamente no Excel em português). Colunas: `codigo_ibge;municipio;indicador;unidade;periodo;valor;situacao;fonte;url_fonte`. A última linha é o total ou valor do território selecionado.
