// Gráficos com Apache ECharts (importação modular, renderizador SVG).
import * as echarts from 'echarts/core';
import { BarChart, LineChart, ScatterChart } from 'echarts/charts';
import { AriaComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent } from 'echarts/components';
import { SVGRenderer } from 'echarts/renderers';
import { fmtCompacto } from './dados';

echarts.use([BarChart, LineChart, ScatterChart, AriaComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, SVGRenderer]);

export const CORES_SERIES = ['#0f4c5c', '#5f6b2a', '#a86b12', '#7b4b8a', '#2f7d6d'];
const FONTE = "'Source Sans 3 Variable', 'Segoe UI', system-ui, sans-serif";

const ativos = new Set<echarts.ECharts>();
window.addEventListener('resize', () => ativos.forEach((g) => g.resize()));
window.addEventListener('beforeprint', () => ativos.forEach((g) => g.resize()));

export function descartarTodos() {
  ativos.forEach((g) => g.dispose());
  ativos.clear();
}

function base(el: HTMLElement, descricao: string): echarts.ECharts {
  const g = echarts.init(el, undefined, { renderer: 'svg' });
  ativos.add(g);
  el.setAttribute('role', 'img');
  el.setAttribute('aria-label', descricao);
  return g;
}

const eixoComum = {
  axisLine: { lineStyle: { color: '#b9bdb6' } },
  axisTick: { show: false },
  axisLabel: { color: '#4b5157', fontFamily: FONTE, fontSize: 11 },
  splitLine: { lineStyle: { color: '#eceee9' } },
};

export interface Serie { nome: string; dados: (number | null)[]; cor?: string; tracejado?: boolean }

export function linhas(el: HTMLElement, descricao: string, categorias: string[], series: Serie[], unidade: string,
  opcoes: { barras?: boolean; marcarIncompleto?: number[]; fmt?: (v: number) => string } = {}) {
  const g = base(el, descricao);
  const fmt = opcoes.fmt ?? fmtCompacto;
  g.setOption({
    aria: { enabled: true, label: { description: descricao } },
    textStyle: { fontFamily: FONTE },
    grid: { left: 8, right: 12, top: series.length > 1 ? 34 : 14, bottom: 4, containLabel: true },
    legend: series.length > 1 ? { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { fontSize: 11, color: '#4b5157' } } : undefined,
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v: unknown) => (typeof v === 'number' ? `${fmt(v)} ${unidade}`.trim() : 'indisponível'),
    },
    xAxis: { type: 'category', data: categorias, ...eixoComum, splitLine: { show: false },
      axisLabel: { ...eixoComum.axisLabel, formatter: (v: string, i: number) => (opcoes.marcarIncompleto?.includes(i) ? `${v}*` : v) } },
    yAxis: { type: 'value', ...eixoComum, axisLabel: { ...eixoComum.axisLabel, formatter: (v: number) => fmt(v) } },
    series: series.map((s, i) => ({
      name: s.nome, type: opcoes.barras ? 'bar' : 'line', data: s.dados, connectNulls: false,
      symbol: 'circle', symbolSize: 5, barMaxWidth: 22,
      lineStyle: { width: 2, type: s.tracejado ? 'dashed' : 'solid' },
      itemStyle: { color: s.cor ?? CORES_SERIES[i % CORES_SERIES.length] },
    })),
  });
  return g;
}

export function barrasHorizontais(el: HTMLElement, descricao: string, nomes: string[], valores: number[], unidade: string, cor: string,
  fmt: (v: number) => string = fmtCompacto, aoClicar?: (i: number) => void) {
  const g = base(el, descricao);
  g.setOption({
    aria: { enabled: true, label: { description: descricao } },
    textStyle: { fontFamily: FONTE },
    grid: { left: 8, right: 56, top: 4, bottom: 4, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: unknown) => `${fmt(Number(v))} ${unidade}`.trim() },
    xAxis: { type: 'value', ...eixoComum, axisLabel: { ...eixoComum.axisLabel, formatter: (v: number) => fmt(v) } },
    yAxis: { type: 'category', data: nomes, inverse: true, ...eixoComum, splitLine: { show: false } },
    series: [{ type: 'bar', data: valores, itemStyle: { color: cor }, barMaxWidth: 16,
      label: { show: true, position: 'right', fontSize: 11, color: '#4b5157', formatter: (p: { value: number }) => fmt(p.value) } }],
  });
  if (aoClicar) g.on('click', (p) => aoClicar(p.dataIndex));
  return g;
}

