// Painel coordenado: filtros (salvos na URL), mapas, resumo territorial, gráficos e tabela.
import {
  BASE, carregar, competencia, escapar, fmtCompacto, fmtCsv, fmtNum, fmtValor, normalizar, situacao, MESES, NOME_FIN,
  type AnoCredito, type AnualCredito, type CatalogoPam, type Censo, type Fin, type Ipca, type Manifesto, type Municipio,
  type SeriePam, type Territorios, type Valor,
} from './dados';
import { MapaCoropletico, PALETAS, legendaHtml, quebrasQuantis } from './mapa';
import { CORES_SERIES, barrasEmpilhadas, barrasHorizontais, descartarTodos, dispersao, linhas, type Serie } from './graficos';
import {
  INDICADORES, camadaComparacao, camadaCredito, camadaFamiliar, camadaProducao, fatorPam, mesesDoRecorte, totalCredito,
  unidadeCredito, unidadeProducao, type Camada, type Visao,
} from './indicadores';

// ------------------------------------------------------------------ estado
interface Estado {
  v: Visao; ano: number | null; cult: string | null; ind: string; mon: 'nominal' | 'real'; fin: Fin | 'total';
  int: 'ano' | 'equiv'; td: string | null; m: string | null; cmp: string[]; dup: boolean; l2: string; a2: number | null;
}
const VISOES: Visao[] = ['familiar', 'producao', 'credito', 'comparacao'];
const MODULO_DA_VISAO: Record<Visao, string[]> = {
  familiar: ['censo'], producao: ['pam'], credito: ['sicor'], comparacao: ['censo', 'sicor'],
};
const padrao = (v: Visao = 'familiar'): Estado => ({
  v, ano: null, cult: null, ind: INDICADORES[v][0].id, mon: 'nominal', fin: 'total', int: 'ano', td: null, m: null, cmp: [], dup: false, l2: 'ano', a2: null,
});

function lerUrl(): Estado {
  const p = new URLSearchParams(location.search);
  const v = (VISOES.includes(p.get('v') as Visao) ? p.get('v') : 'familiar') as Visao;
  const e = padrao(v);
  const num = (k: string) => (p.get(k) && /^\d{4}$/.test(p.get(k)!) ? Number(p.get(k)) : null);
  e.ano = num('ano');
  e.a2 = num('a2');
  e.cult = p.get('cult');
  if (p.get('ind')) e.ind = p.get('ind')!;
  if (p.get('mon') === 'real') e.mon = 'real';
  if (['cus', 'inv', 'com', 'ind'].includes(p.get('fin') ?? '')) e.fin = p.get('fin') as Fin;
  if (p.get('int') === 'equiv') e.int = 'equiv';
  e.td = p.get('td');
  e.m = p.get('m') && /^\d{7}$/.test(p.get('m')!) ? p.get('m') : null;
  e.cmp = (p.get('cmp') ?? '').split(',').filter((x) => /^\d{7}$/.test(x)).slice(0, 3);
  e.dup = p.get('dup') === '1';
  if (p.get('l2')) e.l2 = p.get('l2')!;
  return e;
}

function escreverUrl() {
  const p = new URLSearchParams();
  const d = padrao(estado.v);
  if (estado.v !== 'familiar') p.set('v', estado.v);
  const anosV = anosDaVisao(estado.v);
  if (estado.ano !== null && estado.v !== 'familiar' && estado.ano !== anosV[anosV.length - 1]) p.set('ano', String(estado.ano));
  if (estado.v === 'producao' && estado.cult) p.set('cult', estado.cult);
  if (estado.ind !== d.ind) p.set('ind', estado.ind);
  if (estado.mon !== 'nominal') p.set('mon', estado.mon);
  if (estado.fin !== 'total' && estado.v === 'credito') p.set('fin', estado.fin);
  if (estado.int !== 'ano' && (estado.v === 'credito' || estado.v === 'comparacao')) p.set('int', estado.int);
  if (estado.td) p.set('td', estado.td);
  if (estado.m) p.set('m', estado.m);
  if (estado.cmp.length) p.set('cmp', estado.cmp.join(','));
  if (estado.dup) {
    p.set('dup', '1');
    p.set('l2', estado.l2);
    if (estado.a2 !== null) p.set('a2', String(estado.a2));
  }
  const q = p.toString();
  history.replaceState(null, '', `${location.pathname}${q ? `?${q}` : ''}${location.hash}`);
}

let estado = lerUrl();

// ------------------------------------------------------------------ dados
interface Dados {
  manifesto: Manifesto | null; municipios: Municipio[]; nomes: Map<string, string>;
  geo: GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, { cd: string; nm: string }> | null;
  territorios: Territorios | null; censo: Censo | null; catalogo: CatalogoPam | null; ipca: Ipca | null; anual: AnualCredito | null;
}
let D: Dados;
const creditoAnos = new Map<number, AnoCredito>();

async function anoCredito(ano: number): Promise<AnoCredito | null> {
  if (!creditoAnos.has(ano)) {
    const x = await carregar<AnoCredito>(`credito/pronaf/${ano}.json`);
    if (!x) return null;
    creditoAnos.set(ano, x);
  }
  return creditoAnos.get(ano)!;
}
async function todosAnosCredito(): Promise<AnoCredito[]> {
  const anos = D.anual?.anos ?? [];
  const lista = await Promise.all(anos.map(anoCredito));
  return lista.filter((x): x is AnoCredito => !!x);
}
const seriePam = (cod: string) => carregar<SeriePam>(`pam/cultura/${cod}.json`);

function visaoDisponivel(v: Visao): boolean {
  if (!D.geo || !D.municipios.length) return false;
  if (v === 'familiar') return !!D.censo;
  if (v === 'producao') return !!D.catalogo && !!D.catalogo.culturas.length;
  if (v === 'credito') return !!D.anual && !!D.anual.anos.length;
  return !!D.censo && !!D.anual && !!D.anual.anos.length;
}
const mesLimite = (): number => (D.anual?.ultimo_mes ? Number(D.anual.ultimo_mes.slice(5)) : 12);

