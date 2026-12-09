// Cálculo das camadas (valores por município) a partir dos dados agregados.
import {
  FINS, MESES, NOME_FIN,
  type AnoCredito, type Censo, type Fin, type Ipca, type SeriePam, type Valor,
} from './dados';

export type Visao = 'familiar' | 'producao' | 'credito' | 'comparacao';

export interface Camada {
  chave: string;
  titulo: string;
  unidade: string;
  periodo: string;
  fonte: string;
  urlFonte: string;
  paleta: 'oliva' | 'ocre' | 'petroleo';
  valores: Map<string, Valor>;
  total: Valor;
  aditivo: boolean;
  casas: number;
  aviso?: string;
}

export const FONTES = {
  censo: { nome: 'IBGE – Censo Agropecuário 2017, tabela 6778', url: 'https://sidra.ibge.gov.br/tabela/6778' },
  pam: { nome: 'IBGE – Produção Agrícola Municipal, tabela 5457', url: 'https://sidra.ibge.gov.br/tabela/5457' },
  sicor: { nome: 'BCB – SICOR, Matriz de Dados do Crédito Rural', url: 'https://dadosabertos.bcb.gov.br/dataset/matrizdadoscreditorural' },
};

export const INDICADORES: Record<Visao, { id: string; nome: string }[]> = {
  familiar: [
    { id: 'pct', nome: 'Participação da agricultura familiar (%)' },
    { id: 'fam', nome: 'Estabelecimentos familiares' },
    { id: 'total', nome: 'Total de estabelecimentos' },
  ],
  producao: [
    { id: 'v', nome: 'Valor da produção' },
    { id: 'a', nome: 'Área colhida' },
    { id: 'q', nome: 'Quantidade produzida' },
  ],
  credito: [
    { id: 'v', nome: 'Valor contratado' },
    { id: 'q', nome: 'Número de contratos' },
  ],
  comparacao: [
    { id: 'q100', nome: 'Contratos do Pronaf por 100 estabelecimentos familiares' },
    { id: 'vfam', nome: 'Valor do Pronaf por estabelecimento familiar' },
  ],
};

function razao(a: Valor, b: Valor, mult = 1): Valor {
  if (a === 'X' || b === 'X') return 'X';
  if (a === null || b === null || b === 0) return null;
  return (a / b) * mult;
}

export function camadaFamiliar(censo: Censo, ind: string): Camada {
  const valores = new Map<string, Valor>();
  for (const [cd, r] of Object.entries(censo.m)) {
    valores.set(cd, ind === 'pct' ? razao(r.familiar, r.total, 100) : ind === 'fam' ? r.familiar : r.total);
  }
  const pi = censo.pi as Record<string, Valor>;
  const unidade = ind === 'pct' ? '%' : 'estabelecimentos';
  return {
    chave: `familiar:${ind}`,
    titulo: ind === 'pct' ? 'Participação da agricultura familiar no total de estabelecimentos'
      : ind === 'fam' ? 'Estabelecimentos da agricultura familiar' : 'Total de estabelecimentos agropecuários',
    unidade, periodo: `Censo Agropecuário ${censo.periodo}`, fonte: FONTES.censo.nome, urlFonte: FONTES.censo.url,
    paleta: 'oliva', valores, total: ind === 'pct' ? razao(pi.familiar, pi.total, 100) : ind === 'fam' ? pi.familiar : pi.total,
    aditivo: ind !== 'pct', casas: ind === 'pct' ? 1 : 0,
  };
}

export function unidadeProducao(serie: SeriePam, ano: number, ind: string, mon: string, ipca: Ipca | null): string {
  if (ind === 'a') return 'ha';
  if (ind === 'q') return serie.uq[String(ano)] ?? 'unidade da fonte';
  return mon === 'real' && ipca ? `Mil R$ de ${competenciaCurta(ipca.mes_base)}` : 'Mil R$ correntes';
}

function competenciaCurta(c: string): string {
  const [a, m] = c.split('-');
  return `${MESES[Number(m) - 1]}/${a}`;
}

export function fatorPam(ano: number, mon: string, ipca: Ipca | null): number | null {
  if (mon !== 'real') return 1;
  return ipca?.fator_anual_media[String(ano)] ?? null;
}

export function camadaProducao(serie: SeriePam, ano: number, ind: 'a' | 'q' | 'v', mon: string, ipca: Ipca | null, municipios: string[]): Camada {
  const i = serie.anos.indexOf(ano);
  const f = ind === 'v' ? fatorPam(ano, mon, ipca) : 1;
  const ajustar = (x: Valor): Valor => (typeof x === 'number' ? (f === null ? null : x * f) : x);
  const valores = new Map<string, Valor>();
  if (i >= 0) {
    // município ausente na série = zero em todos os anos ("-" na fonte)
    for (const cd of municipios) valores.set(cd, serie.m[cd] ? ajustar(serie.m[cd][ind][i]) : 0);
  }
  const nomeInd = INDICADORES.producao.find((x) => x.id === ind)!.nome;
  return {
    chave: `producao:${serie.cod}:${ind}:${mon}`,
    titulo: `${nomeInd} – ${serie.nm}`,
    unidade: unidadeProducao(serie, ano, ind, mon, ipca),
    periodo: String(ano), fonte: FONTES.pam.nome, urlFonte: FONTES.pam.url, paleta: 'ocre',
    valores, total: i >= 0 ? ajustar(serie.pi[ind][i]) : null,
    aditivo: true, casas: 0,
    aviso: ind === 'v' && mon === 'real' && f === null ? 'Deflator indisponível para este ano.' : undefined,
  };
}

