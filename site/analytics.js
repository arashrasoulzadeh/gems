/** Eye browser analytics. The restricted ingestion key is intentionally public. */
(() => {
  const productionConfig = {
    endpoint: 'https://eye-api.meetarash.ir',
    tenant: '1a55617bed6adefa6a042d8fdda5bb6a',
    publicKey: 'ed046c715a904dd191c49fa5e28bc724',
  };
  const isProduction = location.origin === 'https://meetarash.ir' &&
    (location.pathname === '/gems' || location.pathname.startsWith('/gems/'));
  const config = window.GEMS_EYE_CONFIG ?? (isProduction ? productionConfig : null);
  if (!config || !config.tenant || !config.publicKey || navigator.globalPrivacyControl || navigator.doNotTrack === '1') return;
  let endpoint;
  try {
    const url = new URL(config.endpoint);
    if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash) return;
    endpoint = url.href.replace(/\/+$/, '');
  } catch { return; }

  // Reuse the official Eye SDK's existing scoped session cache across pages.
  const scope = JSON.stringify([config.tenant, endpoint]);
  const sessionKey = 'eye_session_id:v2:' + scope;
  const prefix = 'gems-eye:outbox:' + scope + ':';
  const heartbeatMs = 60_000; // Eye counts sessions seen in the last five minutes.
  const maxAge = 24 * 60 * 60_000;
  const maxPending = 200;
  const fallback = new Map();
  let sessionId = null, creating = null, flushing = false;
  let lastPulse = 0;

  function read(key) { try { return localStorage.getItem(key); } catch { return null; } }
  function write(key, value) { try { localStorage.setItem(key, value); return true; } catch { return false; } }
  function remove(key) { try { localStorage.removeItem(key); } catch {} }
  function save(record) {
    const key = prefix + record.event.event_id;
    if (write(key, JSON.stringify(record))) fallback.delete(key);
    else fallback.set(key, record);
  }
  function discard(record) {
    const key = prefix + record.event.event_id;
    fallback.delete(key);
    remove(key);
  }
  function pending() {
    const records = new Map(fallback);
    try {
      const keys = Array.from({ length: localStorage.length }, (_, i) => localStorage.key(i));
      for (const key of keys) {
        if (!key?.startsWith(prefix) || records.has(key)) continue;
        try {
          const record = JSON.parse(read(key));
          if (record?.event?.event_id && prefix + record.event.event_id === key) records.set(key, record);
          else remove(key);
        } catch { remove(key); }
      }
    } catch {}
    const now = Date.now();
    const sorted = [...records.values()].sort((a, b) => a.event.client_ts - b.event.client_ts);
    const fresh = sorted.filter(record => {
      if (now - record.event.client_ts < maxAge) return true;
      discard(record); return false;
    });
    const overflow = Math.max(0, fresh.length - maxPending);
    fresh.slice(0, overflow).forEach(discard);
    return fresh.slice(overflow);
  }
  function post(path, body) {
    return fetch(endpoint + path, {
      method: 'POST', redirect: 'manual', keepalive: true,
      headers: { 'content-type': 'application/json', 'x-api-key': config.publicKey },
      body: JSON.stringify(body),
      ...(typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? { signal: AbortSignal.timeout(10_000) } : {}),
    });
  }
  function withLock(name, work) {
    return navigator.locks?.request ? navigator.locks.request(name, work) : work();
  }
  function ensureSession() {
    if (sessionId) return Promise.resolve(sessionId);
    if (creating) return creating;
    creating = withLock('gems-eye-session:' + scope, async () => {
      sessionId = read(sessionKey) || sessionId;
      if (sessionId) return sessionId;
      const response = await post('/sessions', { tenant_id: config.tenant, device: {
        language: navigator.language, viewportWidth: window.innerWidth, viewportHeight: window.innerHeight,
      } });
      if (!response.ok) throw new Error('Eye session request failed');
      const data = await response.json();
      const id = data?.session_id ?? data?.ID ?? data?.id;
      if (typeof id !== 'string' || !id.trim()) throw new Error('Eye session response invalid');
      sessionId = id;
      write(sessionKey, id);
      return id;
    }).finally(() => { creating = null; });
    return creating;
  }
  function defer(record) {
    if (!fallback.has(prefix + record.event.event_id) && !read(prefix + record.event.event_id)) return;
    record.attempt = (record.attempt || 0) + 1;
    record.retryAt = Date.now() + Math.min(300_000, 5000 * 2 ** Math.min(record.attempt - 1, 6));
    save(record);
  }
  async function sendBatch(batch) {
    let confirmed = new Set();
    try {
      const response = await post('/ingest', { events: batch.map(record => record.event) });
      if (response.ok) {
        const counts = await response.json();
        if (counts.accepted === batch.length && counts.rejected === 0) {
          confirmed = new Set(batch.map(record => record.event.event_id));
        } else {
          // A 2xx may still contain rejected events or already-admitted retries.
          const receipt = await post('/ingest/receipts', { events: batch.map(({ event }) => ({
            session_id: event.session_id, event_id: event.event_id,
          })) });
          if (receipt.ok) {
            const data = await receipt.json();
            if (Array.isArray(data.admitted_event_ids)) confirmed = new Set(data.admitted_event_ids);
          }
        }
      }
    } catch { /* Keep original event IDs for retry after connectivity returns. */ }
    for (const record of batch) {
      if (confirmed.has(record.event.event_id)) discard(record);
      else defer(record);
    }
  }
  async function flush() {
    if (flushing || navigator.onLine === false) return;
    flushing = true;
    try {
      await withLock('gems-eye-flush:' + scope, async () => {
        for (let i = 0; i < 10; i++) {
          const queue = pending().filter(record => (record.retryAt || 0) <= Date.now());
          if (!queue.length) return;
          const sid = await ensureSession();
          const firstSession = queue[0].event.session_id || sid;
          const batch = queue.filter(record => (record.event.session_id || sid) === firstSession).slice(0, 20);
          for (const record of batch) {
            if (!record.event.session_id) { record.event.session_id = sid; save(record); }
          }
          await sendBatch(batch);
        }
      });
    } catch { /* Session setup is retried by the next flush; browsing is unaffected. */ }
    finally { flushing = false; }
  }
  function track(eventName, dimensions = {}) {
    try {
      const event = { event_name: eventName, event_id: crypto.randomUUID(), client_ts: Date.now(),
        session_id: sessionId || read(sessionKey) || '', dims: Object.fromEntries(Object.entries(dimensions).map(([k, v]) => [k, String(v)])), payload: {}, source: 'client' };
      save({ event, attempt: 0, retryAt: 0 });
      void flush();
    } catch { /* Analytics must not block a visitor action. */ }
  }
  function pulse() {
    if (document.visibilityState === 'hidden' || navigator.onLine === false) return;
    if (Date.now() - lastPulse < heartbeatMs - 1000) return;
    lastPulse = Date.now();
    track('heartbeat');
  }
  function origin(value) {
    try { const url = new URL(value); return ['https:', 'http:'].includes(url.protocol) ? url.origin : ''; } catch { return ''; }
  }
  let entered = Date.now(), exited = false;
  function pageView() {
    entered = Date.now(); exited = false;
    lastPulse = entered;
    track('page_view', { url: location.origin, referrer: origin(document.referrer) });
  }
  function pageExit() {
    if (!exited) { exited = true; track('page_exit', { durationMs: Date.now() - entered }); }
    void flush();
  }
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') pageExit();
    else { if (exited) { exited = false; entered = Date.now(); lastPulse = 0; } pulse(); void flush(); }
  });
  window.addEventListener('pagehide', pageExit);
  window.addEventListener('pageshow', event => { if (event.persisted) pageView(); });
  window.addEventListener('online', () => { lastPulse = 0; pulse(); void flush(); });
  window.addEventListener('error', () => track('js_error', { kind: 'error' }));
  window.addEventListener('unhandledrejection', () => track('js_error', { kind: 'unhandled_rejection' }));
  const milestones = new Set();
  window.addEventListener('scroll', () => {
    const doc = document.documentElement;
    const distance = doc.scrollHeight - doc.clientHeight;
    if (distance <= 0) return;
    const percent = 100 * (window.scrollY || doc.scrollTop) / distance;
    for (const mark of [25, 50, 75, 100]) {
      if (percent >= mark && !milestones.has(mark)) { milestones.add(mark); track('scroll_depth', { percent: mark }); }
    }
  }, { passive: true });
  document.addEventListener('click', event => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const link = target.closest('a');
    const href = link && origin(link.href);
    if (href && href !== location.origin) track('outbound_click', { href });
    const filter = target.closest('[data-filter]');
    if (filter) track('gems_filter_selected', { filter: filter.getAttribute('data-filter') || 'unknown' });
    else if (target.closest('#view')) track('gems_view_toggled');
    else if (target.closest('#more')) track('gems_load_more');
    else if (target.closest('#share')) track('gems_share_link');
    else if (target.closest('[data-game-id]')) track('gems_bookmark_toggled');
    else if (target.closest('[data-submit]')) track('gems_submission_opened');
    else if (target.closest('.card .actions a') && link) track('gems_game_action', { action: link.classList.contains('primary') ? 'play' : 'other' });
  }, { passive: true });
  document.getElementById('submission')?.addEventListener('submit', () => track('gems_submission_started'));
  document.getElementById('search')?.addEventListener('input', () => track('gems_search_used'), { once: true, passive: true });
  setInterval(pulse, heartbeatMs);
  setInterval(() => { if (document.visibilityState !== 'hidden') void flush(); }, 5000);
  pageView();
})();
