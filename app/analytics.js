const METRIKA_ID = 113059101;
const GA4_ID = 'G-X1NK8PZYNS';
const consentPanel = document.querySelector('.analytics-consent');
const consentKey = 'pamyatniki34_analytics_consent';
let analyticsStarted = false;
const pageContext = () => ({
  page_path: location.pathname,
  page_kind: document.body.dataset.pageKind || (location.pathname === '/' ? 'home' : 'info'),
  page_cluster: document.body.dataset.pageCluster || (location.pathname === '/' ? 'home' : 'info')
});
function consentChoice() {
  try { return localStorage.getItem(consentKey); } catch { return null; }
}
function storeConsent(choice) {
  try { localStorage.setItem(consentKey, choice); } catch { /* storage can be disabled */ }
}
function startAnalytics() {
  if (analyticsStarted) return;
  analyticsStarted = true;
  window.ym = window.ym || function (...args) { (window.ym.a = window.ym.a || []).push(args); };
  window.ym.l = Date.now();
  const metrikaScript = document.createElement('script');
  metrikaScript.async = true;
  metrikaScript.src = 'https://mc.yandex.ru/metrika/tag.js';
  document.head.append(metrikaScript);
  window.dataLayer = window.dataLayer || [];
  window.ym(METRIKA_ID, 'init', { clickmap: true, trackLinks: true, accurateTrackBounce: true, webvisor: true,
    ecommerce: 'dataLayer', params: pageContext() });
  if (GA4_ID) {
    window.dataLayer = window.dataLayer || [];
    // Google tag's documented snippet queues the Arguments object.
    // eslint-disable-next-line prefer-rest-params
    window.gtag = function () { window.dataLayer.push(arguments); };
    window.gtag('js', new Date());
    window.gtag('consent', 'default', {
      analytics_storage: 'granted',
      ad_storage: 'denied',
      ad_user_data: 'denied',
      ad_personalization: 'denied'
    });
    window.gtag('set', { allow_google_signals: false, allow_ad_personalization_signals: false });
    window.gtag('config', GA4_ID, pageContext());
    const gaScript = document.createElement('script');
    gaScript.async = true;
    gaScript.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA4_ID)}`;
    document.head.append(gaScript);
  }
  startCatalogAnalytics();
}
function setConsent(choice) {
  storeConsent(choice);
  consentPanel.hidden = true;
  if (choice === 'granted') startAnalytics();
  else if (analyticsStarted) location.reload();
}
consentPanel.querySelector('.consent-accept').addEventListener('click', () => setConsent('granted'));
consentPanel.querySelector('.consent-reject').addEventListener('click', () => setConsent('denied'));
if (consentChoice() === 'granted') startAnalytics();
else if (consentChoice() !== 'denied') consentPanel.hidden = false;
document.querySelector('.analytics-settings')?.addEventListener('click', () => { consentPanel.hidden = false; });

export function trackEvent(name, gaName = name) {
  if (!analyticsStarted) return;
  const parameters = pageContext();
  window.ym?.(METRIKA_ID, 'reachGoal', name, parameters);
  if (GA4_ID) window.gtag?.('event', gaName, parameters);
}
function catalogProduct(element) {
  return { id: element.dataset.catalogId, name: element.dataset.catalogName,
    category: element.dataset.catalogCategory, list: location.pathname };
}
function startCatalogAnalytics() {
  // Catalogue drawings are references. Track interest only; no invented prices,
  // stock, revenue or purchase events. Form values never enter the data layer.
  const product = document.body.dataset.productId;
  if (product) window.dataLayer.push({ ecommerce: { detail: { products: [{ id: product,
    name: document.body.dataset.productName, category: 'Памятники' }] } } });
  const viewed = new Set();
  const observer = new IntersectionObserver(entries => {
    const impressions = [];
    for (const entry of entries) {
      const element = entry.target;
      if (!entry.isIntersecting || entry.intersectionRatio < 0.5 || viewed.has(element.dataset.catalogId)) continue;
      viewed.add(element.dataset.catalogId);
      impressions.push(catalogProduct(element));
      observer.unobserve(element);
    }
    if (impressions.length) window.dataLayer.push({ ecommerce: { impressions } });
  }, { threshold: 0.5 });
  document.querySelectorAll('[data-catalog-id]').forEach(element => observer.observe(element));
  document.addEventListener('click', event => {
    const item = event.target.closest('[data-catalog-id] a');
    if (item) window.dataLayer.push({ ecommerce: { click: { products: [catalogProduct(item.closest('[data-catalog-id]'))] } } });
  });
}
document.addEventListener('click', event => {
  const link = event.target.closest('a[href]');
  if (!link) return;
  const href = link.getAttribute('href');
  if (href.startsWith('tel:')) trackEvent('click_phone');
  else if (href.startsWith('https://max.ru/')) trackEvent('click_max');
  else if (href.startsWith('https://t.me/')) trackEvent('click_telegram');
});
