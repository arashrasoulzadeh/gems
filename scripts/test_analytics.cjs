const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { readFileSync } = require('node:fs');
const { randomUUID } = require('node:crypto');
const source = readFileSync(require('node:path').join(__dirname, '../site/analytics.js'), 'utf8');
const settle = async () => { for (let i = 0; i < 10; i++) await new Promise(resolve => setImmediate(resolve)); };
function browser(storage, server, options = {}) {
  const listeners = new Map(), intervals = [], state = { now: 1_000_000 };
  const on = (name, fn) => { if (!listeners.has(name)) listeners.set(name, []); listeners.get(name).push(fn); };
  const document = { visibilityState: 'visible', referrer: '', addEventListener: on, getElementById: () => null };
  const navigator = { onLine: true, language: 'en', ...options };
  const window = { addEventListener: on, innerWidth: 1200, innerHeight: 800 };
  const localStorage = { get length() { return storage.size; }, key: i => [...storage.keys()][i], getItem: k => storage.get(k) ?? null, setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k) };
  class Clock extends Date { static now() { return state.now; } }
  vm.runInNewContext(source, { window, document, navigator, localStorage, URL, Date: Clock, crypto: {randomUUID}, location: { origin: 'https://meetarash.ir', pathname: '/gems/game/example/' }, fetch: server, setInterval: (fn, delay) => intervals.push({ fn, delay }) });
  return { document, navigator, emit: (name, event = {}) => listeners.get(name)?.forEach(fn => fn(event)), tick: (ms) => { state.now += ms; intervals.filter(i => i.delay <= ms).forEach(i => i.fn()); } };
}
function collector() {
  const calls = [], accepted = new Map();
  let sessions = 0, fail = false, loseResponse = false;
  const fetch = async (url, opts) => {
    calls.push({url, opts, body: JSON.parse(opts.body)});
    if (fail) throw Error('offline');
    const body = JSON.parse(opts.body);
    if (url.endsWith('/sessions')) return {ok: true, json: async () => ({ID: `session-${++sessions}`})};
    if (url.endsWith('/receipts')) return {ok: true, json: async () => ({admitted_event_ids: body.events.filter(e => accepted.has(e.event_id)).map(e => e.event_id)})};
    let count = 0;
    for (const event of body.events) if (!accepted.has(event.event_id)) { accepted.set(event.event_id, event); count++; }
    if (loseResponse) { loseResponse = false; throw Error('response lost'); }
    return {ok: true, json: async () => ({accepted: count, rejected: body.events.length - count})};
  };
  return { fetch, calls, accepted, get sessions() { return sessions; }, fail: value => { fail = value; }, lose: () => { loseResponse = true; } };
}
const queued = storage => [...storage.keys()].filter(k => k.startsWith('gems-eye:outbox:'));
test('session survives reload; visible heartbeat maintains last seen; hidden tab stops pulsing', async () => {
  const storage = new Map(), c = collector();
  const first = browser(storage, c.fetch); await settle();
  first.tick(60000); await settle();
  first.document.visibilityState = 'hidden'; first.emit('visibilitychange'); await settle();
  first.tick(60000); await settle();
  const second = browser(storage, c.fetch); await settle();
  second.tick(60000); await settle();
  assert.equal(c.sessions, 1);
  assert.deepEqual([...c.accepted.values()].map(e => e.event_name), ['page_view', 'heartbeat', 'page_exit', 'page_view', 'heartbeat']);
  assert.ok([...c.accepted.values()].every(e => e.session_id === 'session-1'));
  assert.ok(c.calls.every(c => c.opts.keepalive === true));
  assert.equal(queued(storage).length, 0);
});
test('lost response and reload preserve original event ID and acknowledge duplicate via receipt', async () => {
  const storage = new Map(), c = collector();
  c.lose();
  browser(storage, c.fetch); await settle();
  const original = [...c.accepted.keys()][0];
  assert.equal(queued(storage).length, 1);
  const second = browser(storage, c.fetch); await settle();
  second.tick(5000); await settle();
  assert.equal(c.sessions, 1);
  assert.equal(c.accepted.size, 2);
  assert.ok(c.calls.some(call => call.url.endsWith('/receipts') && call.body.events.some(e => e.event_id === original)));
  assert.equal(queued(storage).length, 0);
});
test('offline first page retries session creation and sends queued event on reconnect', async () => {
  const storage = new Map(), c = collector();
  const b = browser(storage, c.fetch, {onLine: false}); await settle();
  assert.equal(c.calls.length, 0);
  assert.equal(queued(storage).length, 1);
  b.navigator.onLine = true; b.emit('online'); await settle();
  assert.equal(c.sessions, 1);
  assert.equal(c.accepted.size, 2);
  assert.equal(queued(storage).length, 0);
});
test('privacy opt-out creates no session, timers, or events', async () => {
  const storage = new Map(), c = collector();
  const b = browser(storage, c.fetch, {globalPrivacyControl: true}); b.tick(60000); await settle();
  assert.equal(c.calls.length, 0); assert.equal(storage.size, 0);
});
