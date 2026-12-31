import {safeUrl, models, host, usefulDescription} from './catalog.mjs';
import {t, num} from './i18n.mjs';

export const $ = selector => document.querySelector(selector);

export function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

function external(label, url, className) {
  const href = safeUrl(url);
  if (!href) return null;
  const link = element('a', className, label);
  link.href = href;
  link.target = '_blank';
  link.rel = 'noopener noreferrer';
  return link;
}

function detail(game, label, className) {
  const link = element('a', className, label);
  link.href = 'game/' + encodeURIComponent(game.slug) + '/';
  return link;
}

export function updateBookmark(button, saved) {
  const active = saved.has(button.dataset.gameId);
  button.classList.toggle('saved', active);
  button.textContent = active ? '♥' : '♡';
  button.setAttribute('aria-pressed', String(active));
  button.setAttribute('aria-label',
    t(active ? 'Remove from saved games: {title}' : 'Add to saved games: {title}', {title:button.dataset.title}));
}

// A single observer for all cards. No third-party image requests on initial page paint.
const imageObserver = 'IntersectionObserver' in window
  ? new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      imageObserver.unobserve(entry.target);
      loadPreview(entry.target);
    }
  }, {rootMargin: '500px 0px'})
  : null;

export function loadPreview(image, priority = "auto") {
  if (!image.isConnected || !image.dataset.src) return;
  const cover = image.closest('.cover');
  const finish = success => {
    if (success) cover?.classList.add('has-image');
    else image.remove();
  };
  image.addEventListener('load', () => finish(true), {once:true});
  image.addEventListener('error', () => finish(false), {once:true});
  image.fetchPriority = priority;
  image.src = image.dataset.src;
  delete image.dataset.src;
}

export function watchPreviews(root = document) {
  for (const img of root.querySelectorAll('img[data-src]')) {
    if (imageObserver) imageObserver.observe(img);
    else loadPreview(img);
  }
}

export function releasePreviews(root) {
  if (!imageObserver) return;
  for (const img of root.querySelectorAll('img[data-src]')) {
    imageObserver.unobserve(img);
  }
}

function makeCover(game, saved) {
  const cover = element('div', 'cover');
  cover.dataset.genre = game.genre || 'Other';
  if (safeUrl(game.imageUrl)) {
    const img = element('img', 'game-preview');
    img.alt = t('{title} preview', {title:game.title});
    img.width = 640;
    img.height = 400;
    img.decoding = 'async';
    img.referrerPolicy = 'no-referrer';
    img.dataset.src = safeUrl(game.imageUrl);
    cover.append(img);
  }
  cover.append(
    element('span', 'cover-label', t(game.imageUrl ? 'Preview' : 'No preview')),
    element('span', 'genre', t(game.genre || 'Other')),
  );
  const button = element('button', 'bookmark');
  button.type = 'button';
  button.dataset.gameId = game.id;
  button.dataset.title = game.title;
  updateBookmark(button, saved);
  cover.append(button);
  return cover;
}

function makeTags(game) {
  const tags = element('div', 'tags');
  for (const model of models(game).length ? models(game) : ['Model unspecified']) {
    tags.append(element('span', 'tag model', t(model)));
  }
  const tool = game.engine || game.tools?.[0];
  if (tool) tags.append(element('span', 'tag', tool));
  return tags;
}

function makeMetadata(game) {
  const meta = element('div', 'meta');
  const website = external(host(game) + ' ↗', game.playUrl, 'host');
  if (website) meta.append(website);
  const stats = [];
  if (Number.isInteger(game.stars)) stats.push('★ ' + num(game.stars));
  if (Number.isInteger(game.forks)) stats.push('⑂ ' + num(game.forks));
  if (stats.length) {
    const label = stats.join(' · ');
    const metric = external(label, game.repoUrl || game.sourceUrl, 'stats') ||
      element('span', 'stats', label);
    metric.title = t('Repository stars and forks (not game ratings)');
    meta.append(metric);
  }
  return meta;
}

export function makeCard(game, saved) {
  const card = element('article', 'card');
  card.dataset.entryId = game.id;
  const body = element('div', 'card-body');
  const title = element('h3', 'card-title');
  title.dir = 'auto';
  title.append(detail(game, game.title));
  const creator = element('div', 'creator', t(game.creator || 'Unknown creator'));
  creator.dir = 'auto';
  body.append(title, creator);
  const description = usefulDescription(game);
  if (description) body.append(element('p', 'desc', description));
  body.append(makeTags(game), makeMetadata(game));

  const actions = element('div', 'actions');
  for (const action of [
    external(t('▶ Play'), game.playUrl, 'btn primary'),
    external(t('⌘ Source'), game.sourceUrl, 'btn secondary'),
    detail(game, t('Details'), 'btn secondary details'),
  ]) if (action) actions.append(action);
  body.append(actions);
  card.append(makeCover(game, saved), body);
  return card;
}

export function renderCards(grid, games, saved, mode, limit) {
  const visible = games.slice(0, limit);
  const existing = [...grid.querySelectorAll('.card[data-entry-id]')];
  const canAppend = existing.length > 0 && existing.length <= visible.length &&
    existing.every((card, i) => card.dataset.entryId === visible[i].id);
  if (canAppend) {
    const fragment = document.createDocumentFragment();
    for (const game of visible.slice(existing.length)) fragment.append(makeCard(game, saved));
    grid.append(fragment);
    watchPreviews(grid);
    return;
  }
  releasePreviews(grid);
  const fragment = document.createDocumentFragment();
  if (!visible.length) {
    fragment.append(element('p', 'empty', t(mode === 'saved'
      ? 'No matching saved games. Tap a heart to save a game.'
      : 'No matching games. Try clearing filters.')));
  } else {
    for (const game of visible) fragment.append(makeCard(game, saved));
  }
  grid.replaceChildren(fragment);
  watchPreviews(grid);
}