export function barrasEmpilhadas(el: HTMLElement, descricao: string, categorias: string[], series: Serie[], unidade: string, fmt: (v: number) => string = fmtCompacto) {
  const g = base(el, descricao);
  g.setOption({
    aria: { enabled: true, label: { description: descricao } },
    textStyle: { fontFamily: FONTE },
    grid: { left: 8, right: 12, top: 34, bottom: 4, containLabel: true },
    legend: { top: 0, left: 0, itemWidth: 14, itemHeight: 8, textStyle: { fontSize: 11, color: '#4b5157' } },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v: unknown) => (typeof v === 'number' ? `${fmt(v)} ${unidade}`.trim() : 'indisponível') },
    xAxis: { type: 'category', data: categorias, ...eixoComum, splitLine: { show: false } },
    yAxis: { type: 'value', ...eixoComum, axisLabel: { ...eixoComum.axisLabel, formatter: (v: number) => fmt(v) } },
    series: series.map((s, i) => ({ name: s.nome, type: 'bar', stack: 't', data: s.dados, barMaxWidth: 36, itemStyle: { color: s.cor ?? CORES_SERIES[i] } })),
  });
  return g;
}

export interface Ponto { cd: string; nome: string; x: number; y: number; destaque: boolean }

export function dispersao(el: HTMLElement, descricao: string, pontos: Ponto[], eixoX: string, eixoY: string, medX: number, medY: number,
  aoClicar: (cd: string) => void) {
  const g = base(el, descricao);
  const normais = pontos.filter((p) => !p.destaque);
  const dest = pontos.filter((p) => p.destaque);
  const fmt1 = (v: number) => v.toLocaleString('pt-BR', { maximumFractionDigits: 1 });
  g.setOption({
    aria: { enabled: true, label: { description: descricao } },
    textStyle: { fontFamily: FONTE },
    grid: { left: 8, right: 16, top: 24, bottom: 28, containLabel: true },
    tooltip: { trigger: 'item', formatter: (p: { data: { nome: string; value: number[] } }) =>
      `<strong>${p.data.nome}</strong><br>${eixoX}: ${fmt1(p.data.value[0])}<br>${eixoY}: ${fmt1(p.data.value[1])}` },
    xAxis: { type: 'value', name: eixoX, nameLocation: 'middle', nameGap: 24, ...eixoComum, nameTextStyle: { color: '#4b5157', fontSize: 11 } },
    yAxis: { type: 'value', name: eixoY, nameTextStyle: { color: '#4b5157', fontSize: 11, align: 'left' }, ...eixoComum },
    series: [
      { type: 'scatter', symbolSize: 7, itemStyle: { color: 'rgba(95,107,42,.55)', borderColor: '#5f6b2a', borderWidth: .5 },
        data: normais.map((p) => ({ value: [p.x, p.y], nome: p.nome, cd: p.cd })),
        markLine: { silent: true, symbol: 'none', lineStyle: { color: '#8d9399', type: 'dashed' }, label: { fontSize: 10, color: '#6b7177', formatter: 'mediana' },
          data: [{ xAxis: medX }, { yAxis: medY }] } },
      { type: 'scatter', symbolSize: 11, itemStyle: { color: '#0f4c5c' }, data: dest.map((p) => ({ value: [p.x, p.y], nome: p.nome, cd: p.cd })),
        label: { show: true, position: 'right', fontSize: 11, formatter: (p: { data: { nome: string } }) => p.data.nome } },
    ],
  });
  g.on('click', (p) => { const cd = (p.data as { cd?: string })?.cd; if (cd) aoClicar(cd); });
  return g;
}