/** Meses considerados: ano inteiro publicado ou o intervalo equivalente jan–M. */
export function mesesDoRecorte(dado: AnoCredito, intervalo: string, mesLimite: number): number[] {
  const pub = dado.meses_publicados;
  return intervalo === 'equiv' ? pub.filter((m) => m <= mesLimite) : pub;
}

export function totalCredito(reg: AnoCredito['pi'] | undefined, ano: number, meses: number[], ind: 'v' | 'q', fin: Fin | 'total',
  mon: string, ipca: Ipca | null): number | null {
  const fins = fin === 'total' ? FINS : [fin];
  let t = 0;
  for (const m of meses) {
    const fator = ind === 'v' && mon === 'real' ? ipca?.fator_mensal[`${ano}-${String(m).padStart(2, '0')}`] : 1;
    if (fator === undefined) return null;
    for (const k of fins) {
      const x = reg ? reg[ind][k][m - 1] : 0;
      if (x === null || x === undefined) return null;
      t += x * fator;
    }
  }
  return t;
}

export function rotuloIntervalo(dado: AnoCredito, meses: number[]): string {
  if (!meses.length) return `${dado.ano} (sem meses publicados)`;
  const ult = meses[meses.length - 1];
  return meses.length === 12 ? String(dado.ano) : `${MESES[0]}–${MESES[ult - 1]}/${dado.ano}`;
}

export function unidadeCredito(ind: string, mon: string, ipca: Ipca | null): string {
  if (ind === 'q') return 'contratos';
  return mon === 'real' && ipca ? `R$ de ${competenciaCurta(ipca.mes_base)}` : 'R$ correntes';
}

export function camadaCredito(dado: AnoCredito, ind: 'v' | 'q', fin: Fin | 'total', intervalo: string, mesLimite: number,
  mon: string, ipca: Ipca | null, municipios: string[]): Camada {
  const meses = mesesDoRecorte(dado, intervalo, mesLimite);
  const valores = new Map<string, Valor>();
  for (const cd of municipios) valores.set(cd, totalCredito(dado.m[cd], dado.ano, meses, ind, fin, mon, ipca));
  const periodo = rotuloIntervalo(dado, meses);
  return {
    chave: `credito:${ind}:${fin}:${mon}:${intervalo}`,
    titulo: `${ind === 'v' ? 'Valor contratado' : 'Contratos'} do Pronaf – ${NOME_FIN[fin]}`,
    unidade: unidadeCredito(ind, mon, ipca), periodo, fonte: FONTES.sicor.nome, urlFonte: FONTES.sicor.url, paleta: 'oliva',
    valores, total: totalCredito(dado.pi, dado.ano, meses, ind, fin, mon, ipca), aditivo: true, casas: ind === 'v' ? 2 : 0,
    aviso: !dado.completo && intervalo === 'ano'
      ? `Ano incompleto: dados publicados até ${MESES[Math.max(...dado.meses_publicados) - 1]}/${dado.ano}. Para comparar anos, use o intervalo equivalente.`
      : undefined,
  };
}

export function camadaComparacao(censo: Censo, dado: AnoCredito, ind: string, intervalo: string, mesLimite: number,
  mon: string, ipca: Ipca | null): Camada {
  const meses = mesesDoRecorte(dado, intervalo, mesLimite);
  const valores = new Map<string, Valor>();
  const comp = (fam: Valor, reg: AnoCredito['pi'] | undefined): Valor => {
    const x = totalCredito(reg, dado.ano, meses, ind === 'q100' ? 'q' : 'v', 'total', mon, ipca);
    return razao(x, fam, ind === 'q100' ? 100 : 1);
  };
  for (const [cd, r] of Object.entries(censo.m)) valores.set(cd, comp(r.familiar, dado.m[cd]));
  return {
    chave: `comparacao:${ind}:${mon}:${intervalo}`,
    titulo: ind === 'q100' ? 'Contratos do Pronaf por 100 estabelecimentos familiares' : 'Valor do Pronaf por estabelecimento familiar',
    unidade: ind === 'q100' ? 'contratos por 100 estab.' : unidadeCredito('v', mon, ipca),
    periodo: `${rotuloIntervalo(dado, meses)} ÷ Censo ${censo.periodo}`,
    fonte: `${FONTES.sicor.nome}; ${FONTES.censo.nome}`, urlFonte: FONTES.sicor.url, paleta: 'petroleo',
    valores, total: comp((censo.pi as Record<string, Valor>).familiar, dado.pi), aditivo: false, casas: 1,
    aviso: 'Razão entre contratos de crédito (fluxo anual) e estabelecimentos do Censo 2017 (estoque). Contratos não equivalem a agricultores atendidos.',
  };
}