// ------------------------------------------------------------------ DOM
const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
const el = {
  abas: Array.from(document.querySelectorAll<HTMLButtonElement>('.abas [role="tab"]')),
  filtros: $<HTMLDetailsElement>('filtros'),
  ano: $<HTMLSelectElement>('f-ano'), td: $<HTMLSelectElement>('f-td'), ind: $<HTMLSelectElement>('f-ind'),
  cult: $<HTMLSelectElement>('f-cult'), fin: $<HTMLSelectElement>('f-fin'), int: $<HTMLSelectElement>('f-int'),
  mon: $<HTMLSelectElement>('f-mon'), busca: $<HTMLInputElement>('f-busca'), lista: $<HTMLDataListElement>('lista-municipios'),
  comparar: $<HTMLButtonElement>('b-comparar'), limpar: $<HTMLButtonElement>('b-limpar'), link: $<HTMLButtonElement>('b-link'),
  chips: $<HTMLUListElement>('comparados'), vivo: $('aviso-vivo'),
  dup: $<HTMLInputElement>('f-dup'), l2: $<HTMLSelectElement>('f-l2'), a2: $<HTMLSelectElement>('f-a2'), opcoes2: $('opcoes-mapa2'),
  mapas: $('mapas'), bloco2: $('bloco-mapa-2'), conteudoMapas: $('conteudo-mapas'), vazioMapas: $('vazio-mapas'),
  resumo: $('resumo'), graficos: $('graficos'),
  tabela: $<HTMLTableElement>('tabela'), tabTitulo: $('tabela-titulo'), tabSub: $('tabela-sub'),
  csv: $<HTMLButtonElement>('b-csv'), fonte: $<HTMLAnchorElement>('l-fonte'), ficha: $<HTMLAnchorElement>('l-ficha'),
  tdAjuda: $('f-td-ajuda'),
};
const campo = (sel: HTMLElement) => sel.closest('.campo') as HTMLElement;

let mapa1: MapaCoropletico | null = null;
let mapa2: MapaCoropletico | null = null;
let ordem: { col: 'valor' | 'nome'; desc: boolean } = { col: 'valor', desc: true };
let ultimaCamada: Camada | null = null;

function anunciar(msg: string) { el.vivo.textContent = msg; }

function opcoes(sel: HTMLSelectElement, itens: { v: string; t: string; dis?: boolean }[], valor: string) {
  sel.innerHTML = itens.map((o) => `<option value="${escapar(o.v)}"${o.dis ? ' disabled' : ''}>${escapar(o.t)}</option>`).join('');
  sel.value = itens.some((o) => o.v === valor) ? valor : (itens[0]?.v ?? '');
}

function anosDaVisao(v: Visao): number[] {
  if (v === 'producao') return D.catalogo?.anos ?? [];
  if (v === 'credito' || v === 'comparacao') return D.anual?.anos ?? [];
  return D.censo ? [Number(D.censo.periodo)] : [];
}

function normalizarEstado() {
  if (!INDICADORES[estado.v].some((i) => i.id === estado.ind)) estado.ind = INDICADORES[estado.v][0].id;
  const anos = anosDaVisao(estado.v);
  if (estado.ano === null || !anos.includes(estado.ano)) estado.ano = anos.length ? anos[anos.length - 1] : null;
  if (estado.v === 'producao' && D.catalogo) {
    const cs = D.catalogo.culturas.filter((c) => c.cod !== '0');
    if (!estado.cult || !D.catalogo.culturas.some((c) => c.cod === estado.cult)) estado.cult = cs[0]?.cod ?? null;
  }
  if (estado.mon === 'real' && !D.ipca) estado.mon = 'nominal';
  if (estado.td && !(D.territorios?.disponivel && D.territorios.territorios?.some((t) => t.cod === estado.td))) estado.td = null;
  if (estado.m && !D.nomes.has(estado.m)) estado.m = null;
  estado.cmp = estado.cmp.filter((c) => D.nomes.has(c) && c !== estado.m).slice(0, 3);
  if (!['ano', 'familiar', 'producao', 'credito'].includes(estado.l2)) estado.l2 = 'ano';
  if (estado.l2 === 'ano' && estado.v === 'familiar') estado.l2 = 'credito';
}

