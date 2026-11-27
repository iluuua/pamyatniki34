import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';

// Track substantive source changes. A rebuild, bundled asset name or shared footer
// does not move every page's lastmod date.
const ledgerPath = 'content/page-revisions.json';
const pages = JSON.parse(await readFile('content/pages.json', 'utf8')).filter(page => page.published);
const checksum = value => createHash('sha256').update(value).digest('hex');
const sourceOf = page => JSON.stringify(Object.fromEntries(Object.entries(page)
  .filter(([key]) => !['date', 'dateModified', 'datePublished', 'cluster'].includes(key))
  .sort(([a], [b]) => a.localeCompare(b))));
const sources = new Map(pages.map(page => [page.path, sourceOf(page)]));
sources.set('/', await readFile('index.html', 'utf8'));
let previous = {};
try { previous = JSON.parse(await readFile(ledgerPath, 'utf8')).pages; }
catch (error) { if (error.code !== 'ENOENT') throw error; }
const now = new Date().toISOString();
const bootstrap = process.argv.includes('--bootstrap');
const check = process.argv.includes('--check');
const revisions = {};
for (const [path, source] of sources) {
  const hash = checksum(source);
  const old = previous[path];
  if (check && old?.sha256 !== hash) throw new Error(`Unrecorded content change: ${path}`);
  revisions[path] = old?.sha256 === hash ? old : {
    sha256: hash,
    // Baseline is the verified prior production release, never a guessed build mtime.
    lastmod: bootstrap ? '2026-10-09T22:08:18Z' : now,
  };
}
if (!check) await writeFile(ledgerPath, JSON.stringify({ version: 1, pages: revisions }, null, 2) + '\n');
console.log(`Content revisions: ${sources.size} pages; ${check ? 'verified' : 'recorded'}`);
