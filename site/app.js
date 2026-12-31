import {
  DEFAULT_FILTERS, FILTER_KEYS, MODES, PAGE_SIZE, filterGames,
  indexGame, parseState, safeUrl, serializeState, validGame,
} from './js/catalog.mjs';
import {$, renderCards, updateBookmark, watchPreviews, loadPreview} from './js/view.mjs';
import {t, num} from './js/i18n.mjs';
import {selectedValue, setSelectedValue, setLanguageQuery} from './js/controls.mjs';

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
  return Object.fromEntries(FILTER_KEYS.map(key => [key, selectedValue($('#' + key))]));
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
  for (const button of document.querySelectorAll('[data-game-id]')) updateBookmark(button, saved);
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
  for (const key of FILTER_KEYS) setSelectedValue($('#' + key), DEFAULT_FILTERS[key]);
  setMode('all');
  limit = PAGE_SIZE;
  void render();
}

function restoreState() {
  const {filters, mode: initialMode} = parseState(location.search);
  for (const key of FILTER_KEYS) {
    const control = $('#' + key);
    const value = control.tagName === 'SELECT' && !control.multiple && ![...control.options].some(option => option.value === filters[key])
      ? DEFAULT_FILTERS[key] : filters[key];
    setSelectedValue(control, value);
  }
  if (FILTER_KEYS.some(key => key !== 'sort' && key !== 'search' && filters[key])) $('#filters').open = true;
  setMode(initialMode);
  try { setView(localStorage.getItem('gems.view') === 'list'); } catch {}
  updateSavedCount();
  watchPreviews(grid);
  if (serializeState(getFilters(), mode)) void render();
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
  document.querySelector('main').addEventListener('click', event => {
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
bindSubmission();
restoreState();
setLanguageQuery(() => serializeState(getFilters(), mode));

function initFeaturedSlideshow() {
  const stage = $('.featured-stage');
  if (!stage) return;
  const slides = [...stage.querySelectorAll('.featured-card')];
  if (slides.length < 2) return;
  const controls = stage.querySelector('.featured-controls');
  const pause = controls.querySelector('[data-slide="pause"]');
  let current = 0, timer, hovering = false, focused = false;
  let paused = matchMedia('(prefers-reduced-motion: reduce)').matches;
  function show(index) {
    current = (index + slides.length) % slides.length;
    slides.forEach((slide, i) => { slide.hidden = i !== current; });
    controls.querySelector('.featured-position').textContent = (current + 1) + ' / ' + slides.length;
    for (const image of slides[current].querySelectorAll("img[data-src]")) loadPreview(image, current === 0 ? "high" : "auto");
    if (current !== 0 || document.readyState === "complete") {
      for (const image of slides[(current + 1) % slides.length].querySelectorAll("img[data-src]")) loadPreview(image, "low");
    }
  }
  function schedule() {
    clearInterval(timer);
    if (!paused && !hovering && !focused && !document.hidden) timer = setInterval(() => show(current + 1), 6500);
    pause.textContent = paused ? '▶' : 'Ⅱ';
    pause.setAttribute('aria-label', paused ? 'Play slideshow' : 'Pause slideshow');
  }
  controls.addEventListener('click', event => {
    const action = event.target.closest('[data-slide]')?.dataset.slide;
    if (action === 'pause') paused = !paused;
    else if (action === 'next' || action === 'prev') show(current + (action === 'next' ? 1 : -1));
    schedule();
  });
  stage.addEventListener('pointerenter', () => { hovering = true; schedule(); });
  stage.addEventListener('pointerleave', () => { hovering = false; schedule(); });
  stage.addEventListener('focusin', () => { focused = true; schedule(); });
  stage.addEventListener('focusout', event => { if (!stage.contains(event.relatedTarget)) { focused = false; schedule(); } });
  document.addEventListener('visibilitychange', schedule);
  stage.querySelector('.featured-grid').classList.add('is-slideshow');
  controls.hidden = false;
  show(0);
  const warm = () => {
    if (navigator.connection?.saveData || /(^|-)2g$/.test(navigator.connection?.effectiveType || "")) return;
    for (const image of stage.querySelectorAll("img[data-src]")) loadPreview(image, "low");
  };
  const warmLater = () => setTimeout(warm, 8000);
  if (document.readyState === "complete") warmLater();
  else window.addEventListener("load", warmLater, {once:true});
  schedule();
}
initFeaturedSlideshow();

// Video sources are external watch pages, not downloadable video files.
// Warm the provider connection only when the visitor expresses intent.
const warmedVideoOrigins = new Set();
function warmVideo(event) {
  const link = event.target.closest('a.featured-video');
  if (!link || navigator.connection?.saveData) return;
  const origin = new URL(link.href).origin;
  if (warmedVideoOrigins.has(origin)) return;
  warmedVideoOrigins.add(origin);
  const hint = document.createElement('link');
  hint.rel = 'preconnect';
  hint.href = origin;
  document.head.append(hint);
}
document.addEventListener('pointerover', warmVideo);
document.addEventListener('focusin', warmVideo);