// ------------------------------------------------------------------ controles
function sincronizarControles() {
  el.abas.forEach((b) => {
    const ativo = b.dataset.visao === estado.v;
    b.setAttribute('aria-selected', String(ativo));
    b.tabIndex = ativo ? 0 : -1;
    if (ativo) $('painel-conteudo').setAttribute('aria-labelledby', b.id);
  });
  const anos = anosDaVisao(estado.v);
  const fechados = estado.v === 'credito' || estado.v === 'comparacao' ? D.anual?.completo ?? {} : {};
  opcoes(el.ano, anos.slice().reverse().map((a) => ({ v: String(a), t: fechados[String(a)] === false ? `${a} (incompleto)` : String(a) })), String(estado.ano ?? ''));
  el.ano.disabled = anos.length <= 1;
  // abrangência
  const td = D.territorios;
  const itensTd = [{ v: '', t: 'Piauí – todos os municípios' }];
  if (td?.disponivel && td.territorios) itensTd.push(...td.territorios.map((t) => ({ v: t.cod, t: `TD ${t.nm}` })));
  opcoes(el.td, itensTd, estado.td ?? '');
  el.td.disabled = !td?.disponivel;
  el.tdAjuda.textContent = td?.disponivel ? `Composição: ${td.referencia_legal ?? ''}` : 'Territórios de Desenvolvimento desabilitados: composição oficial ainda não verificada (ver Metodologia).';
  opcoes(el.ind, INDICADORES[estado.v].map((i) => ({ v: i.id, t: i.nome })), estado.ind);
  campo(el.cult).hidden = estado.v !== 'producao';
  if (estado.v === 'producao' && D.catalogo) {
    opcoes(el.cult, D.catalogo.culturas.filter((c) => c.cod !== '0').map((c) => ({ v: c.cod, t: c.nm })), estado.cult ?? '');
  }
  campo(el.fin).hidden = estado.v !== 'credito';
  opcoes(el.fin, (['total', 'cus', 'inv', 'com', 'ind'] as const).map((f) => ({ v: f, t: NOME_FIN[f] })), estado.fin);
  campo(el.int).hidden = !(estado.v === 'credito' || estado.v === 'comparacao');
  const ml = mesLimite();
  opcoes(el.int, [{ v: 'ano', t: 'Ano civil (meses publicados)' }, { v: 'equiv', t: `Intervalo equivalente: jan–${MESES[ml - 1]}` }], estado.int);
  const monetario = (estado.v === 'producao' && estado.ind === 'v') || (estado.v === 'credito' && estado.ind === 'v') || (estado.v === 'comparacao' && estado.ind === 'vfam');
  campo(el.mon).hidden = !monetario;
  opcoes(el.mon, [{ v: 'nominal', t: 'Nominais (R$ correntes)' }, { v: 'real', t: D.ipca ? `Reais (IPCA, R$ de ${competencia(D.ipca.mes_base)})` : 'Reais (IPCA indisponível)', dis: !D.ipca }], estado.mon);
  // comparação
  el.chips.innerHTML = estado.cmp.map((cd, i) => `<li><span class="cor" style="background:${CORES_SERIES[(estado.m ? 2 : 1) + i]}"></span>${escapar(D.nomes.get(cd) ?? cd)}<button type="button" data-remover="${cd}" aria-label="Remover ${escapar(D.nomes.get(cd) ?? cd)} da comparação">×</button></li>`).join('');
  el.comparar.disabled = !estado.m || estado.cmp.length >= 3;
  el.comparar.title = estado.cmp.length >= 3 ? 'Limite de três municípios na comparação' : '';
  el.busca.value = estado.m ? D.nomes.get(estado.m) ?? '' : '';
  // segundo mapa
  el.dup.checked = estado.dup;
  el.opcoes2.hidden = !estado.dup;
  opcoes(el.l2, [
    { v: 'ano', t: 'Mesmo indicador, outro ano', dis: estado.v === 'familiar' },
    { v: 'familiar', t: 'Agricultura familiar (%)', dis: !visaoDisponivel('familiar') },
    { v: 'producao', t: 'Produção da cultura selecionada', dis: !visaoDisponivel('producao') },
    { v: 'credito', t: 'Pronaf – valor contratado', dis: !visaoDisponivel('credito') },
  ], estado.l2);
  const anos2 = anosDaVisao(estado.l2 === 'ano' ? estado.v : (estado.l2 as Visao));
  opcoes(el.a2, anos2.slice().reverse().map((a) => ({ v: String(a), t: String(a) })),
    String(estado.a2 ?? (estado.l2 === 'ano' ? anos2[0] : anos2[anos2.length - 1]) ?? ''));
  campo(el.a2).hidden = estado.l2 === 'familiar';
  el.mapas.classList.toggle('duplo', estado.dup);
  el.bloco2.hidden = !estado.dup;
  el.ficha.hidden = !estado.m;
  if (estado.m) el.ficha.href = `${BASE}ficha/?m=${estado.m}`;
}

// ------------------------------------------------------------------ camadas
async function camadaPara(e: Estado): Promise<Camada | null> {
  const municipios = D.municipios.map((m) => m.cd);
  if (!visaoDisponivel(e.v)) return null;
  if (e.v === 'familiar') return camadaFamiliar(D.censo!, e.ind);
  if (e.v === 'producao') {
    const cod = e.cult ?? D.catalogo!.culturas.find((c) => c.cod !== '0')?.cod;
    if (!cod) return null;
    const s = await seriePam(cod);
    if (!s) return null;
    return camadaProducao(s, e.ano ?? s.anos[s.anos.length - 1], e.ind as 'a' | 'q' | 'v', e.mon, D.ipca, municipios);
  }
  const ano = e.ano ?? D.anual!.anos[D.anual!.anos.length - 1];
  const dado = await anoCredito(ano);
  if (!dado) return null;
  if (e.v === 'credito') return camadaCredito(dado, e.ind as 'v' | 'q', e.fin, e.int, mesLimite(), e.mon, D.ipca, municipios);
  return camadaComparacao(D.censo!, dado, e.ind, e.int, mesLimite(), e.mon, D.ipca);
}

function estadoMapa2(): Estado {
  if (estado.l2 === 'ano') return { ...estado, ano: estado.a2 ?? anosDaVisao(estado.v)[0] ?? null };
  const v = estado.l2 as Visao;
  const anos = anosDaVisao(v);
  const ano = estado.a2 !== null && anos.includes(estado.a2) ? estado.a2 : anos[anos.length - 1] ?? null;
  return { ...padrao(v), ano, cult: estado.cult, mon: estado.mon, int: estado.int };
}

function municipiosVisiveis(): Set<string> | null {
  if (!estado.td || !D.territorios?.municipio_td) return null;
  return new Set(Object.entries(D.territorios.municipio_td).filter(([, t]) => t === estado.td).map(([cd]) => cd));
}

function totalEscopo(c: Camada, vis: Set<string> | null): Valor {
  if (!vis) return c.total;
  if (!c.aditivo) return null;
  let t = 0;
  for (const cd of vis) {
    const v = c.valores.get(cd);
    if (v === 'X') return 'X';
    if (v === null || v === undefined) return null;
    t += v;
  }
  return t;
}
const nomeEscopo = () => (estado.td ? `TD ${D.territorios?.territorios?.find((t) => t.cod === estado.td)?.nm ?? estado.td}` : 'Piauí');

function fmtCamada(c: Camada) {
  return (v: Valor | undefined) => (typeof v === 'number' && c.unidade === '%' ? `${fmtNum(v, 1)}%` : fmtValor(v ?? null, c.unidade));
}

