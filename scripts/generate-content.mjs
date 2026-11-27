import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';

const origin = 'https://pamyatniki34.ru';
const pages = JSON.parse(await readFile('content/pages.json', 'utf8')).filter(page => page.published);
const catalog = JSON.parse(await readFile('content/catalog-items.json', 'utf8')).items;
const catalogById = new Map(catalog.map(item => [item.id, item]));
const home = await readFile('index.html', 'utf8');
const component = pattern => {
  const match = home.match(pattern);
  if (!match) throw new Error(`Missing shared component: ${pattern}`);
  return match[0];
};
const header = component(/<div class="top-address[\s\S]*?<\/header>(?:<\/div>)?/)
  .replace(/href="#([^"]+)"/g, 'href="/#$1"');
const brandLinks = component(/<link href="\/images\/workshop-favicon[^>]+>\s*<link href="\/images\/workshop-touch[^>]+>/);
const contactSection = component(/<section class="lead-section[\s\S]*?<\/section>/);
const footer = component(/<footer[\s\S]*?<\/footer>/)
  .replace(/href="#([^"]+)"/g, 'href="/#$1"');
const consent = component(/<aside[^>]*class="analytics-consent"[\s\S]*?<\/aside>/);
const photoViewer = component(/<dialog[^>]*class="photo-viewer"[\s\S]*?<\/dialog>/)
  .replace('aria-label="Фотография работы"', 'aria-label="Изображение из каталога"');
const escape = value => value.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
// Keep analytics consent boilerplate out of search snippets.
// Google uses data-nosnippet on div; Yandex uses a closed, non-nested noindex fragment.
const excludeSnippet = html => `<div class="snippet-excluded" data-nosnippet><noindex>${html}</noindex></div>`;
const byPath = new Map(pages.map(page => [page.path, page]));
const plainText = html => html.replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const cards = page => {
  const related = (page.related || []).map(path => {
    if (!byPath.has(path)) throw new Error(`Missing related page: ${path}`);
    return byPath.get(path);
  });
  return related.slice(0, 3).map(item => `<article><h3><a href="${item.path}">${escape(item.h1)}</a></h3></article>`).join('\n');
};
const productCard = item => `<figure class="catalog-product" id="${item.id}" data-catalog-id="${item.id}" data-catalog-name="${escape(item.title)}" data-catalog-category="${escape(item.section)}"><a class="gallery-open" href="/images/${item.image}" aria-label="${escape('Увеличить: ' + item.title)}"><img src="/images/${item.thumbnail}" width="${item.width}" height="${item.height}" alt="${escape(item.alt)}" loading="lazy" decoding="async" data-full-image="/images/${item.image}"/></a><figcaption><h3>${escape(item.title)}</h3></figcaption></figure>`;
const productGrid = items => `<div class="product-grid">${items.map(productCard).join('\n')}</div>`;
const catalogGroups = page => (page.catalogGroups || []).map(group => {
  const items = group.items.map(id => {
    const item = catalogById.get(id);
    if (!item) throw new Error(`Missing catalog illustration: ${id}`);
    return item;
  });
  if (!items.length) return '';
  return `<section class="catalog-products"><h2>${escape(group.heading)}</h2>${group.intro ? `<p class="catalog-note">${escape(group.intro)}</p>` : ''}${productGrid(items)}</section>`;
}).join('\n');

