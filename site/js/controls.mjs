// Select2 is progressive enhancement: native controls work while the local
// dependency bundle loads, and still work if it fails. No CDN or remote queries.
const locale = document.documentElement.lang || 'en';
const rtl = document.documentElement.dir === 'rtl';
const messages = {
  en: ['Search options', 'No results found', 'Remove selection', 'Clear all selections'],
  fa: ['جست‌وجوی گزینه‌ها', 'نتیجه‌ای پیدا نشد', 'حذف انتخاب', 'پاک کردن همه انتخاب‌ها'],
  ar: ['البحث في الخيارات', 'لا توجد نتائج', 'إزالة الاختيار', 'مسح جميع الاختيارات'],
  es: ['Buscar opciones', 'No se encontraron resultados', 'Eliminar selección', 'Borrar todas las selecciones'],
  tr: ['Seçeneklerde ara', 'Sonuç bulunamadı', 'Seçimi kaldır', 'Tüm seçimleri temizle'],
};
const [searchLabel, noResults, removeItem, removeAll] = messages[locale] || messages.en;
const vendor = new URL('./select2-vendor.js', import.meta.url);
let loading;
let languageQuery = () => location.search;
let controlsReady = false;

export function selectedValue(select) {
  return select.multiple ? [...select.selectedOptions].map(option => option.value).join('|') : select.value;
}

export function setSelectedValue(select, value) {
  if (select.multiple) {
    const values = new Set(value.split('|').filter(Boolean));
    for (const option of select.options) option.selected = values.has(option.value);
  } else select.value = value;
  // Select2 listens for change.select2; notify only the widget, not catalog listeners.
  if (window.jQuery?.fn?.select2 && select.classList.contains('select2-hidden-accessible')) {
    window.jQuery(select).trigger('change.select2');
  }
}

export function setLanguageQuery(getQuery) {
  languageQuery = getQuery;
}

function bindLanguage() {
  const select = document.querySelector('[data-language-picker]');
  select?.addEventListener('change', () => {
    const target = new URL(select.value, location.href);
    if (target.origin !== location.origin && target.origin !== 'https://meetarash.ir') return;
    target.search = languageQuery();
    target.hash = location.hash;
    location.assign(target);
  });
}
bindLanguage();

function labelFor(select) {
  return select.getAttribute('aria-label') || Array.from(select.labels || [])
    .map(label => [...label.childNodes].filter(node => node.nodeType === Node.TEXT_NODE)
      .map(node => node.textContent.trim()).join(' ')).join(' ').trim() || searchLabel;
}

function upgrade() {
  if (controlsReady) return;
  const $ = window.jQuery;
  if (!$?.fn?.select2) return;
  controlsReady = true;
  for (const select of document.querySelectorAll('select')) {
    const control = $(select);
    const label = labelFor(select);
    const empty = select.options[0]?.value === '' ? select.options[0].text : '';
    const placeholder = select.dataset.placeholder || empty;
    const dialog = select.closest('dialog');
    control.select2({
      width: '100%',
      dir: rtl ? 'rtl' : 'ltr',
      minimumResultsForSearch: 0,
      placeholder: placeholder || undefined,
      allowClear: Boolean(placeholder),
      closeOnSelect: !select.multiple,
      dropdownParent: dialog ? $(dialog) : $(document.body),
      language: {
        noResults: () => noResults,
        searching: () => searchLabel,
        removeItem: () => removeItem,
        removeAllItems: () => removeAll,
      },
    });
    const widget = select.nextElementSibling;
    // A wrapping label otherwise forwards widget clicks to the native select.
    widget.addEventListener('click', event => event.preventDefault());
    // Select2 attaches its own combobox/search labels. Keep the original field
    // name accessible, including controls whose placeholder is a selected value.
    const selection = widget.querySelector('.select2-selection');
    selection?.setAttribute('aria-label', label);
    widget.querySelector('.select2-search__field')?.setAttribute('aria-label', label + ' — ' + searchLabel);
    control.on('select2:open', () => {
      requestAnimationFrame(() => {
        const search = document.querySelector('.select2-container--open .select2-search--dropdown .select2-search__field') ||
          widget.querySelector('.select2-search__field');
        if (search) {
          search.setAttribute('aria-label', label + ' — ' + searchLabel);
          if (!select.multiple) search.placeholder = searchLabel;
          search.focus({preventScroll:true});
        }
      });
    });
    // Select2 triggers jQuery change; bridge synthetic changes to our existing
    // native listeners exactly once. FormData and shared URLs remain native.
    control.on('change.gems', event => {
      if (!event.originalEvent) select.dispatchEvent(new Event('change', {bubbles:true}));
    });
  }
  document.documentElement.dataset.select2 = 'ready';
}

function loadControls() {
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = vendor.href;
      script.async = true;
      script.onload = resolve;
      script.onerror = reject;
      document.head.append(script);
    }).then(upgrade).catch(() => {
      loading = undefined;
    });
  }
  return loading;
}

// After the first paint, upgrade in an idle period. A pointer/focus interaction
// can request the bundle sooner. This is independent of the lazy game catalog.
function startWhenIdle() {
  if ('requestIdleCallback' in window) requestIdleCallback(loadControls, {timeout:1500});
  else setTimeout(loadControls, 100);
}
if (document.readyState === 'complete') startWhenIdle();
else {
  window.addEventListener('load', startWhenIdle, {once:true});
  setTimeout(startWhenIdle, 1000); // do not wait indefinitely for remote preview images
}
for (const type of ['pointerover', 'focusin', 'pointerdown']) {
  document.addEventListener(type, event => {
    if (!controlsReady && event.target.closest?.('select')) void loadControls();
  }, {passive:true});
}