// ------------------------------------------------------------------ mapas
async function desenharMapas(c1: Camada, c2: Camada | null, vis: Set<string> | null) {
  const destacados = [estado.m, ...estado.cmp].filter((x): x is string => !!x);
  const lista = (c: Camada) => (vis ? Array.from(c.valores).filter(([cd]) => vis.has(cd)).map(([, v]) => v) : Array.from(c.valores.values()));
  const comum = !!c2 && c2.chave === c1.chave && c2.unidade === c1.unidade;
  const q1 = quebrasQuantis(comum ? [lista(c1), lista(c2!)] : [lista(c1)]);
  const p1 = PALETAS[c1.paleta];
  const fmtLeg = (c: Camada) => (v: number) => (c.unidade === '%' ? `${fmtNum(v, 1)}%` : fmtCompacto(v));
  await mapa1!.atualizar(c1.valores, c1.unidade, q1, p1, destacados, vis);
  $('mapa1-titulo').textContent = c1.titulo;
  $('mapa1-sub').textContent = `${c1.periodo} · ${c1.unidade} · ${nomeEscopo()}`;
  $('mapa1-legenda').innerHTML = legendaHtml(q1, p1, c1.unidade, fmtLeg(c1));
  if (c2 && mapa2) {
    const q2 = comum ? q1 : quebrasQuantis([lista(c2)]);
    const p2 = PALETAS[c2.paleta];
    await mapa2.atualizar(c2.valores, c2.unidade, q2, p2, destacados, vis);
    $('mapa2-titulo').textContent = c2.titulo;
    $('mapa2-sub').textContent = `${c2.periodo} · ${c2.unidade} · ${nomeEscopo()}`;
    $('mapa2-legenda').innerHTML = legendaHtml(q2, p2, c2.unidade, fmtLeg(c2));
    $('nota-escala').textContent = comum
      ? 'Escala comum aos dois mapas: mesmas classes e cores para o mesmo indicador e unidade.'
      : 'Escalas independentes: os mapas mostram indicadores ou unidades diferentes (cada um dividido em quintis próprios).';
  } else {
    $('nota-escala').textContent = '';
  }
}

// ------------------------------------------------------------------ resumo
function posicao(c: Camada, cd: string, vis: Set<string> | null): string {
  const v = c.valores.get(cd);
  if (typeof v !== 'number') return '—';
  const nums = Array.from(c.valores).filter(([k, x]) => typeof x === 'number' && (!vis || vis.has(k))).map(([, x]) => x as number);
  const pos = nums.filter((x) => x > v).length + 1;
  return `${pos}º de ${nums.length}`;
}

function renderResumo(c: Camada, vis: Set<string> | null) {
  const f = fmtCamada(c);
  const tot = totalEscopo(c, vis);
  const sel = estado.m;
  const blocos: string[] = [];
  if (sel) {
    const v = c.valores.get(sel) ?? null;
    const part = c.aditivo && typeof v === 'number' && typeof tot === 'number' && tot > 0 ? `${fmtNum((100 * v) / tot, 1)}%` : '—';
    blocos.push(`<div><dt>${escapar(D.nomes.get(sel) ?? sel)}</dt><dd>${escapar(f(v))}${typeof v !== 'number' ? '' : ''}</dd></div>`);
    blocos.push(`<div><dt>Posição no ${escapar(nomeEscopo())}</dt><dd>${posicao(c, sel, vis)}</dd></div>`);
    if (c.aditivo) blocos.push(`<div><dt>Participação no total do ${escapar(nomeEscopo())}</dt><dd>${part}</dd></div>`);
  }
  blocos.push(`<div><dt>${c.aditivo ? 'Total' : 'Valor'} – ${escapar(nomeEscopo())}</dt><dd>${escapar(f(tot))}</dd></div>`);
  if (estado.v === 'familiar' && D.censo) {
    const r = (sel ? D.censo.m[sel] : D.censo.pi) as Record<string, Valor> | undefined;
    if (r && !vis) {
      blocos.push(`<div><dt>Estabelecimentos (total${sel ? '' : ', Piauí'})</dt><dd>${fmtNum(r.total)}</dd></div>`);
      blocos.push(`<div><dt>Agricultura familiar</dt><dd>${fmtNum(r.familiar)}</dd></div>`);
    }
  }
  const cmp = estado.cmp.map((cd) => `<li>${escapar(D.nomes.get(cd) ?? cd)}: <strong>${escapar(f(c.valores.get(cd) ?? null))}</strong> <span class="sit">(${posicao(c, cd, vis)})</span></li>`).join('');
  el.resumo.innerHTML = `
    <h2 id="resumo-titulo">${escapar(sel ? D.nomes.get(sel) ?? sel : nomeEscopo())}</h2>
    <p class="sub">${escapar(c.titulo)} · ${escapar(c.periodo)} · unidade: ${escapar(c.unidade)}</p>
    ${c.aviso ? `<p class="aviso neutro">${escapar(c.aviso)}</p>` : ''}
    <dl class="numeros">${blocos.join('')}</dl>
    ${cmp ? `<h3>Comparação</h3><ul>${cmp}</ul>` : ''}
    ${sel ? `<p class="acoes"><a class="botao" href="${BASE}ficha/?m=${sel}">Ficha do município</a> <button type="button" class="botao" data-desmarcar>Voltar ao ${escapar(nomeEscopo())}</button></p>`
      : '<p class="nota">Selecione um município no mapa, na busca ou na tabela para ver a posição e a ficha municipal.</p>'}
    <p class="nota">Fonte: <a href="${c.urlFonte}" rel="noopener">${escapar(c.fonte)}</a></p>`;
}

// ------------------------------------------------------------------ gráficos
function bloco(titulo: string, nota: string, classe = ''): HTMLElement {
  const sec = document.createElement('section');
  sec.className = 'grafico-bloco';
  sec.innerHTML = `<h3>${escapar(titulo)}</h3><p class="nota">${escapar(nota)}</p><div class="grafico ${classe}"></div>`;
  return sec;
}
function vazio(titulo: string, msg: string): HTMLElement {
  const d = document.createElement('div');
  d.className = 'estado-vazio';
  d.innerHTML = `<strong>${escapar(titulo)}</strong>${escapar(msg)}`;
  return d;
}
const focos = (): string[] => [estado.m, ...estado.cmp].filter((x): x is string => !!x);
const corFoco = (i: number) => CORES_SERIES[(i + 1) % CORES_SERIES.length];

