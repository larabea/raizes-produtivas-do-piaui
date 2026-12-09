// Mapa coroplético com MapLibre GL JS desenhado apenas com os polígonos locais do IBGE
// (sem mapa base, sem token e sem provedor comercial).
import maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import { escapar, fmtValor, situacao, type Valor } from './dados';

export const COR_ZERO = '#ffffff';
export const COR_INDISPONIVEL = '#bfc5ca';
export const COR_SUPRIMIDO = '#4a5258';
export const PALETAS = {
  oliva: ['#e3e8c4', '#c3cc8b', '#9aa75c', '#707f33', '#46521a'],
  ocre: ['#f4e3bf', '#e6c584', '#d4a04f', '#b07a24', '#764f12'],
  petroleo: ['#d5e6ea', '#a3c7d0', '#6aa1b0', '#357a8c', '#0f4c5c'],
};

type Geo = GeoJSON.FeatureCollection<GeoJSON.Polygon | GeoJSON.MultiPolygon, { cd: string; nm: string }>;

export function quebrasQuantis(listas: Valor[][], classes = 5): number[] {
  const nums = listas.flat().filter((v): v is number => typeof v === 'number' && v > 0).sort((a, b) => a - b);
  if (!nums.length) return [];
  const q: number[] = [];
  for (let i = 1; i < classes; i++) {
    const x = nums[Math.min(nums.length - 1, Math.floor((i / classes) * nums.length))];
    if (!q.length || x > q[q.length - 1]) q.push(x);
  }
  const max = nums[nums.length - 1];
  if (!q.length || max > q[q.length - 1]) q.push(max);
  return q; // limites superiores das classes
}

export function corDe(v: Valor | undefined, quebras: number[], paleta: string[]): string {
  if (v === 'X') return COR_SUPRIMIDO;
  if (v === null || v === undefined) return COR_INDISPONIVEL;
  if (v === 0) return COR_ZERO;
  const n = quebras.length;
  for (let i = 0; i < n; i++) {
    if (v <= quebras[i]) return paleta[Math.round((i * (paleta.length - 1)) / Math.max(1, n - 1))];
  }
  return paleta[paleta.length - 1];
}

function bbox(geo: Geo): [number, number, number, number] {
  let [x0, y0, x1, y1] = [180, 90, -180, -90];
  const visitar = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === 'number') {
      const [x, y] = c as number[];
      x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
    } else if (Array.isArray(c)) c.forEach(visitar);
  };
  geo.features.forEach((f) => visitar(f.geometry.coordinates));
  return [x0, y0, x1, y1];
}

