// Ficha municipal para impressão (sem menu nem controles na versão impressa).
import {
  BASE, carregar, competencia, escapar, fmtCompacto, fmtNum, MESES,
  type AnoCredito, type AnoPam, type AnualCredito, type CatalogoPam, type Censo, type Ipca, type Manifesto, type Municipio, type Valor,
} from './dados';
import { linhas } from './graficos';
import { totalCredito } from './indicadores';

const $ = (id: string) => document.getElementById(id)!;

function secao(titulo: string, html: string) {
  return `<section><h2>${escapar(titulo)}</h2>${html}</section>`;
}
const indisp = (motivo: string) => `<p class="estado-vazio">${escapar(motivo)}</p>`;
const pct = (a: Valor, b: Valor) => (typeof a === 'number' && typeof b === 'number' && b > 0 ? `${fmtNum((100 * a) / b, 1)}%` : '—');

async function iniciar() {
  $('b-imprimir').addEventListener('click', () => window.print());
  $('ficha-data').textContent = new Date().toLocaleDateString('pt-BR');
  const cd = new URLSearchParams(location.search).get('m') ?? '';
  const mans = await carregar<Manifesto>('meta/manifest.json');
  const ok = (n: string) => mans?.modulos[n]?.status === 'disponivel';
  const se = <T,>(c: boolean, rel: string) => (c ? carregar<T>(rel) : Promise.resolve(null));
  const [municipios, censo, cat, ipca, anual] = await Promise.all([
    se<Municipio[]>(ok('localidades'), 'geo/municipios.json'), se<Censo>(ok('censo'), 'censo/2017.json'),
    se<CatalogoPam>(ok('pam'), 'pam/culturas.json'), se<Ipca>(ok('ipca'), 'ipca/ipca.json'), se<AnualCredito>(ok('sicor'), 'credito/pronaf/anual.json'),
  ]);
  const mun = municipios?.find((m) => m.cd === cd);
  if (!mun) {
    $('ficha-nome').textContent = 'Município não encontrado';
    $('ficha-corpo').innerHTML = indisp(municipios ? 'Informe um código IBGE de 7 dígitos válido no endereço (ex.: ?m=2211001) ou abra a ficha a partir do painel.' : 'A lista de municípios ainda não foi publicada.');
    return;
  }
  document.title = `${mun.nm} – ficha municipal · Raízes Produtivas do Piauí`;
  $('ficha-nome').textContent = mun.nm;
  $('ficha-cod').textContent = `Código IBGE ${mun.cd} · Piauí`;
  (document.getElementById('l-voltar') as HTMLAnchorElement).href = `${BASE}?m=${mun.cd}#painel`;
  const partes: string[] = [];

  // Agricultura familiar
  const r = censo?.m[cd];
  if (r) {
    const linhasT = [
      ['Total de estabelecimentos agropecuários', r.total, ''],
      ['Agricultura familiar', r.familiar, pct(r.familiar, r.total)],
      ['  Pronaf B', r.pronaf_b, pct(r.pronaf_b, r.total)],
      ['  Pronaf V', r.pronaf_v, pct(r.pronaf_v, r.total)],
      ['  Familiar não pronafiano', r.nao_pronafiano, pct(r.nao_pronafiano, r.total)],
      ['Não familiar', r.nao_familiar, pct(r.nao_familiar, r.total)],
    ] as [string, Valor, string][];
    partes.push(secao(`Agricultura familiar – Censo Agropecuário ${censo!.periodo}`,
      `<table><thead><tr><th>Tipologia</th><th class="num">Estabelecimentos</th><th class="num">% do total</th></tr></thead><tbody>${linhasT.map(([n, v, p]) => `<tr><td>${escapar(n)}</td><td class="num">${fmtNum(v)}</td><td class="num">${p}</td></tr>`).join('')}</tbody></table>
      <p class="nota">Participação no Piauí: ${pct((censo!.pi as Record<string, Valor>).familiar, (censo!.pi as Record<string, Valor>).total)} dos estabelecimentos são familiares. Referência: 1/10/2016 a 30/9/2017. "Suprimido" indica sigilo estatístico na fonte.</p>`));
  } else partes.push(secao('Agricultura familiar', indisp(mans?.modulos.censo?.motivo ?? 'Dados do Censo Agropecuário indisponíveis.')));

  // Culturas relevantes
  const ult = cat?.ultimo_ano;
  const anoPam = ult ? await carregar<AnoPam>(`pam/ano/${ult}.json`) : null;
  if (anoPam) {
    const lista = Object.entries(anoPam.culturas).filter(([k]) => k !== '0')
      .map(([k, c]) => ({ k, nm: c.nm, uq: c.uq, t: c.m[cd] ?? [0, 0, 0], pi: c.pi }))
      .filter((x) => x.t.some((v) => v !== 0))
      .sort((a, b) => (typeof b.t[2] === 'number' ? b.t[2] : -1) - (typeof a.t[2] === 'number' ? a.t[2] : -1)).slice(0, 10);
    const f = ipca?.fator_anual_media[String(ult)];
    partes.push(secao(`Culturas relevantes – Produção Agrícola Municipal ${ult}`, lista.length
      ? `<table><thead><tr><th>Cultura</th><th class="num">Área colhida (ha)</th><th class="num">Quantidade</th><th>Unidade</th><th class="num">Valor (mil R$ correntes)</th><th class="num">% do valor no PI</th></tr></thead><tbody>${lista.map((x) => `<tr><td>${escapar(x.nm)}</td><td class="num">${fmtNum(x.t[0])}</td><td class="num">${fmtNum(x.t[1])}</td><td>${escapar(x.uq ?? '')}</td><td class="num">${fmtNum(x.t[2])}</td><td class="num">${pct(x.t[2], x.pi[2])}</td></tr>`).join('')}</tbody></table>
         <p class="nota">Até 10 culturas com maior valor da produção no município. Quantidades mantêm a unidade original de cada produto e não são somadas entre culturas. ${f ? `Em valores reais (IPCA, R$ de ${competencia(ipca!.mes_base)}), multiplique por ${fmtNum(f, 2)}.` : ''} A PAM cobre a produção municipal total, não apenas a agricultura familiar.</p>`
      : indisp('Nenhuma lavoura com produção registrada no ano.')));
  } else partes.push(secao('Culturas relevantes', indisp(mans?.modulos.pam?.motivo ?? 'Dados da PAM indisponíveis.')));

  // Crédito Pronaf
  if (anual?.anos.length) {
    const anos = await Promise.all(anual.anos.map((a) => carregar<AnoCredito>(`credito/pronaf/${a}.json`)));
    const linhasC = anos.filter((a): a is AnoCredito => !!a).map((a) => {
      const meses = a.meses_publicados;
      const reg = a.m[cd];
      return { ano: a.ano, completo: a.completo, ult: Math.max(...meses), v: totalCredito(reg, a.ano, meses, 'v', 'total', 'nominal', ipca),
        vr: ipca ? totalCredito(reg, a.ano, meses, 'v', 'total', 'real', ipca) : null, q: totalCredito(reg, a.ano, meses, 'q', 'total', 'nominal', ipca) };
    });
    partes.push(secao(`Histórico do crédito Pronaf – ${anual.anos[0]} a ${competencia(anual.ultimo_mes)}`,
      `<div class="grafico" id="g-credito"></div>
       <table><thead><tr><th>Ano</th><th class="num">Valor contratado (R$ correntes)</th><th class="num">Valor real${ipca ? ` (R$ de ${competencia(ipca.mes_base)})` : ''}</th><th class="num">Contratos</th></tr></thead><tbody>${linhasC.map((l) => `<tr><td>${l.ano}${l.completo ? '' : ` (jan–${MESES[l.ult - 1]}, incompleto)`}</td><td class="num">${fmtNum(l.v, 2)}</td><td class="num">${l.vr === null ? '—' : fmtNum(l.vr, 2)}</td><td class="num">${fmtNum(l.q)}</td></tr>`).join('')}</tbody></table>
       <p class="nota">Geografia: município de registro da operação no SICOR (BCB), programa ${escapar(anual.programa?.nm ?? 'Pronaf')} (código ${escapar(anual.programa?.cd ?? '')}). Número de contratos não equivale a número de agricultores. Zero indica ausência de contratos registrados no período.</p>`));
    partes.push(`<script type="application/json" id="dados-credito">${JSON.stringify(linhasC)}</script>`);
  } else partes.push(secao('Crédito Pronaf', indisp(mans?.modulos.sicor?.motivo ?? 'Dados do SICOR indisponíveis.')));

  partes.push(secao('Limitações', `<ul>
    <li>O Censo Agropecuário é uma fotografia de 2017; a PAM é anual; o crédito é mensal. As bases não são somadas entre si.</li>
    <li>A PAM estima a produção de todas as propriedades do município, familiares ou não.</li>
    <li>Valores reais usam o IPCA (IBGE): média anual para a PAM e índice mensal para o crédito.</li>
    <li>Consulte a página Metodologia do site para definições e regras de validação.</li></ul>`));
  $('ficha-corpo').innerHTML = partes.join('');
  const dadosC = document.getElementById('dados-credito');
  const g = document.getElementById('g-credito');
  if (dadosC && g) {
    const ls = JSON.parse(dadosC.textContent ?? '[]') as { ano: number; v: number | null; vr: number | null; completo: boolean }[];
    linhas(g, 'Valor contratado do Pronaf por ano no município', ls.map((l) => `${l.ano}${l.completo ? '' : '*'}`), [
      { nome: 'R$ correntes', dados: ls.map((l) => l.v), cor: '#5f6b2a' },
      ...(ipca ? [{ nome: `R$ de ${competencia(ipca.mes_base)} (IPCA)`, dados: ls.map((l) => l.vr), cor: '#0f4c5c', tracejado: true }] : []),
    ], 'R$', { fmt: fmtCompacto });
  }
  document.body.dataset.fichaPronta = '1';
}

void iniciar();