async function renderGraficos(c: Camada, vis: Set<string> | null) {
  descartarTodos();
  el.graficos.innerHTML = '';
  const grid = document.createElement('div');
  el.graficos.append(grid);
  const valoresEscopo = Array.from(c.valores).filter(([cd]) => !vis || vis.has(cd));
  const topo = valoresEscopo.filter(([, v]) => typeof v === 'number' && v > 0).sort((a, b) => (b[1] as number) - (a[1] as number)).slice(0, 10);

  if (estado.v === 'familiar' && D.censo) {
    const cats = [nomeEscopo(), ...focos().map((cd) => D.nomes.get(cd) ?? cd)];
    const regs = [estado.td ? null : D.censo.pi, ...focos().map((cd) => D.censo!.m[cd])] as (Record<string, Valor> | null)[];
    const pct = (r: Record<string, Valor> | null, k: string) => {
      if (!r) return null;
      const t = r.total, x = r[k];
      return typeof t === 'number' && typeof x === 'number' && t > 0 ? (100 * x) / t : null;
    };
    const b1 = bloco('Composição dos estabelecimentos agropecuários (%)', `Censo Agropecuário ${D.censo.periodo}. Barras somam 100% do total de estabelecimentos; valores suprimidos pela fonte ficam em branco.`);
    grid.append(b1);
    barrasEmpilhadas(b1.querySelector('.grafico')!, 'Composição dos estabelecimentos por tipologia', cats, [
      { nome: 'Familiar – Pronaf B', dados: regs.map((r) => pct(r, 'pronaf_b')), cor: '#46521a' },
      { nome: 'Familiar – Pronaf V', dados: regs.map((r) => pct(r, 'pronaf_v')), cor: '#9aa75c' },
      { nome: 'Familiar – não pronafiano', dados: regs.map((r) => pct(r, 'nao_pronafiano')), cor: '#c3cc8b' },
      { nome: 'Não familiar', dados: regs.map((r) => pct(r, 'nao_familiar')), cor: '#8d9399' },
    ], '%', (v) => `${fmtNum(v, 0)}`);
    if (estado.td) b1.querySelector('.nota')!.textContent += ' O total do território não é exibido nesta composição.';
  }

  if (estado.v === 'producao' && estado.cult) {
    const s = await seriePam(estado.cult);
    if (s) {
      const anos = s.anos.map(String);
      const ids = focos();
      const fat = (i: number) => fatorPam(s.anos[i], estado.mon, D.ipca);
      const serieDe = (arr: Valor[], k: 'a' | 'q' | 'v') => arr.map((x, i) => (typeof x === 'number' ? (k === 'v' ? (fat(i) === null ? null : x * fat(i)!) : x) : null));
      const uqAtual = s.uq[String(estado.ano)] ?? null;
      const mesmoUq = (i: number) => s.uq[anos[i]] === null || s.uq[anos[i]] === uqAtual;
      const grupo = document.createElement('div');
      grupo.className = 'graficos-linha';
      grid.append(grupo);
      for (const [k, nome, un] of [
        ['a', 'Área colhida', 'ha'], ['q', 'Quantidade produzida', uqAtual ?? ''], ['v', 'Valor da produção', unidadeProducao(s, estado.ano!, 'v', estado.mon, D.ipca)],
      ] as const) {
        const series: Serie[] = ids.length
          ? ids.map((cd, i) => {
              const r = s.m[cd] ?? { a: s.anos.map(() => 0), q: s.anos.map(() => 0), v: s.anos.map(() => 0) };
              return { nome: D.nomes.get(cd) ?? cd, dados: serieDe(r[k], k).map((x, j) => (k === 'q' && !mesmoUq(j) ? null : x)), cor: corFoco(i) };
            })
          : [{ nome: 'Piauí', dados: serieDe(s.pi[k], k).map((x, j) => (k === 'q' && !mesmoUq(j) ? null : x)), cor: CORES_SERIES[0] }];
        const b = bloco(`${nome} – ${s.nm}`, `${anos[0]}–${anos[anos.length - 1]} · ${un}${ids.length ? '' : ' · Piauí'}${estado.td && !ids.length ? ' (total estadual)' : ''}`);
        grupo.append(b);
        linhas(b.querySelector('.grafico')!, `${nome} de ${s.nm}, série anual`, anos, series, un, { barras: false });
      }
      if (s.anos.some((_, i) => !mesmoUq(i))) {
        grid.append(vazio('Unidade de quantidade variou na série.', ` A fonte mudou a unidade desta cultura; anos em outra unidade (${[...new Set(Object.values(s.uq).filter((u) => u && u !== uqAtual))].join(', ')}) não são exibidos no gráfico de quantidade.`));
      }
    }
  }

  if (estado.v === 'credito' && D.anual) {
    const anosDados = await todosAnosCredito();
    const ml = mesLimite();
    const cats = anosDados.map((a) => String(a.ano));
    const incompletos = anosDados.map((a, i) => (estado.int === 'ano' && !a.completo ? i : -1)).filter((i) => i >= 0);
    const ids = focos();
    const vis2 = vis ? Array.from(vis) : null;
    for (const ind of ['v', 'q'] as const) {
      const un = unidadeCredito(ind, estado.mon, D.ipca);
      const serieTerr = anosDados.map((a) => {
        const meses = mesesDoRecorte(a, estado.int, ml);
        if (!vis2) return totalCredito(a.pi, a.ano, meses, ind, estado.fin, estado.mon, D.ipca);
        let t = 0;
        for (const cd of vis2) { const x = totalCredito(a.m[cd], a.ano, meses, ind, estado.fin, estado.mon, D.ipca); if (x === null) return null; t += x; }
        return t;
      });
      const series: Serie[] = ids.length
        ? ids.map((cd, i) => ({ nome: D.nomes.get(cd) ?? cd, cor: corFoco(i),
            dados: anosDados.map((a) => totalCredito(a.m[cd], a.ano, mesesDoRecorte(a, estado.int, ml), ind, estado.fin, estado.mon, D.ipca)) }))
        : [{ nome: nomeEscopo(), dados: serieTerr, cor: '#5f6b2a' }];
      const intervalo = estado.int === 'equiv' ? `jan–${MESES[ml - 1]} de cada ano` : 'ano civil';
      const b = bloco(`${ind === 'v' ? 'Valor contratado' : 'Número de contratos'} do Pronaf – ${NOME_FIN[estado.fin]}`,
        `${intervalo} · ${un}${incompletos.length ? ' · * ano incompleto' : ''}${ind === 'q' ? ' · contratos não equivalem a agricultores' : ''}`);
      grid.append(b);
      linhas(b.querySelector('.grafico')!, `Série anual do ${ind === 'v' ? 'valor contratado' : 'número de contratos'} do Pronaf`, cats, series, un,
        { barras: !ids.length, marcarIncompleto: incompletos });
    }
    const dado = anosDados.find((a) => a.ano === estado.ano);
    if (dado) {
      const reg = estado.m ? dado.m[estado.m] : null;
      const alvo = estado.m ? (D.nomes.get(estado.m) ?? estado.m) : nomeEscopo();
      const mensal = (k: Fin) => Array.from({ length: 12 }, (_, i) => {
        if (!dado.meses_publicados.includes(i + 1)) return null;
        const f = estado.mon === 'real' ? D.ipca?.fator_mensal[`${dado.ano}-${String(i + 1).padStart(2, '0')}`] ?? null : 1;
        if (f === null) return null;
        if (estado.m) return ((reg?.v[k][i] ?? 0) as number) * f;
        if (vis2) return vis2.reduce((t, cd) => t + ((dado.m[cd]?.v[k][i] ?? 0) as number), 0) * f;
        return ((dado.pi.v[k][i] ?? 0) as number) * f;
      });
      const b = bloco(`Valor contratado por mês e finalidade – ${alvo}, ${dado.ano}`,
        `${unidadeCredito('v', estado.mon, D.ipca)} · finalidades informadas pela fonte no recurso municipal do SICOR${dado.completo ? '' : ' · meses ainda não publicados ficam em branco'}`);
      grid.append(b);
      barrasEmpilhadas(b.querySelector('.grafico')!, 'Valor mensal do Pronaf por finalidade', MESES, (['cus', 'inv', 'com', 'ind'] as Fin[]).map((k, i) => ({
        nome: NOME_FIN[k], dados: mensal(k), cor: ['#5f6b2a', '#0f4c5c', '#a86b12', '#7b4b8a'][i],
      })), unidadeCredito('v', estado.mon, D.ipca));
    }
  }

  if (estado.v === 'comparacao' && D.censo) {
    const pontos = valoresEscopo.flatMap(([cd, y]) => {
      const r = D.censo!.m[cd];
      const x = r && typeof r.familiar === 'number' && typeof r.total === 'number' && r.total > 0 ? (100 * r.familiar) / r.total : null;
      return typeof y === 'number' && x !== null ? [{ cd, nome: D.nomes.get(cd) ?? cd, x, y, destaque: focos().includes(cd) }] : [];
    });
    const med = (xs: number[]) => { const s = xs.slice().sort((a, b) => a - b); return s.length ? s[Math.floor(s.length / 2)] : 0; };
    const mx = med(pontos.map((p) => p.x)), my = med(pontos.map((p) => p.y));
    const b = bloco(`Participação familiar × ${c.titulo.toLowerCase()}`,
      `Cada ponto é um município. Eixo X: % de estabelecimentos familiares (Censo ${D.censo.periodo}). Eixo Y: ${c.unidade}, ${c.periodo}. Linhas tracejadas: medianas.`, 'alto');
    grid.append(b);
    dispersao(b.querySelector('.grafico')!, 'Dispersão entre participação da agricultura familiar e intensidade do Pronaf', pontos,
      '% familiar', c.unidade, mx, my, selecionar);
    const investigar = pontos.filter((p) => p.x >= mx && p.y < my)
      .map((p) => ({ ...p, fam: D.censo!.m[p.cd].familiar as number }))
      .sort((a, b) => b.fam - a.fam).slice(0, 12);
    const sec = document.createElement('section');
    sec.className = 'grafico-bloco';
    sec.innerHTML = `<h3>Padrões que merecem investigação</h3>
      <p class="nota">Municípios com participação familiar igual ou acima da mediana e ${escapar(c.titulo.toLowerCase())} abaixo da mediana, ordenados pelo número de estabelecimentos familiares. É um ponto de partida para investigar acesso a financiamento, não uma conclusão: diferenças podem refletir data do Censo, atuação de agentes financeiros, inadimplência, demanda ou outras fontes de crédito.</p>
      ${investigar.length ? `<div class="tabela-rolagem" style="max-height:300px"><table><caption class="sr-only">Municípios para investigação</caption><thead><tr><th>Município</th><th class="num">Estab. familiares</th><th class="num">% familiar</th><th class="num">${escapar(c.unidade)}</th></tr></thead><tbody>${investigar.map((p) => `<tr><td><button type="button" class="link-mun" data-cd="${p.cd}">${escapar(p.nome)}</button></td><td class="num">${fmtNum(p.fam)}</td><td class="num">${fmtNum(p.x, 1)}</td><td class="num">${fmtNum(p.y, 1)}</td></tr>`).join('')}</tbody></table></div>` : '<p>Nenhum município atende aos dois critérios no recorte.</p>'}`;
    grid.append(sec);
  }

  if (topo.length && estado.v !== 'comparacao') {
    const tot = totalEscopo(c, vis);
    const share = c.aditivo && typeof tot === 'number' && tot > 0;
    const acum = share ? topo.reduce((s, [, v]) => s + (v as number), 0) / (tot as number) : 0;
    const titulo = estado.v === 'producao' ? `Municípios que concentram a produção – ${c.periodo}` : `Maiores valores no recorte – ${c.periodo}`;
    const b = bloco(titulo, share
      ? `Participação no total do ${nomeEscopo()} (%). Os 10 maiores somam ${fmtNum(100 * acum, 1)}% de ${c.titulo.toLowerCase()}. Clique em uma barra para selecionar o município.`
      : `${c.titulo} (${c.unidade}). Clique em uma barra para selecionar o município.`, 'alto');
    grid.append(b);
    barrasHorizontais(b.querySelector('.grafico')!, titulo, topo.map(([cd]) => D.nomes.get(cd) ?? cd),
      topo.map(([, v]) => (share ? (100 * (v as number)) / (tot as number) : (v as number))), share ? '%' : c.unidade,
      c.paleta === 'ocre' ? '#b07a24' : '#707f33', (v) => (share ? `${fmtNum(v, 1)}%` : c.unidade === '%' ? `${fmtNum(v, 1)}%` : fmtCompacto(v)),
      (i) => selecionar(topo[i][0]));
  }
}

