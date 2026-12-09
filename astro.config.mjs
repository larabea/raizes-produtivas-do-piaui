// @ts-check
import { defineConfig } from 'astro/config';

// O endereço do GitHub Pages é https://USUARIO.github.io/REPOSITORIO/.
// No GitHub Actions, SITE_URL e BASE_PATH são definidos a partir do próprio repositório
// (ver .github/workflows/deploy.yml). Localmente, o padrão simula o subcaminho do Pages.
const base = process.env.BASE_PATH ?? '/raizes-produtivas-do-piaui/';
const site = process.env.SITE_URL ?? 'https://usuario.github.io';

export default defineConfig({
  site,
  base,
  trailingSlash: 'always',
  build: { format: 'directory', assets: 'assets' },
  vite: {
    build: { chunkSizeWarningLimit: 1600 },
  },
});
