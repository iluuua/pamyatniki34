import { readdir, readFile, writeFile } from 'node:fs/promises';
import { join, relative, sep } from 'node:path';

const root = 'dist';
const origin = 'https://pamyatniki34.ru';
async function htmlFiles(dir) {
  const found = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) found.push(...await htmlFiles(path));
    else if (entry.name.endsWith('.html')) found.push(path);
  }
  return found;
}

const urls = [];
for (const file of await htmlFiles(root)) {
  const html = await readFile(file, 'utf8');
  if (/<meta\b[^>]*name=["']robots["'][^>]*content=["'][^"']*noindex/i.test(html)) continue;
  const canonical = html.match(/<link\b[^>]*href=["']([^"']+)["'][^>]*rel=["']canonical["']/i)?.[1];
  if (!canonical) continue;
  const path = relative(root, file).split(sep).join('/');
  const expected = path === 'index.html' ? `${origin}/` : `${origin}/${path.replace(/index\.html$/, '')}`;
  if (canonical !== expected) throw new Error(`Canonical mismatch: ${file}`);
  urls.push(canonical);
}
urls.sort();
const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.map(url => `  <url><loc>${url.replaceAll('&', '&amp;')}</loc></url>`).join('\n')}\n</urlset>\n`;
await writeFile(join(root, 'sitemap.xml'), xml);
console.log(`Sitemap: ${urls.length} canonical published URL(s)`);