// ------------------------------------------------------------------ tabela e CSV
function linhasTabela(c: Camada, vis: Set<string> | null) {
  const ls = D.municipios.filter((m) => !vis || vis.has(m.cd)).map((m) => ({ cd: m.cd, nm: m.nm, v: c.valores.has(m.cd) ? c.valores.get(m.cd)! : null }));
  const num = (v: Valor) => (typeof v === 'number' ? v : v === 'X' ? -1 : -2);
  ls.sort((a, b) => (ordem.col === 'nome' ? a.nm.localeCompare(b.nm, 'pt-BR') * (ordem.desc ? -1 : 1) : (num(b.v) - num(a.v)) * (ordem.desc ? 1 : -1) || a.nm.localeCompare(b.nm, 'pt-BR')));
  return ls;
}

function renderTabela(c: Camada, vis: Set<string> | null) {
  const f = fmtCamada(c);
  const ls = linhasTabela(c, vis);
  const sel = new Set(focos());
  const seta = (col: string) => (ordem.col === col ? (ordem.desc ? ' ↓' : ' ↑') : '');
  const aria = (col: string) => (ordem.col === col ? (ordem.desc ? 'descending' : 'ascending') : 'none');
  el.tabTitulo.textContent = `${c.titulo} por município`;
  el.tabSub.textContent = `${c.periodo} · unidade: ${c.unidade} · ${nomeEscopo()} · ${ls.length} municípios`;
  el.tabela.innerHTML = `
    <caption>${escapar(c.titulo)} – ${escapar(c.periodo)} (${escapar(c.unidade)}). Tabela equivalente ao mapa.</caption>
    <thead><tr>
      <th scope="col" aria-sort="${aria('nome')}"><button type="button" data-ordem="nome">Município${seta('nome')}</button></th>
      <th scope="col">Código IBGE</th>
      <th scope="col" class="num" aria-sort="${aria('valor')}"><button type="button" data-ordem="valor">Valor${seta('valor')}</button></th>
      <th scope="col">Situação</th>
      <th scope="col" class="num">Posição</th>
    </tr></thead>
    <tbody>${ls.map((l) => `<tr class="${sel.has(l.cd) ? 'selecionado' : ''}">
      <th scope="row"><button type="button" class="link-mun" data-cd="${l.cd}" aria-pressed="${estado.m === l.cd}">${escapar(l.nm)}</button></th>
      <td>${l.cd}</td><td class="num">${escapar(typeof l.v === 'number' ? f(l.v) : '—')}</td>
      <td class="sit">${situacao(l.v)}</td><td class="num">${posicao(c, l.cd, vis)}</td></tr>`).join('')}</tbody>
    <tfoot><tr><th scope="row">${c.aditivo ? 'Total' : 'Valor'} – ${escapar(nomeEscopo())}</th><td>${estado.td ? '' : '22'}</td>
      <td class="num">${escapar(f(totalEscopo(c, vis)))}</td><td class="sit">${situacao(totalEscopo(c, vis))}</td><td></td></tr></tfoot>`;
  el.fonte.href = c.urlFonte;
}

