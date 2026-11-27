import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import vm from 'node:vm';

const source = (await readFile('app/analytics.js', 'utf8')).replace('export function trackEvent', 'function trackEvent');
function fixture(choice, product = false) {
  const handlers = {}, listeners = {}, scripts = [], observers = [];
  const stored = new Map(choice ? [['pamyatniki34_analytics_consent', choice]] : []);
  const panel = { hidden: true, querySelector: selector => ({ addEventListener: (_, fn) => { handlers[selector] = fn; } }) };
  const item = { dataset: { catalogId: 'reference-001', catalogName: 'Образец ограды', catalogCategory: 'Ограды' } };
  const document = {
    body: { dataset: { pageKind: product ? 'product' : 'category', pageCluster: 'monuments',
      ...(product ? { productId: 'F62', productName: 'Памятник Ф62' } : {}) } },
    querySelector: selector => selector === '.analytics-consent' ? panel : null,
    querySelectorAll: () => [item],
    createElement: () => ({}), head: { append: script => scripts.push(script) },
    addEventListener: (event, fn) => { (listeners[event] ||= []).push(fn); }
  };
  const context = vm.createContext({ document, window: {}, localStorage: {
    getItem: key => stored.get(key), setItem: (key, value) => stored.set(key, value)
  }, location: { pathname: '/katalog/model-f62/', reload() { context.reloaded = true; } },
  IntersectionObserver: class {
    constructor(callback) { this.callback = callback; this.observed = []; observers.push(this); }
    observe(el) { this.observed.push(el); } unobserve() {}
  } });
  vm.runInContext(source, context);
  return { context, handlers, listeners, scripts, observers, item, panel, stored };
}
const pending = fixture();
assert.equal(pending.scripts.length, 0, 'No network tags before consent');
assert.equal(pending.observers.length, 0, 'No catalogue tracking before consent');
assert.equal(pending.panel.hidden, false);
vm.runInContext("trackEvent('lead_submit')", pending.context);
assert.equal(pending.context.window.ym, undefined);
pending.handlers['.consent-reject']();
assert.equal(pending.scripts.length, 0);
assert.equal(pending.stored.get('pamyatniki34_analytics_consent'), 'denied');
assert.equal(fixture('denied').scripts.length, 0, 'Stored refusal is respected');

const granted = fixture();
granted.handlers['.consent-accept']();
assert.equal(granted.scripts.length, 2);
assert.equal(granted.observers.length, 1);
assert.equal(granted.context.window.ym.a[0][2].ecommerce, 'dataLayer');
const observer = granted.observers[0];
const ecommerce = () => granted.context.window.dataLayer.filter(event => event.ecommerce);
observer.callback([{ target: granted.item, isIntersecting: false, intersectionRatio: 0 }]);
observer.callback([{ target: granted.item, isIntersecting: true, intersectionRatio: 0.2 }]);
assert.equal(ecommerce().length, 0, 'Hidden and less-than-half-visible references are not impressions');
observer.callback([{ target: granted.item, isIntersecting: true, intersectionRatio: 0.6 }]);
observer.callback([{ target: granted.item, isIntersecting: true, intersectionRatio: 1 }]);
assert.equal(ecommerce().length, 1, 'Each reference gets one impression per page view');
assert.equal(ecommerce()[0].ecommerce.impressions[0].id, 'reference-001');
vm.runInContext("trackEvent('selection_apply')", granted.context);
const goal = granted.context.window.ym.a.at(-1);
assert.equal(goal[2], 'selection_apply');
assert.deepEqual(Object.keys(goal[3]).sort(), ['page_cluster', 'page_kind', 'page_path']);
assert.equal(JSON.stringify(ecommerce()).includes('price'), false);
assert.equal(JSON.stringify(ecommerce()).includes('purchase'), false);
assert.equal(JSON.stringify(goal).includes('phone'), false, 'Form/contact values are never sent');
granted.handlers['.consent-accept']();
assert.equal(granted.scripts.length, 2, 'Consent changes do not initialise duplicate tags');
granted.handlers['.consent-reject']();
assert.equal(granted.context.reloaded, true, 'Withdrawal reloads the page to stop tracking');
const detail = fixture('granted', true);
assert.equal(detail.context.window.dataLayer.find(event => event.ecommerce)?.ecommerce.detail.products[0].id, 'F62');
console.log('PASS: consent, withdrawal, catalogue visibility/deduplication, model detail, no prices/purchases/contact fields');
