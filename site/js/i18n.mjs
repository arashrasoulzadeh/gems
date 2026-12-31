// A small locale payload is embedded in translated static pages;
// no translation API or extra initial request is required.
export const locale = document.documentElement.lang || 'en';
let translations = {};
try {
  const data = document.getElementById('locale-data');
  if (data) translations = JSON.parse(data.textContent);
} catch {
  // English fallbacks keep the UI usable if a localized page is malformed.
}

export function t(key, values = {}) {
  let value = translations[key] || key;
  for (const [name, replacement] of Object.entries(values)) {
    value = value.replaceAll('{' + name + '}', String(replacement));
  }
  return value;
}

const formatter = new Intl.NumberFormat(locale);
export const num = value => formatter.format(value);