function baixarCsv() {
  const c = ultimaCamada;
  if (!c) return;
  const vis = municipiosVisiveis();
  const cab = ['codigo_ibge', 'municipio', 'indicador', 'unidade', 'periodo', 'valor', 'situacao', 'fonte', 'url_fonte'];
  const esc = (s: string) => (/[;"\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);
  const linhasCsv = linhasTabela(c, vis).map((l) => [l.cd, l.nm, c.titulo, c.unidade, c.periodo, fmtCsv(l.v), situacao(l.v), c.fonte, c.urlFonte]);
  const tot = totalEscopo(c, vis);
  linhasCsv.push([estado.td ? '' : '22', `${c.aditivo ? 'Total' : 'Valor'} – ${nomeEscopo()}`, c.titulo, c.unidade, c.periodo, fmtCsv(tot), situacao(tot), c.fonte, c.urlFonte]);
  const texto = '﻿' + [cab, ...linhasCsv].map((l) => l.map((x) => esc(String(x))).join(';')).join('\r\n') + '\r\n';
  const blob = new Blob([texto], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  const slug = (s: string) => normalizar(s).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  a.download = `raizes-produtivas-pi_${estado.v}_${slug(c.titulo)}_${slug(c.periodo)}.csv`;
  document.body.append(a);
  a.click();
  setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  anunciar('CSV do recorte gerado.');
}

// ------------------------------------------------------------------ ciclo
let geracao = 0;
async function renderizar() {
  const minha = ++geracao;
  normalizarEstado();
  sincronizarControles();
  escreverUrl();
  const ok = visaoDisponivel(estado.v);
  el.conteudoMapas.hidden = !ok;
  el.vazioMapas.hidden = ok;
  $('tabela-bloco').hidden = !ok;
  if (!ok) {
    descartarTodos();
    el.graficos.innerHTML = '';
    el.resumo.innerHTML = '';
    const nomes = MODULO_DA_VISAO[estado.v];
    const infos = nomes.map((n) => D.manifesto?.modulos[n]).filter(Boolean);
    const geoFalta = !D.geo || !D.municipios.length;
    el.vazioMapas.innerHTML = `<strong>Dados indisponíveis para esta visão.</strong>
      ${geoFalta ? '<p>A malha municipal e a lista de municípios ainda não foram coletadas.</p>' : ''}
      ${infos.map((i) => `<p><b>${escapar(i!.descricao ?? '')}</b>: ${escapar(i!.motivo ?? 'sem versão válida publicada.')}</p>${i!.ultima_tentativa && !i!.ultima_tentativa.ok ? `<p class="nota">Última tentativa em ${new Date(i!.ultima_tentativa.em).toLocaleDateString('pt-BR')}: ${escapar(i!.ultima_tentativa.erro ?? 'falhou')}.</p>` : ''}<p class="nota">Como habilitar: ${escapar(i!.como_habilitar ?? '')}</p>`).join('')}
      <p><a href="${BASE}dados/">Ver situação de cada fonte</a></p>`;
    ultimaCamada = null;
    el.csv.disabled = true;
    return;
  }
  el.csv.disabled = false;
  if (!mapa1) mapa1 = new MapaCoropletico($('mapa1'), D.geo!, selecionar);
  if (estado.dup && !mapa2) mapa2 = new MapaCoropletico($('mapa2'), D.geo!, selecionar);
  const vis = municipiosVisiveis();
  const c1 = await camadaPara(estado);
  const c2 = estado.dup ? await camadaPara(estadoMapa2()) : null;
  if (minha !== geracao || !c1) return;
  ultimaCamada = c1;
  mapa1.redimensionar();
  if (mapa2) mapa2.redimensionar();
  await desenharMapas(c1, c2, vis);
  if (estado.dup && !c2) $('mapa2-sub').textContent = 'Camada indisponível.';
  renderResumo(c1, vis);
  await renderGraficos(c1, vis);
  renderTabela(c1, vis);
}

function selecionar(cd: string) {
  if (!D.nomes.has(cd)) return;
  estado.m = estado.m === cd ? null : cd;
  estado.cmp = estado.cmp.filter((x) => x !== estado.m);
  anunciar(estado.m ? `${D.nomes.get(cd)} selecionado.` : 'Seleção removida.');
  void renderizar();
}

function ligarEventos() {
  el.abas.forEach((b, i) => {
    b.addEventListener('click', () => { estado.v = b.dataset.visao as Visao; estado.ano = null; void renderizar(); });
    b.addEventListener('keydown', (e) => {
      const d = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (e.key === 'Home' || e.key === 'End' || d) {
        e.preventDefault();
        const j = e.key === 'Home' ? 0 : e.key === 'End' ? el.abas.length - 1 : (i + d + el.abas.length) % el.abas.length;
        el.abas[j].focus();
        el.abas[j].click();
      }
    });
  });
  el.ano.addEventListener('change', () => { estado.ano = Number(el.ano.value); void renderizar(); });
  el.td.addEventListener('change', () => { estado.td = el.td.value || null; void renderizar(); });
  el.ind.addEventListener('change', () => { estado.ind = el.ind.value; void renderizar(); });
  el.cult.addEventListener('change', () => { estado.cult = el.cult.value; void renderizar(); });
  el.fin.addEventListener('change', () => { estado.fin = el.fin.value as Fin | 'total'; void renderizar(); });
  el.int.addEventListener('change', () => { estado.int = el.int.value as 'ano' | 'equiv'; void renderizar(); });
  el.mon.addEventListener('change', () => { estado.mon = el.mon.value as 'nominal' | 'real'; void renderizar(); });
  el.dup.addEventListener('change', () => { estado.dup = el.dup.checked; void renderizar(); });
  el.l2.addEventListener('change', () => { estado.l2 = el.l2.value; estado.a2 = null; void renderizar(); });
  el.a2.addEventListener('change', () => { estado.a2 = Number(el.a2.value); void renderizar(); });
  const buscar = () => {
    const alvo = normalizar(el.busca.value);
    if (!alvo) return;
    const m = D.municipios.find((x) => normalizar(x.nm) === alvo) ?? D.municipios.find((x) => normalizar(x.nm).startsWith(alvo));
    if (m) {
      estado.m = m.cd;
      estado.cmp = estado.cmp.filter((x) => x !== m.cd);
      anunciar(`${m.nm} selecionado.`);
      void renderizar();
    } else anunciar('Município não encontrado.');
  };
  el.busca.addEventListener('change', buscar);
  el.busca.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); buscar(); } });
  el.comparar.addEventListener('click', () => {
    if (!estado.m) return;
    if (estado.cmp.length >= 3) { anunciar('Limite de três municípios na comparação.'); return; }
    const novo = estado.m;
    estado.cmp = [...estado.cmp, novo];
    estado.m = null;
    anunciar(`${D.nomes.get(novo)} adicionado à comparação. Selecione outro município para comparar.`);
    void renderizar();
  });
  el.limpar.addEventListener('click', () => {
    estado = { ...padrao(estado.v) };
    ordem = { col: 'valor', desc: true };
    anunciar('Filtros limpos.');
    void renderizar();
  });
  el.link.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(location.href); anunciar('Link da análise copiado.'); el.link.textContent = 'Link copiado'; }
    catch { anunciar('Copie o endereço da barra do navegador para compartilhar.'); }
    setTimeout(() => { el.link.textContent = 'Copiar link'; }, 2000);
  });
  el.csv.addEventListener('click', baixarCsv);
  document.addEventListener('click', (e) => {
    const t = e.target as HTMLElement;
    const rem = t.closest<HTMLElement>('[data-remover]');
    if (rem) { estado.cmp = estado.cmp.filter((x) => x !== rem.dataset.remover); void renderizar(); return; }
    const mun = t.closest<HTMLElement>('.link-mun');
    if (mun?.dataset.cd) { selecionar(mun.dataset.cd); return; }
    const ord = t.closest<HTMLElement>('[data-ordem]');
    if (ord) {
      const col = ord.dataset.ordem as 'valor' | 'nome';
      ordem = ordem.col === col ? { col, desc: !ordem.desc } : { col, desc: col === 'valor' };
      if (ultimaCamada) renderTabela(ultimaCamada, municipiosVisiveis());
      return;
    }
    if (t.closest('[data-desmarcar]')) { estado.m = null; void renderizar(); }
  });
  window.addEventListener('popstate', () => { estado = lerUrl(); void renderizar(); });
}

