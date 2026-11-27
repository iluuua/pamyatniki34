import { readFile, writeFile, access } from 'node:fs/promises';
import { join } from 'node:path';

const origin = 'https://pamyatniki34.ru';
const pages = JSON.parse(await readFile('content/pages.json', 'utf8'))
  .filter(page => page.published === true);
const clean = value => String(value).replace(/\s+/g, ' ').trim()
  .replaceAll('\\', '\\\\').replaceAll('[', '\\[').replaceAll(']', '\\]');
const seen = new Set();
for (const page of pages) {
  if (!/^\/(?:uslugi|stati|katalog|raboty|informaciya)\/(?:[a-z0-9-]+\/)?$/.test(page.path) || seen.has(page.path)) {
    throw new Error(`Invalid or duplicate published page: ${page.path}`);
  }
  seen.add(page.path);
  await access(join('dist', page.path.slice(1), 'index.md'));
}
await access('dist/index.md');
const links = kind => pages.filter(page => page.kind === kind)
  .map(page => `- [${clean(page.h1)}](${origin}${page.path}index.md): ${clean(page.intro)}`)
  .join('\n');
const text = `# Мастерская памятников в Волгограде

> Изготовление памятников из гранита и мрамора, установка, ограды, благоустройство и уход за местами захоронения в Волгограде и Волгоградской области.

Мастерская находится по адресу: Волгоград, Ангарская улица, 104.
Телефон: +7 (933) 069-39-21.
Telegram: [Написать в мастерскую](https://t.me/Rutialvolgograd).
MAX: [Написать в мастерскую](https://max.ru/u/f9LHodD0cOJLyJewhE9x8UO82qZJst5mzitVIepa8aP8voxMmpGcL3Qi8Zs).
ИП Осадчая Валентина Владимировна. ИНН 344200867120, ОГРНИП 326344300134679.
Стоимость, сроки и состав работ согласуются с мастерской по конкретному заказу.
Ссылки ниже ведут на Markdown-версии опубликованных страниц сайта.

## Мастерская

- [Главная страница](${origin}/index.md): услуги, фотографии работ, порядок заказа и контакты мастерской.
${links('collection')}
${links('information')}
${links('selection')}

## Каталог

${links('category')}
${links('product')}

## Примеры работ

${links('case')}

## Вопросы и ответы

${links('faq')}

## Услуги

${links('service')}

## Статьи

${links('article')}

## Optional

- [Карта сайта](${origin}/sitemap.xml): канонические адреса опубликованных страниц.
- [Правила обхода](${origin}/robots.txt): разрешения на обход и использование публичных материалов.
`;
await writeFile('dist/llms.txt', text, 'utf8');
console.log(`llms.txt: ${pages.length + 1} public Markdown links`);
