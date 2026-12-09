// Carregamento dos arquivos agregados, tipos e formatação (pt-BR).

export const BASE: string = (document.body.dataset.base ?? '/').replace(/\/?$/, '/');

/** número (inclusive 0) | null = indisponível | 'X' = suprimido pela fonte */
export type Valor = number | null | 'X';

export interface Municipio { cd: string; nm: string }
export interface Territorios {
  disponivel: boolean; motivo?: string; como_habilitar?: string; referencia_legal?: string; data_referencia?: string;
  territorios?: { cod: string; nm: string }[]; municipio_td?: Record<string, string>;
}
export interface Censo {
  periodo: string;
  m: Record<string, Record<'total' | 'familiar' | 'nao_familiar' | 'pronaf_b' | 'pronaf_v' | 'nao_pronafiano', Valor>>;
  pi: Record<string, Valor>;
}
export interface CatalogoPam {
  anos: number[]; ultimo_ano: number | null;
  culturas: { cod: string; nm: string; anos_com_producao: number; ultimo_ano_com_producao: number | null; uq_ultimo: string | null; valor_pi_ultimo: Valor }[];
}
export interface SeriePam {
  cod: string; nm: string; anos: number[]; uq: Record<string, string | null>;
  pi: { a: Valor[]; q: Valor[]; v: Valor[] };
  m: Record<string, { a: Valor[]; q: Valor[]; v: Valor[] }>;
}
export interface AnoPam {
  ano: number;
  culturas: Record<string, { nm: string; uq: string | null; pi: Valor[]; m: Record<string, Valor[]> }>;
}
export type Fin = 'cus' | 'inv' | 'com' | 'ind';
export const FINS: Fin[] = ['cus', 'inv', 'com', 'ind'];
export const NOME_FIN: Record<Fin | 'total', string> = {
  total: 'Todas as finalidades', cus: 'Custeio', inv: 'Investimento', com: 'Comercialização', ind: 'Industrialização',
};
export interface RegCredito { v: Record<Fin, (number | null)[]>; q: Record<Fin, (number | null)[]> }
export interface AnoCredito {
  ano: number; programa: { cd: string; nm: string }; meses_publicados: number[]; completo: boolean;
  m: Record<string, RegCredito>; pi: RegCredito;
}
export interface AnualCredito {
  anos: number[]; meses_publicados: Record<string, number[]>; completo: Record<string, boolean>; ultimo_mes: string | null;
  programa: { cd: string; nm: string } | null;
  m: Record<string, { v: number[]; q: number[] }>; pi: { v: number[]; q: number[] };
  pi_fin: Record<Fin, { v: number[]; q: number[] }>;
}
export interface Ipca { mes_base: string; fator_mensal: Record<string, number>; fator_anual_media: Record<string, number> }
export interface ModuloInfo {
  status: string; competencia?: string; periodo_coberto?: string; coletado_em?: string; motivo?: string; como_habilitar?: string;
  fonte_url?: string; descricao?: string; ultima_tentativa?: { em: string; ok: boolean; erro?: string };
}
export interface Manifesto { fixture: boolean; ultima_coleta_bem_sucedida: string | null; modulos: Record<string, ModuloInfo> }

const cache = new Map<string, Promise<unknown>>();

export function carregar<T>(rel: string): Promise<T | null> {
  if (!cache.has(rel)) {
    cache.set(rel, fetch(`${BASE}data/${rel}`, { cache: 'no-cache' })
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null));
  }
  return cache.get(rel) as Promise<T | null>;
}

// ---------------------------------------------------------------- formatação
const nf0 = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 0 });
const nf1 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function fmtNum(v: Valor | undefined, casas = 0): string {
  if (v === 'X') return 'suprimido';
  if (v === null || v === undefined || Number.isNaN(v)) return 'indisponível';
  return casas === 0 ? nf0.format(v) : casas === 1 ? nf1.format(v) : nf2.format(v);
}

export function fmtCompacto(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${nf1.format(v / 1e9)} bi`;
  if (a >= 1e6) return `${nf1.format(v / 1e6)} mi`;
  if (a >= 1e4) return `${nf1.format(v / 1e3)} mil`;
  return nf0.format(v);
}

export function fmtValor(v: Valor | undefined, unidade: string): string {
  if (v === 'X' || v === null || v === undefined) return fmtNum(v as Valor);
  if (unidade.startsWith('R$')) return `R$ ${fmtCompacto(v)}`;
  if (unidade === '%') return `${nf1.format(v)}%`;
  if (unidade.startsWith('Mil R$')) return `R$ ${fmtCompacto(v * 1000)}`;
  return `${fmtCompacto(v)} ${unidade}`.trim();
}

export function fmtCsv(v: Valor): string {
  if (typeof v !== 'number') return '';
  return String(Math.round(v * 100) / 100).replace('.', ',');
}

export function situacao(v: Valor | undefined): string {
  if (v === 'X') return 'suprimido pela fonte';
  if (v === null || v === undefined) return 'indisponível';
  if (v === 0) return 'zero';
  return 'informado';
}

export const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
export function competencia(c: string | null | undefined): string {
  if (!c) return '—';
  const m = /^(\d{4})-(\d{2})$/.exec(c);
  return m ? `${MESES[Number(m[2]) - 1]}/${m[1]}` : c;
}

export function dataBr(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('pt-BR', { timeZone: 'America/Fortaleza' });
}

export function soma(vals: (number | null)[]): number | null {
  let t = 0;
  for (const v of vals) {
    if (v === null) return null;
    t += v;
  }
  return t;
}

export function escapar(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);
}

export function normalizar(s: string): string {
  return s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
}