async function iniciar() {
  const manifesto = await carregar<Manifesto>('meta/manifest.json');
  const ok = (n: string) => manifesto?.modulos[n]?.status === 'disponivel';
  const se = <T,>(cond: boolean, rel: string) => (cond ? carregar<T>(rel) : Promise.resolve(null));
  const [municipios, geo, territorios, censo, catalogo, ipca, anual] = await Promise.all([
    se<Municipio[]>(ok('localidades'), 'geo/municipios.json'),
    se<Dados['geo']>(ok('malhas'), 'geo/municipios-pi.geojson'), carregar<Territorios>('geo/territorios.json'),
    se<Censo>(ok('censo'), 'censo/2017.json'), se<CatalogoPam>(ok('pam'), 'pam/culturas.json'), se<Ipca>(ok('ipca'), 'ipca/ipca.json'),
    se<AnualCredito>(ok('sicor'), 'credito/pronaf/anual.json'),
  ]);
  D = {
    manifesto, municipios: municipios ?? [], nomes: new Map((municipios ?? []).map((m) => [m.cd, m.nm])), geo,
    territorios, censo, catalogo, ipca, anual,
  };
  el.lista.innerHTML = D.municipios.map((m) => `<option value="${escapar(m.nm)}"></option>`).join('');
  el.abas.forEach((b) => {
    const v = b.dataset.visao as Visao;
    if (!visaoDisponivel(v)) b.insertAdjacentHTML('beforeend', ' <span class="sr-only">(indisponível)</span><span aria-hidden="true" class="sit"> · indisponível</span>');
  });
  if (window.matchMedia('(max-width: 600px)').matches) el.filtros.open = false;
  ligarEventos();
  await renderizar();
  document.body.dataset.painelPronto = '1';
}

void iniciar();
