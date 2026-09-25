const menuButton = document.querySelector('.menu-button');
const navigation = document.querySelector('#navigation');
function closeMenu() {
  navigation.classList.remove('open');
  menuButton.setAttribute('aria-expanded', 'false');
  menuButton.setAttribute('aria-label', 'Открыть меню');
}
menuButton.addEventListener('click', () => {
  const opened = navigation.classList.toggle('open');
  menuButton.setAttribute('aria-expanded', String(opened));
  menuButton.setAttribute('aria-label', opened ? 'Закрыть меню' : 'Открыть меню');
});
navigation.querySelectorAll('a').forEach(link => link.addEventListener('click', closeMenu));
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && navigation.classList.contains('open')) {
    closeMenu();
    menuButton.focus();
  }
});
window.matchMedia('(min-width: 851px)').addEventListener('change', closeMenu);

// No scroll-blocking listeners or hidden sections: text is readable immediately.
for (const image of document.querySelectorAll('img')) {
  const showImage = () => image.classList.add('media-loaded');
  if (image.complete && image.naturalWidth) showImage();
  else image.addEventListener('load', showImage, { once: true });
}

const viewer = document.querySelector('.photo-viewer');
const viewerContent = viewer.querySelector('.photo-viewer-content');
const closePhoto = () => viewer.close();
viewer.querySelector('.photo-close').addEventListener('click', closePhoto);
viewer.addEventListener('click', event => {
  if (event.target === viewer) closePhoto();
});
for (const link of document.querySelectorAll('.gallery-open')) {
  link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    if (typeof viewer.showModal !== 'function') return;
    event.preventDefault();
    const source = link.querySelector('.photo-frame') || link.querySelector('img');
    const photo = source.cloneNode(true);
    const image = photo.tagName === 'IMG' ? photo : photo.querySelector('img');
    image.removeAttribute('srcset');
    image.removeAttribute('sizes');
    image.setAttribute('fetchpriority', 'high');
    if (photo.classList.contains('photo-frame')) {
      const scale = Number(photo.style.getPropertyValue('--crop-scale'));
      photo.style.setProperty('--display-ratio', String(Number(image.width) / (Number(image.height) / scale)));
    }
    viewerContent.replaceChildren(photo);
    viewer.showModal();
  });
}
viewer.addEventListener('close', () => viewerContent.replaceChildren());

const METRIKA_ID = 113059101;
const GA4_ID = 'G-X1NK8PZYNS';
const consentPanel = document.querySelector('.analytics-consent');
const consentKey = 'pamyatniki34_analytics_consent';
let analyticsStarted = false;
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
  window.ym(METRIKA_ID, 'init', { clickmap: true, trackLinks: true, accurateTrackBounce: true, webvisor: true });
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
    window.gtag('config', GA4_ID);
    const gaScript = document.createElement('script');
    gaScript.async = true;
    gaScript.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(GA4_ID)}`;
    document.head.append(gaScript);
  }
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

function trackEvent(name, gaName = name) {
  if (!analyticsStarted) return;
  window.ym?.(METRIKA_ID, 'reachGoal', name);
  if (GA4_ID) window.gtag?.('event', gaName);
}
document.addEventListener('click', event => {
  const link = event.target.closest('a[href]');
  if (!link) return;
  const href = link.getAttribute('href');
  if (href.startsWith('tel:')) trackEvent('click_phone');
  else if (href.startsWith('https://max.ru/')) trackEvent('click_max');
  else if (href.startsWith('https://t.me/')) trackEvent('click_telegram');
});

const leadForm = document.querySelector('#lead-form');
const contactValue = leadForm.querySelector('.contact-value');
const contactInput = contactValue.querySelector('input');
const contactLabel = contactValue.querySelector('span');
const leadStatus = leadForm.querySelector('.lead-status');
const submitButton = leadForm.querySelector('[type="submit"]');
let submissionKey;
function updateContactField() {
  const method = leadForm.elements.contact_method.value;
  contactValue.hidden = method === 'phone';
  contactInput.required = method !== 'phone';
  contactInput.autocomplete = method === 'telegram' ? 'off' : 'tel';
  contactInput.inputMode = method === 'telegram' ? 'text' : 'tel';
  contactLabel.textContent = method === 'telegram' ? 'Ник @username или номер Telegram' : 'Номер для связи в мессенджере';
}
leadForm.querySelectorAll('[name="contact_method"]').forEach(input => input.addEventListener('change', updateContactField));
updateContactField();
leadForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (submitButton.disabled) return;
  leadStatus.textContent = '';
  leadStatus.dataset.error = 'false';
  const phone = leadForm.elements.phone;
  phone.setCustomValidity(/^\+?[0-9 ()-]{10,22}$/.test(phone.value.trim()) ? '' : 'Проверьте номер телефона');
  phone.addEventListener('input', () => phone.setCustomValidity(''), { once: true });
  if (!leadForm.reportValidity()) return;
  submissionKey ||= crypto.randomUUID();
  const url = new URL(location.href);
  const source = {};
  for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term', 'yclid', 'gclid']) {
    const value = url.searchParams.get(key);
    if (value && /^[A-Za-z0-9._~-]{1,120}$/.test(value)) source[key] = value;
  }
  const method = leadForm.elements.contact_method.value;
  const body = {
    submission_key: submissionKey,
    name: leadForm.elements.name.value.trim(),
    phone: phone.value.trim(),
    request: leadForm.elements.request.value.trim(),
    contact_method: method,
    contact_value: method === 'phone' ? phone.value.trim() : contactInput.value.trim(),
    consent: leadForm.elements.consent.checked,
    website: leadForm.elements.website.value,
    page: location.pathname,
    source
  };
  submitButton.disabled = true;
  leadStatus.textContent = 'Сохраняем заявку…';
  try {
    const response = await fetch('/api/leads', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      cache: 'no-store',
      credentials: 'same-origin'
    });
    const result = await response.json().catch(() => ({ ok: false, error: 'Не удалось сохранить заявку. Попробуйте позже.' }));
    if (!response.ok || !result.ok) throw new Error(result.error || 'Не удалось сохранить заявку. Попробуйте ещё раз.');
    if (!result.duplicate) trackEvent('lead_submit', 'generate_lead');
    leadStatus.textContent = 'Заявка сохранена. Мы свяжемся с вами.';
    leadForm.reset();
    updateContactField();
    submissionKey = undefined;
  } catch (error) {
    leadStatus.dataset.error = 'true';
    leadStatus.textContent = error.message || 'Не удалось сохранить заявку. Попробуйте ещё раз.';
  } finally {
    submitButton.disabled = false;
  }
});
