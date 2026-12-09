// Leitura dos dados publicados durante o build (páginas estáticas).
import fs from 'node:fs';
import path from 'node:path';

// DADOS_DIR permite compilar com outro diretório de dados (usado só nos testes automatizados).
const DIR = process.env.DADOS_DIR ? path.resolve(process.env.DADOS_DIR) : path.resolve(process.cwd(), 'public', 'data');

export function lerJson<T>(rel: string, padrao: T): T {
  try {
    return JSON.parse(fs.readFileSync(path.join(DIR, rel), 'utf-8')) as T;
  } catch {
    return padrao;
  }
}

export interface ModuloManifesto {
  status: 'disponivel' | 'indisponivel' | 'pendente';
  descricao?: string;
  fonte_url?: string;
  competencia?: string;
  periodo_coberto?: string;
  coletado_em?: string;
  dados_alterados_em?: string;
  linhas?: number;
  metodo?: string;
  motivo?: string;
  como_habilitar?: string;
  versao?: string;
  programa?: { cdPrograma: string; nomePrograma: string };
  validacao?: { ok: boolean; verificacoes: { nome: string; ok: boolean; detalhe: string }[] };
  arquivos?: Record<string, string>;
  ultima_tentativa?: { em: string; ok: boolean; erro?: string };
}

export interface Manifesto {
  projeto: string;
  fixture: boolean;
  gerado_em: string | null;
  ultima_coleta_bem_sucedida: string | null;
  modulos: Record<string, ModuloManifesto>;
}

export interface Destaque {
  id: string; titulo: string; texto: string; periodo: string; territorio: string;
  indicador: string; comparacao: string; fonte: string; link?: string;
}

export const manifesto = (): Manifesto =>
  lerJson<Manifesto>('meta/manifest.json', {
    projeto: 'Raízes Produtivas do Piauí', fixture: false, gerado_em: null, ultima_coleta_bem_sucedida: null, modulos: {},
  });

export const destaques = (): Destaque[] => lerJson<{ destaques: Destaque[] }>('meta/destaques.json', { destaques: [] }).destaques;

export function dataBr(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('pt-BR', { timeZone: 'America/Fortaleza', day: '2-digit', month: '2-digit', year: 'numeric' });
}

const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
export function competenciaBr(c?: string | null): string {
  if (!c) return '—';
  const m = /^(\d{4})-(\d{2})$/.exec(c);
  return m ? `${MESES[Number(m[2]) - 1]}/${m[1]}` : c;
}

export function arquivosPublicados(): { rel: string; bytes: number }[] {
  const saida: { rel: string; bytes: number }[] = [];
  const andar = (d: string) => {
    if (!fs.existsSync(d)) return;
    for (const n of fs.readdirSync(d).sort()) {
      const p = path.join(d, n);
      if (fs.statSync(p).isDirectory()) andar(p);
      else saida.push({ rel: path.relative(DIR, p).split(path.sep).join('/'), bytes: fs.statSync(p).size });
    }
  };
  andar(DIR);
  return saida;
}
