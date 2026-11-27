import { readdir, readFile, writeFile } from 'node:fs/promises';
import { join, relative, sep } from 'node:path';

const root = 'dist';
const origin = 'https://pamyatniki34.ru';
const revisions = JSON.parse(await readFile('content/page-revisions.json', 'utf8')).pages;
const pages = JSON.parse(await readFile('content/pages.json', 'utf8')).filter(page => page.published);
const byPath = new Map(pages.map(page => [page.path, page]));
const catalog = new Map(JSON.parse(await readFile('content/catalog-items.json', 'utf8')).items.map(item => [item.id, item]));
const escape = value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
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
const homeImages = [];
for (const file of await htmlFiles(root)) {
  const html = await readFile(file, 'utf8');
  if (/<meta\b[^>]*name=["']robots["'][^>]*content=["'][^"']*noindex/i.test(html)) continue;
  const canonical = html.match(/<link\b[^>]*href=["']([^"']+)["'][^>]*rel=["']canonical["']/i)?.[1];
  if (!canonical) continue;
  const path = relative(root, file).split(sep).join('/');
  const expected = path === 'index.html' ? `${origin}/` : `${origin}/${path.replace(/index\.html$/, '')}`;
  if (canonical !== expected) throw new Error(`Canonical mismatch: ${file}`);
  urls.push(canonical);
  if (canonical === origin + '/') {
    for (const match of html.matchAll(/<img\b[^>]*src=["']([^"']+)["']/g)) {
      if (!/^https?:/.test(match[1])) homeImages.push(new URL(match[1], origin + '/').href);
    }
  }
}
urls.sort();
const imageReferences = page => [...new Set([
  ...(page?.image ? [origin + '/images/' + page.image] : []),
  ...(page?.catalogGroups || []).flatMap(group => group.items.map(id => origin + '/images/' + catalog.get(id).image)),
])];
const xml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n${urls.map(url => {
  const path = new URL(url).pathname;
  if (!revisions[path]) throw new Error(`Missing revision: ${path}`);
  const images = (path === '/' ? [...new Set(homeImages)] : imageReferences(byPath.get(path))).slice(0, 1000);
  return `  <url><loc>${escape(url)}</loc><lastmod>${escape(revisions[path].lastmod)}</lastmod>${images.map(image => `<image:image><image:loc>${escape(image)}</image:loc></image:image>`).join('')}</url>`;
}).join('\n')}\n</urlset>\n`;
await writeFile(join(root, 'sitemap.xml'), xml);
const videos = pages.filter(page => page.video);
const videoXml = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">\n${videos.map(page => {
  const video = page.video;
  const seconds = Math.round(Number(video.duration.match(/^PT([\d.]+)S$/)?.[1]));
  if (!Number.isFinite(seconds) || seconds < 1) throw new Error(`Invalid video duration: ${page.path}`);
  return `  <url><loc>${escape(origin + page.path)}</loc><video:video><video:thumbnail_loc>${escape(origin + video.thumbnailUrl)}</video:thumbnail_loc><video:title>${escape(video.name)}</video:title><video:description>${escape(video.description)}</video:description><video:content_loc>${escape(origin + video.contentUrl)}</video:content_loc><video:duration>${seconds}</video:duration><video:publication_date>${escape(video.uploadDate)}</video:publication_date></video:video></url>`;
}).join('\n')}\n</urlset>\n`;
await writeFile(join(root, 'video-sitemap.xml'), videoXml);
console.log(`Sitemap: ${urls.length} canonical published URL(s), ${videos.length} video(s), catalogue images`);