for (const page of pages) {
  if (!/^\/(?:uslugi|stati|katalog|raboty|informaciya)\/(?:[a-z0-9-]+\/)?$/.test(page.path)) throw new Error(`Invalid page path ${page.path}`);
  const url = origin + page.path;
  const group = page.path.split('/')[1];
  const sectionName = {uslugi:'Услуги',stati:'Статьи и ответы',katalog:'Каталог',raboty:'Наши работы',informaciya:'Мастерская'}[group];
  const sectionUrl = `/${group}/`;
  const isArticle = page.kind === 'article' || page.kind === 'case';
  const questions = page.kind === 'faq' ? page.questions : [];
  if (page.kind === 'faq' && (!Array.isArray(questions) || !questions.length ||
      questions.some(item => typeof item.question !== 'string' || !item.question.trim() || typeof item.answer !== 'string' || !item.answer.trim()) ||
      new Set(questions.map(item => item.question)).size !== questions.length)) {
    throw new Error(`Invalid FAQ questions: ${page.path}`);
  }
  const body = page.kind === 'faq' ? questions.map(item => `<section class="faq-entry"><h2>${escape(item.question)}</h2><p>${item.answer}</p></section>`).join('\n') : page.body.replace(
    /<a href="(\/images\/[^"\s]+)"[^>]*>(<img\b[^>]*>)<\/a>/g,
    '<a class="gallery-open" href="$1">$2</a>',
  );
  const activeHref = page.path === '/informaciya/kontakty/' ? page.path : sectionUrl;
  const pageHeader = header.replace(`<a href="${activeHref}">`, `<a href="${activeHref}" aria-current="${page.path === activeHref ? 'page' : 'location'}">`);
  const breadcrumb = [{ '@type': 'ListItem', position: 1, name: 'Главная', item: origin + '/' }];
  if (page.kind !== 'collection') breadcrumb.push({ '@type': 'ListItem', position: 2, name: sectionName, item: origin + sectionUrl });
  breadcrumb.push({ '@type': 'ListItem', position: breadcrumb.length + 1, name: page.h1, item: url });
  const data = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: breadcrumb },
    { '@context': 'https://schema.org', '@type': page.kind === 'faq' ? 'FAQPage' : isArticle ? 'Article' : page.kind === 'service' ? 'Service' : page.kind === 'collection' ? 'CollectionPage' : 'WebPage',
      ...(isArticle ? {
        '@id': url + '#article', url, headline: page.h1,
        ...(page.date ? { datePublished: page.date, dateModified: page.dateModified || page.date } : {}),
        author: { '@type': 'Organization', '@id': origin + '/#workshop', name: 'Мастерская памятников', url: origin + '/informaciya/o-masterskoy/' },
        publisher: { '@type': 'Organization', '@id': origin + '/#workshop', name: 'Мастерская памятников', url: origin + '/' },
        articleSection: page.kind === 'case' ? 'Работы мастерской' : 'Выбор и уход за памятником',
        articleBody: plainText(body), inLanguage: 'ru', mainEntityOfPage: url,
        ...(page.image ? { image: origin + '/images/' + page.image } : {}),
      } : { name: page.h1, url }),
      ...(page.kind === 'service' ? { provider: { '@id': origin + '/#workshop' }, areaServed: { '@type': 'AdministrativeArea', name: 'Волгоградская область' } } : {}),
      ...(page.kind === 'faq' ? { mainEntity: questions.map(item => ({ '@type': 'Question', name: item.question, acceptedAnswer: { '@type': 'Answer', text: item.answer } })) } : {}),
      // Samples have no published offer or product review to support Product rich results.
      ...(page.kind === 'product' ? { about: {
        '@type': 'Thing', name: page.h1, identifier: page.model,
        image: origin + '/images/' + page.image, url,
      } } : {}),
      description: page.description }
  ];
  if (page.video) data.push({'@context':'https://schema.org','@type':'VideoObject','@id':url+'#video',...page.video,
    thumbnailUrl:origin+page.video.thumbnailUrl,contentUrl:origin+page.video.contentUrl,
    transcript:page.video.transcript,mainEntityOfPage:url,inLanguage:'ru'});
  const imagePath = page.image ? `/images/${page.image}` : '';
  const editorial = page.image?.startsWith('editorial/');
  const portraitPhoto = !editorial && page.imageHeight > 1.15 * page.imageWidth;
  const image = imagePath ? `<figure class="content-photo${editorial ? ' is-editorial' : portraitPhoto ? ' is-portrait' : ''}"><a class="gallery-open" href="${imagePath}" aria-label="Открыть изображение"><img src="${imagePath}" alt="${escape(page.imageAlt)}" width="${page.imageWidth || 960}" height="${page.imageHeight || 960}" fetchpriority="high"/></a></figure>` : '';
  const relatedCards = cards(page);
  const dateLabel = page.date ? new Intl.DateTimeFormat('ru-RU', {day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(page.date)) : '';
  const modifiedLabel = page.dateModified && page.dateModified !== page.date ? new Intl.DateTimeFormat('ru-RU', {day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(page.dateModified)) : '';
  const html = `<!DOCTYPE html>
<html lang="ru"><head>
<meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>${escape(page.title)}</title><meta name="description" content="${escape(page.description)}"/>
<link href="${url}" rel="canonical"/><meta name="robots" content="index, follow, max-image-preview:large"/>
<link href="${origin}/llms.txt" rel="describedby" type="text/plain"/>
<meta property="og:locale" content="ru_RU"/><meta property="og:type" content="${isArticle ? 'article' : 'website'}"/>
<meta property="og:title" content="${escape(page.title)}"/><meta property="og:description" content="${escape(page.description)}"/><meta property="og:url" content="${url}"/>
<meta property="og:image" content="${origin}/images/${page.image || 'work-01-960.webp'}"/><meta name="twitter:card" content="summary_large_image"/>
<meta name="twitter:title" content="${escape(page.title)}"/><meta name="twitter:description" content="${escape(page.description)}"/>
${brandLinks}<meta name="theme-color" content="#1b1b19"/>
<link href="/fonts/fonts.css" rel="stylesheet"/><link href="/app/globals.css" rel="stylesheet"/><link href="/app/content.css" rel="stylesheet"/>
<script type="application/ld+json">${JSON.stringify(data).replaceAll('<', '\\u003c')}</script><script src="/app/site.js" type="module"></script>
</head><body class="content-page" data-page-kind="${page.kind}" data-page-cluster="${escape(page.cluster || group)}"${page.kind === 'product' ? ` data-product-id="${page.model}" data-product-name="${escape(page.h1)}"` : ''}><a class="skip" href="#main">Перейти к содержанию</a>
${pageHeader}
<main id="main">
<div class="content-masthead"><div class="wrap">
<nav class="breadcrumbs" aria-label="Путь к странице"><a href="/">Главная</a><span aria-hidden="true">/</span>${page.kind === 'collection' ? `<span aria-current="page">${sectionName}</span>` : `<a href="${sectionUrl}">${sectionName}</a>`}</nav>
<section class="content-hero${image ? ' with-photo' : ''}"><div><h1>${escape(page.h1)}</h1><p class="content-intro">${escape(page.intro)}</p>${page.date ? `<p class="article-byline">Мастерская памятников · <time datetime="${page.date}">${dateLabel}</time>${modifiedLabel ? ` · Обновлено <time datetime="${page.dateModified}">${modifiedLabel}</time>` : ''}</p>` : page.kind === 'service' ? '<a class="button" href="#request">Обсудить заказ</a>' : ''}</div>${image}</section>
</div></div>
<div class="wrap content-main">
${catalogGroups(page)}
<article id="article" class="content-body${page.kind === 'collection' || page.kind === 'category' ? ' content-wide' : ''}">${body}</article>
${relatedCards ? `<section class="content-related" aria-labelledby="related-heading"><h2 id="related-heading">По теме</h2><div class="content-cards">${relatedCards}</div></section>` : ''}
</div>
<div class="content-contact">${contactSection}</div></main>${footer}${excludeSnippet(consent)}${image || page.catalogGroups?.length || body.includes('class="gallery-open"') ? photoViewer : ''}</body></html>\n`;
  const file = join(page.path.slice(1), 'index.html');
  await mkdir(dirname(file), { recursive: true });
  await writeFile(file, html);
}
console.log(`Content: ${pages.length} published page(s)`);
