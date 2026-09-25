import { resolve } from 'node:path';
import { defineConfig } from 'vite';
export default defineConfig({
  base: './',
  build: { rolldownOptions: { input: {
    main: resolve(import.meta.dirname, 'index.html'),
    privacy: resolve(import.meta.dirname, 'privacy.html'),
    consent: resolve(import.meta.dirname, 'consent.html')
  } } }
});
