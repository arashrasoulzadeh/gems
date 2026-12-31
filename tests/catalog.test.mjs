import {test} from 'node:test';
import assert from 'node:assert/strict';
import {
  safeUrl, host, family, collection, tools, validGame, indexGame, filterGames,
  compareGames, parseState, serializeState, usefulDescription,
} from '../site/js/catalog.mjs';

const base = {
  id:'game-a', slug:'game-a-abcd', title:'Stellar Runner', creator:'Alice',
  playUrl:'https://www.example.com/game', genre:'Arcade', models:['GPT-6 Astra'],
  engine:'Three.js', tools:['Codex'], imageUrl:'https://example.com/game.webp',
  stars:12, forks:3, origin:'manual', addedAt:'2026-12-30T00:00:00Z',
};
const second = {
  ...base, id:'game-b', slug:'game-b-abcd', title:'Lunar Puzzle', creator:'Bob',
  playUrl:'https://games.example.org/puzzle', genre:'Puzzle', models:['Claude Opus 5.6'],
  engine:'Canvas 2D', tools:[], imageUrl:undefined, stars:0, forks:0,
  sourceUrl:'https://github.com/bob/lunar', recognition:'Adamental Gaming video selection',
  addedAt:'2026-12-31T00:00:00Z',
};
const third = {
  ...base, id:'game-c', slug:'game-c-abcd', title:'Forest Journey', creator:'Cora',
  models:['Gemini 4 Neon'], stars:undefined, forks:undefined, genre:'Adventure',
  imageUrl:undefined, featured:true,
};
const games = [base, second, third].map(indexGame);
const ids = result => result.map(game => game.id);

test('HTTPS validation rejects executable and credential-bearing URL schemes', () => {
  for (const url of [null, 'javascript:alert(1)', 'http://example.com', 'https://a:b@example.com', 'data:text/html,hello']) {
    assert.equal(safeUrl(url), null);
  }
  assert.equal(safeUrl('https://example.com'), 'https://example.com/');
  assert.equal(validGame(base), true);
  assert.equal(validGame({...base, slug:'../x'}), false);
});

test('host, family, collection and tools are derived consistently', () => {
  assert.equal(host(base), 'example.com');
  assert.equal(family('GPT-6 Astra'), 'OpenAI · GPT');
  assert.equal(family('Claude Opus 5.6'), 'Anthropic · Claude');
  assert.equal(family('Gemini 4 Neon'), 'Google · Gemini');
  assert.equal(collection(second), 'Video picks');
  assert.deepEqual(tools({...base, engine:'Codex'}), ['Codex']);
});

test('search combines tokens across creator, title, game model and engine', () => {
  assert.deepEqual(ids(filterGames(games, {search:'ALICE three.js'})), ['game-a']);
  assert.deepEqual(ids(filterGames(games, {search:'lunar claude'})), ['game-b']);
  assert.deepEqual(ids(filterGames(games, {search:'a missing term'})), []);
});

test('model, host, genre, family and engine filters compose', () => {
  assert.deepEqual(ids(filterGames(games, {
    family:'OpenAI · GPT', genre:'Arcade', engine:'Codex', host:'example.com',
  })), ['game-a']);
  assert.deepEqual(ids(filterGames(games, {model:'Claude Opus 5.6'})), ['game-b']);
});

test('zero repository metrics are known values; missing stats remain unknown', () => {
  assert.deepEqual(ids(filterGames(games, {stars:'0', sort:'stars'})), ['game-a', 'game-b']);
  assert.deepEqual(ids(filterGames(games, {forks:'1'})), ['game-a']);
  assert.deepEqual(ids(filterGames(games, {stars:'50'})), []);
});

test('image, license, collection, video and source filters are distinct', () => {
  assert.deepEqual(ids(filterGames(games, {preview:'yes'})), ['game-a']);
  assert.deepEqual(ids(filterGames(games, {}, 'source')), ['game-b']);
  assert.deepEqual(ids(filterGames(games, {}, 'video')), ['game-b']);
  assert.deepEqual(ids(filterGames(games, {origin:'Video picks'})), ['game-b']);
  assert.equal(filterGames(games, {license:'MIT'}).length, 0);
});

test('favorites are private, local and combine with other filters', () => {
  assert.deepEqual(ids(filterGames(games, {genre:'Puzzle'}, 'saved', new Set(['game-a','game-b']))), ['game-b']);
  assert.equal(serializeState({}, 'saved'), '');
});

test('sorting is deterministic and keeps unknown metrics last', () => {
  assert.deepEqual(ids([...games].sort(compareGames('stars'))), ['game-a','game-b','game-c']);
  assert.deepEqual(ids([...games].sort(compareGames('forks'))), ['game-a','game-b','game-c']);
  assert.equal(filterGames(games, {}, 'all')[0].id, 'game-c');
  assert.equal(filterGames(games, {sort:'newest'})[0].id, 'game-b');
});

test('shareable URL round trips and excludes default filters', () => {
  const query = serializeState({search:'Lunar & Star', sort:'stars', stars:'0'}, 'video');
  const parsed = parseState('?' + query);
  assert.equal(parsed.mode, 'video');
  assert.equal(parsed.filters.search, 'Lunar & Star');
  assert.equal(parsed.filters.stars, '0');
  assert.equal(parsed.filters.genre, '');
  assert.equal(parseState('?collection=invalid').mode, 'all');
});

test('generic metadata descriptions are not repeated on cards', () => {
  assert.equal(usefulDescription({...base, description:'Playable project credited in a catalog.'}), '');
  assert.equal(usefulDescription({...base, description:'Race across a city.'}), 'Race across a city.');
});

test('multi-choice technologies and company filters compose without losing shared state', () => {
  const entries = [
    {...base, technologies:['Three.js','WebGPU']},
    {...second, technologies:['HTML5 Canvas']},
    {...third, technologies:['Three.js']},
  ].map(indexGame);
  assert.deepEqual(ids(filterGames(entries,{technology:'Three.js|HTML5 Canvas',company:'OpenAI · GPT|Anthropic · Claude',sort:'name'})), ['game-b','game-a']);
  assert.deepEqual(ids(filterGames(entries,{technology:'WebGPU',company:'Anthropic · Claude'})), []);
  const state = parseState(serializeState({technology:'Three.js|WebGPU',company:'OpenAI · GPT|Google · Gemini'}));
  assert.equal(state.filters.technology,'Three.js|WebGPU');
  assert.equal(state.filters.company,'OpenAI · GPT|Google · Gemini');
});
