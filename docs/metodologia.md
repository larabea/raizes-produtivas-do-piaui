# Metodologia (resumo técnico)

A versão completa e voltada ao público está na página **Metodologia** do site (`src/pages/metodologia/index.astro`). Este resumo registra as regras implementadas no código.

- **Separação das bases.** Censo Agropecuário 2017 (fotografia), PAM (anual) e SICOR (mensal) ficam em arquivos e visões separados. A única combinação é a razão rotulada da visão “Comparação territorial”.
- **Chave canônica.** Código IBGE de 7 dígitos. Conversão do SICOR por tabela explícita (`meta/conversao_municipios_sicor.csv`).
- **Unidades.** Quantidade da PAM na unidade original da fonte, por cultura e ano; nunca somada entre culturas. O Total da PAM só tem área e valor.
- **Pronaf.** Código confirmado pelo nome do programa; somente registros desse programa; soma municipal conferida com o total estadual. Crédito rural total nunca substitui Pronaf; total estadual nunca é rateado.
- **Intervalos equivalentes.** Comparações de crédito podem usar jan–M em todos os anos, em que M é o último mês publicado. Anos incompletos são marcados.
- **Valores reais.** IPCA (SIDRA 1737/2266); fator mensal para o crédito e média anual para a PAM; mês-base = último IPCA publicado.
- **Totalização.** Soma municipal × total estadual: Censo exato; SICOR até 0,5%; PAM até 0,2% em área e quantidade. O valor da PAM é calculado pelo IBGE de forma independente no nível estadual (diferenças de até 14% observadas em 2010) e só é registrado no manifesto; o total exibido é o oficial.
- **Revisões.** A cada execução: PAM recoleta os 2 últimos anos; SICOR recoleta os 2 últimos anos e qualquer ano ainda incompleto. Partições são substituídas por inteiro (sem acúmulo de registros).
- **Idempotência.** JSON com chaves ordenadas e arredondamento fixo; a mesma versão dos dados gera os mesmos bytes (teste `test_idempotencia_e_promocao`).
- **Publicação.** Módulos validados isoladamente em diretório temporário; falha mantém a versão anterior do módulo. `pipeline.promover` confere hashes antes da troca atômica de `public/data`; o workflow só faz commit e deploy depois do build.
- **Territórios de Desenvolvimento.** Habilitados apenas com tabela versionada e verificada (ver `docs/fontes.md`, seção 7).
