import { resolve } from 'node:path';
import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
const pages = JSON.parse(readFileSync(resolve(import.meta.dirname, 'content/pages.json'), 'utf8'));
export default defineConfig({
  base: './',
  build: { rolldownOptions: { input: {
    main: resolve(import.meta.dirname, 'index.html'),
    privacy: resolve(import.meta.dirname, 'privacy.html'),
    consent: resolve(import.meta.dirname, 'consent.html'),
    reviewConsent: resolve(import.meta.dirname, 'review-consent.html'),
    ...Object.fromEntries(pages.filter((page: { published: boolean }) => page.published).map((page: { path: string }) => [page.path.slice(1).replaceAll('/', '_'), resolve(import.meta.dirname, `.${page.path}index.html`)]))
  } } }
});
