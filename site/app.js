import {
  DEFAULT_FILTERS, FILTER_KEYS, MODES, PAGE_SIZE, filterGames,
  indexGame, parseState, safeUrl, serializeState, validGame,
} from './js/catalog.mjs';
import {$, renderCards, updateBookmark, watchPreviews} from './js/view.mjs';
import {t, num, bindLanguageLinks} from './js/i18n.mjs';

const REPO = 'https://github.com/arashrasoulzadeh/gems';
const grid = $('#grid');
const feedback = $('#feedback');
const saved = readSavedGames();
let mode = 'all';
let limit = PAGE_SIZE;
let catalogPromise;
let requestVersion = 0;
let searchTimer;

function readSavedGames() {
  try {
    const items = JSON.parse(localStorage.getItem('gems.saved') || '[]');
    return new Set(Array.isArray(items) ? items.filter(id => typeof id === 'string') : []);
  } catch {
    return new Set();
  }
}

function getFilters() {
  return Object.fromEntries(FILTER_KEYS.map(key => [key, $('#' + key).value]));
}

function setMode(value) {
  mode = MODES.includes(value) ? value : 'all';
  for (const button of document.querySelectorAll('[data-filter]')) {
    const active = button.dataset.filter === mode;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  }
}

function setView(list) {
  grid.classList.toggle('list', list);
  $('#view').textContent = t(list ? '☰ List' : '▦ Grid');
  $('#view').setAttribute('aria-pressed', String(list));
  try { localStorage.setItem('gems.view', list ? 'list' : 'grid'); } catch {}
}

function updateSavedCount() {
  $('#nav-saved').textContent = t('♡ Saved') + (saved.size ? ' (' + num(saved.size) + ')' : '');
  for (const button of grid.querySelectorAll('[data-game-id]')) updateBookmark(button, saved);
}

// The static homepage is already fully useful. Fetch the compact, content-hashed
// browsing index only when a visitor actually needs the full collection.
function getCatalog() {
  if (!catalogPromise) {
    const url = document.documentElement.dataset.catalog;
    catalogPromise = fetch(url, {cache:'force-cache'})
      .then(response => {
        if (!response.ok) throw new Error('Catalog HTTP ' + response.status);
        return response.json();
      })
      .then(data => {
        if (!Array.isArray(data.games)) throw new Error('Invalid browsing index');
        return data.games.filter(validGame).map(indexGame);
      })
      .catch(error => {
        catalogPromise = undefined; // allow recovery on the next interaction
        throw error;
      });
  }
  return catalogPromise;
}

function syncUrl(filters) {
  const query = serializeState(filters, mode);
  history.replaceState(null, '', location.pathname + (query ? '?' + query : '') + location.hash);
}

async function render() {
  const version = ++requestVersion;
  grid.setAttribute('aria-busy', 'true');
  try {
    const catalog = await getCatalog();
    if (version !== requestVersion) return;
    const filters = getFilters();
    const results = filterGames(catalog, filters, mode, saved);
    $('#count').textContent = t('{shown} of {total} games', {shown:num(results.length), total:num(catalog.length)});
    renderCards(grid, results, saved, mode, limit);
    const remaining = Math.max(0, results.length - limit);
    $('#more').hidden = remaining === 0;
    $('#more').textContent = t('Load more games ({n} remaining)', {n:num(remaining)});
    const active = FILTER_KEYS.filter(key =>
      key !== 'sort' && key !== 'search' && filters[key]).length;
    $('#filter-count').textContent = active ? t('{n} active', {n:num(active)}) : '';
    syncUrl(filters);
    feedback.textContent = '';
  } catch (error) {
    if (version === requestVersion) {
      feedback.textContent = t('Could not load the full catalog. Try again or browse the complete directory.');
      console.error(error);
    }
  } finally {
    if (version === requestVersion) grid.removeAttribute('aria-busy');
  }
}

function resetFilters() {
  for (const key of FILTER_KEYS) $('#' + key).value = DEFAULT_FILTERS[key];
  for (const key of ['technology', 'company']) syncMulti(key, '');
  setMode('all');
  limit = PAGE_SIZE;
  void render();
}

