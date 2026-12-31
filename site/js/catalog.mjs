// Pure catalog operations; shared by the UI and the Node test suite.
export const PAGE_SIZE = 12;
export const FILTER_KEYS = [
  'search', 'model', 'family', 'genre', 'engine', 'host', 'origin',
  'license', 'preview', 'stars', 'forks', 'sort', 'technology', 'company',
];
export const MODES = ['all', 'source', 'featured', 'video', 'saved'];
export const DEFAULT_FILTERS = Object.freeze(
  Object.fromEntries(FILTER_KEYS.map(key => [key, key === 'sort' ? 'featured' : ''])),
);

export function safeUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password
      ? url.href : null;
  } catch {
    return null;
  }
}

export const models = game => Array.isArray(game.models) ? game.models : [];
export const tools = game => [...new Set([
  ...(Array.isArray(game.tools) ? game.tools : []),
  ...(game.engine ? [game.engine] : []),
])];

export function host(game) {
  try {
    return new URL(game.playUrl).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
}

export function family(model) {
  if (/^Claude/i.test(model)) return 'Anthropic · Claude';
  if (/^(GPT|ChatGPT|Codex)/i.test(model)) return 'OpenAI · GPT';
  if (/^Gemini/i.test(model)) return 'Google · Gemini';
  if (/^DeepSeek/i.test(model)) return 'DeepSeek';
  if (/^Grok/i.test(model)) return 'xAI · Grok';
  if (/^Qwen/i.test(model)) return 'Alibaba · Qwen';
  if (/^Kimi/i.test(model)) return 'Moonshot · Kimi';
  if (/^(GLM|Zhipu)/i.test(model)) return 'Zhipu · GLM';
  if (/^Mistral/i.test(model)) return 'Mistral';
  return model === 'Model unspecified' ? 'Unspecified' : 'Other';
}

export function collection(game) {
  if (game.videoSources?.length || game.recognition === "YouTube video selection") return "Video picks";
  switch (game.recognition) {
    case 'Adamental Gaming video selection': return 'Video picks';
    case 'Frontier Games selection': return 'Frontier Games';
    case 'AgentPlugins curated selection': return 'AgentPlugins';
    default: return game.origin === 'manual' ? 'Manual / curated' : 'GitHub discovery';
  }
}

export function usefulDescription(game) {
  const value = game.description || '';
  return value.startsWith('Playable ') ? '' : value;
}

export function validGame(game) {
  return Boolean(game && typeof game.id === 'string' &&
    /^[a-z0-9-]+$/.test(game.slug || '') && safeUrl(game.playUrl));
}

export function indexGame(game) {
  return {
    ...game,
    searchText: [
      game.title, game.creator, game.description, game.genre, game.subgenre, game.localizedSearch,
      host(game), game.language, ...models(game), ...tools(game), ...(game.technologies || []), ...models(game).map(family),
    ].filter(Boolean).join(' ').toLowerCase(),
    hostName: host(game),
    modelFamilies: models(game).map(family),
    engineTools: tools(game),
    hasPreview: Boolean(safeUrl(game.imageUrl)),
    collectionName: collection(game),
  };
}

function matchesMode(game, mode, saved) {
  switch (mode) {
    case 'source': return Boolean(safeUrl(game.sourceUrl));
    case 'featured': return Boolean(game.featured);
    case 'video': return game.recognition === 'Adamental Gaming video selection' || game.recognition === 'YouTube video selection' || Boolean(game.videoSources?.length);
    case 'saved': return saved.has(game.id);
    default: return true;
  }
}

function matchesCount(value, threshold) {
  return threshold === '' ||
    (Number.isInteger(value) && value >= Number(threshold));
}

const byName = (a, b) => a.title.localeCompare(b.title);
const byDate = (a, b) => (b.addedAt || '').localeCompare(a.addedAt || '');
const byStars = (a, b) => (b.stars ?? -1) - (a.stars ?? -1);
const byForks = (a, b) => (b.forks ?? -1) - (a.forks ?? -1);
const byUpdate = (a, b) => (b.githubUpdatedAt || '').localeCompare(a.githubUpdatedAt || '');

export function compareGames(sort = 'featured') {
  const comparators = {
    name: byName,
    newest: byDate,
    stars: byStars,
    forks: byForks,
    updated: byUpdate,
    featured: (a, b) =>
      Number(Boolean(b.featured)) - Number(Boolean(a.featured)) ||
      Number(Boolean(b.imageUrl)) - Number(Boolean(a.imageUrl)) ||
      byStars(a, b) || byDate(a, b),
  };
  const compare = comparators[sort] || comparators.featured;
  return (a, b) => compare(a, b) || byName(a, b) || a.id.localeCompare(b.id);
}

export function filterGames(games, selected = {}, mode = 'all', saved = new Set()) {
  const f = {...DEFAULT_FILTERS, ...selected};
  const words = f.search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const technologies = f.technology.split('|').filter(Boolean);
  const companies = f.company.split('|').filter(Boolean);
  return games.filter(raw => {
    const g = raw.searchText === undefined ? indexGame(raw) : raw;
    return words.every(word => g.searchText.includes(word)) &&
      (!f.model || models(g).includes(f.model)) &&
      (!f.family || g.modelFamilies.includes(f.family)) &&
      (!f.genre || g.genre === f.genre) &&
      (!f.engine || g.engineTools.includes(f.engine)) &&
      (!technologies.length || technologies.some(v => (g.technologies || []).includes(v))) &&
      (!companies.length || companies.some(v => g.modelFamilies.includes(v))) &&
      (!f.host || g.hostName === f.host) &&
      (!f.origin || g.collectionName === f.origin) &&
      (!f.license || g.license === f.license) &&
      (!f.preview || (f.preview === 'yes') === g.hasPreview) &&
      matchesCount(g.stars, f.stars) &&
      matchesCount(g.forks, f.forks) &&
      matchesMode(g, mode, saved);
  }).sort(compareGames(f.sort));
}

export function parseState(search) {
  const params = new URLSearchParams(search);
  const filters = {...DEFAULT_FILTERS};
  for (const key of FILTER_KEYS) {
    if (params.has(key)) filters[key] = params.get(key);
  }
  const mode = params.get('collection');
  return {filters, mode: MODES.includes(mode) ? mode : 'all'};
}

export function serializeState(selected, mode = 'all') {
  const params = new URLSearchParams();
  for (const key of FILTER_KEYS) {
    const val = selected[key];
    if (val && val !== DEFAULT_FILTERS[key]) params.set(key, val);
  }
  // Saved games are private, local state rather than part of shared URLs.
  if (MODES.includes(mode) && mode !== 'all' && mode !== 'saved') {
    params.set('collection', mode);
  }
  return params.toString();
}