export class MapaCoropletico {
  private mapa: maplibregl.Map;
  private pronto: Promise<void>;
  private popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 8, className: 'popup-mapa' });
  private valores = new Map<string, Valor>();
  private unidade = '';
  private nomes = new Map<string, string>();
  private visiveis: Set<string> | null = null;

  constructor(el: HTMLElement, geo: Geo, aoClicar: (cd: string) => void) {
    geo.features.forEach((f) => this.nomes.set(f.properties.cd, f.properties.nm));
    const limites = bbox(geo);
    this.mapa = new maplibregl.Map({
      container: el,
      style: { version: 8, sources: {}, layers: [{ id: 'fundo', type: 'background', paint: { 'background-color': '#ffffff' } }] },
      bounds: limites,
      fitBoundsOptions: { padding: 12 },
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      attributionControl: false,
      cooperativeGestures: false,
      maxBounds: [limites[0] - 3, limites[1] - 3, limites[2] + 3, limites[3] + 3],
    });
    this.mapa.touchZoomRotate.disableRotation();
    this.mapa.keyboard.disableRotation();
    this.mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    this.mapa.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: 'Malha municipal: IBGE' }));
    const canvas = this.mapa.getCanvas();
    canvas.setAttribute('aria-label', 'Mapa dos municípios do Piauí. Use a busca ou a tabela para selecionar municípios pelo teclado.');
    this.pronto = new Promise((resolve) => {
      this.mapa.on('load', () => {
        this.mapa.addSource('mun', { type: 'geojson', data: geo, promoteId: 'cd' });
        this.mapa.addLayer({ id: 'mun-fill', type: 'fill', source: 'mun',
          paint: { 'fill-color': ['coalesce', ['feature-state', 'cor'], COR_INDISPONIVEL], 'fill-opacity': ['case', ['boolean', ['feature-state', 'apagado'], false], 0.25, 1] } });
        this.mapa.addLayer({ id: 'mun-borda', type: 'line', source: 'mun', paint: { 'line-color': '#8d9399', 'line-width': 0.4 } });
        this.mapa.addLayer({ id: 'mun-hover', type: 'line', source: 'mun', filter: ['==', ['get', 'cd'], ''], paint: { 'line-color': '#23272b', 'line-width': 1.5 } });
        this.mapa.addLayer({ id: 'mun-sel', type: 'line', source: 'mun', filter: ['in', ['get', 'cd'], ['literal', []]], paint: { 'line-color': '#0f4c5c', 'line-width': 2.6 } });
        this.mapa.on('mousemove', 'mun-fill', (e) => {
          const f = e.features?.[0];
          if (!f) return;
          const cd = String(f.properties?.cd);
          this.mapa.getCanvas().style.cursor = 'pointer';
          this.mapa.setFilter('mun-hover', ['==', ['get', 'cd'], cd]);
          const v = this.valores.get(cd);
          const fora = this.visiveis && !this.visiveis.has(cd);
          this.popup.setLngLat(e.lngLat).setHTML(
            `<strong>${escapar(this.nomes.get(cd) ?? cd)}</strong><br>${fora ? 'fora da abrangência selecionada' : `${escapar(fmtValor(v ?? null, this.unidade))}<br><small>${situacao(v ?? null)}</small>`}`,
          ).addTo(this.mapa);
        });
        this.mapa.on('mouseleave', 'mun-fill', () => {
          this.mapa.getCanvas().style.cursor = '';
          this.mapa.setFilter('mun-hover', ['==', ['get', 'cd'], '']);
          this.popup.remove();
        });
        this.mapa.on('click', 'mun-fill', (e) => {
          const cd = e.features?.[0]?.properties?.cd;
          if (cd) aoClicar(String(cd));
        });
        resolve();
      });
    });
  }

  async atualizar(valores: Map<string, Valor>, unidade: string, quebras: number[], paleta: string[], destacados: string[], visiveis: Set<string> | null) {
    await this.pronto;
    this.valores = valores;
    this.unidade = unidade;
    this.visiveis = visiveis;
    for (const cd of this.nomes.keys()) {
      this.mapa.setFeatureState({ source: 'mun', id: cd }, {
        cor: corDe(valores.has(cd) ? valores.get(cd) : null, quebras, paleta),
        apagado: visiveis ? !visiveis.has(cd) : false,
      });
    }
    this.mapa.setFilter('mun-sel', ['in', ['get', 'cd'], ['literal', destacados]]);
  }

  redimensionar() { this.mapa.resize(); }
  get instancia() { return this.mapa; }
}

export function legendaHtml(quebras: number[], paleta: string[], unidade: string, fmt: (v: number) => string): string {
  const itens: string[] = [];
  let ant = 0;
  quebras.forEach((q, i) => {
    const cor = paleta[Math.round((i * (paleta.length - 1)) / Math.max(1, quebras.length - 1))];
    itens.push(`<li><span class="amostra" style="background:${cor}"></span>${i === 0 ? 'até' : `${fmt(ant)} –`} ${fmt(q)}</li>`);
    ant = q;
  });
  itens.push(`<li><span class="amostra" style="background:${COR_ZERO}"></span>Zero</li>`);
  itens.push(`<li><span class="amostra" style="background:${COR_INDISPONIVEL}"></span>Indisponível</li>`);
  itens.push(`<li><span class="amostra" style="background:${COR_SUPRIMIDO}"></span>Suprimido pela fonte</li>`);
  itens.push(`<li class="sr-only">Unidade: ${escapar(unidade)}</li>`);
  return itens.join('');
}