function restoreState() {
  const {filters, mode: initialMode} = parseState(location.search);
  for (const key of FILTER_KEYS) {
    const control = $('#' + key);
    if (control.tagName === 'SELECT') {
      control.value = [...control.options].some(option => option.value === filters[key])
        ? filters[key] : DEFAULT_FILTERS[key];
    } else control.value = filters[key];
  }
  for (const key of ['technology', 'company']) syncMulti(key, filters[key]);
  setMode(initialMode);
  try { setView(localStorage.getItem('gems.view') === 'list'); } catch {}
  updateSavedCount();
  watchPreviews(grid);
  if (serializeState(getFilters(), mode)) void render();
}

function syncMulti(key, value) {
  const selected = new Set((value || '').split('|').filter(Boolean));
  const inputs = [...document.querySelectorAll('input[data-multi="' + key + '"]')];
  for (const input of inputs) input.checked = selected.has(input.value);
  const values = inputs.filter(input => input.checked).map(input => input.value);
  $('#' + key).value = values.join('|');
  document.querySelector('[data-multi-count="' + key + '"]').textContent = values.length ? num(values.length) : '';
}
function bindMultiFilters() {
  for (const key of ['technology', 'company']) {
    const wrapper = $('#' + key).parentElement;
    wrapper.addEventListener('change', event => {
      if (!event.target.matches('input[data-multi]')) return;
      syncMulti(key, [...wrapper.querySelectorAll('input:checked')].map(x => x.value).join('|'));
      limit = PAGE_SIZE;
      void render();
    });
    wrapper.querySelector('.multi-search').addEventListener('input', event => {
      const word = event.target.value.toLowerCase().trim();
      for (const option of wrapper.querySelectorAll('.multi-option')) option.hidden = !option.textContent.toLowerCase().includes(word);
    });
  }
}
function bindFilters() {
  for (const key of FILTER_KEYS) {
    $('#' + key).addEventListener(key === 'search' ? 'input' : 'change', () => {
      limit = PAGE_SIZE;
      if (key === 'search') {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(render, 100);
      } else void render();
    });
  }
  for (const button of document.querySelectorAll('[data-filter]')) {
    button.addEventListener('click', () => {
      setMode(button.dataset.filter);
      limit = PAGE_SIZE;
      void render();
    });
  }
  $('#nav-saved').addEventListener('click', () => {
    setMode('saved');
    limit = PAGE_SIZE;
    void render();
    $('#games').scrollIntoView({behavior: 'smooth'});
  });
  $('#more').addEventListener('click', () => { limit += PAGE_SIZE; void render(); });
  $('#view').addEventListener('click', () => setView(!grid.classList.contains('list')));
  $('#reset').addEventListener('click', resetFilters);
  $('#share').addEventListener('click', async () => {
    syncUrl(getFilters());
    try {
      await navigator.clipboard.writeText(location.href);
      feedback.textContent = t('Link copied.');
    } catch {
      feedback.textContent = t('Copy the URL from your address bar.');
    }
  });
  // Event delegation hydrates the server-rendered cards and every later card.
  grid.addEventListener('click', event => {
    const button = event.target.closest('button[data-game-id]');
    if (!button) return;
    const id = button.dataset.gameId;
    if (saved.has(id)) saved.delete(id);
    else saved.add(id);
    try { localStorage.setItem('gems.saved', JSON.stringify([...saved])); } catch {}
    updateSavedCount();
    if (mode === 'saved') void render();
  });
}

function bindSubmission() {
  const dialog = $('#dialog');
  for (const button of document.querySelectorAll('[data-submit]')) {
    button.addEventListener('click', () => dialog.showModal());
  }
  $('.close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
  $('#submission').addEventListener('submit', event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target));
    data.models = data.models.split(/[,،]/).map(model => model.trim()).filter(Boolean);
    for (const field of ['playUrl', 'evidenceUrl', 'sourceUrl', 'imageUrl']) {
      if (data[field] && !safeUrl(data[field])) {
        $('#form-error').textContent = t('Please use valid HTTPS links.');
        return;
      }
    }
    if (!data.models.length) {
      $('#form-error').textContent = t('Enter at least one credited model.');
      return;
    }
    $('#form-error').textContent = '';
    const body = 'GEMS game submission — creator disclosure required.\n\n```json\n' +
      JSON.stringify(data, null, 2) + '\n```';
    const params = new URLSearchParams({title: '[Game] ' + data.title, body});
    window.open(REPO + '/issues/new?' + params, '_blank', 'noopener,noreferrer');
    dialog.close();
  });
}

bindFilters();
bindMultiFilters();
bindSubmission();
restoreState();
bindLanguageLinks(() => serializeState(getFilters(), mode));
