/** Eye browser analytics: this restricted ingestion key is intentionally public. */
const productionConfig = {
  endpoint: 'https://eye-api.meetarash.ir',
  tenant: '1a55617bed6adefa6a042d8fdda5bb6a',
  publicKey: 'ed046c715a904dd191c49fa5e28bc724',
};
const isProduction = location.origin === 'https://meetarash.ir' &&
  (location.pathname === '/gems' || location.pathname.startsWith('/gems/'));
const config = window.GEMS_EYE_CONFIG ?? (isProduction ? productionConfig : null);
const isHttps = value => {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password &&
      !url.search && !url.hash;
  } catch { return false; }
};
const ready = !!config && isHttps(config.endpoint) &&
  typeof config.tenant === 'string' && !!config.tenant.trim() &&
  typeof config.publicKey === 'string' && !!config.publicKey.trim();

// Events are queued only after the SDK has initialized. No search text,
// submission contents, user identifiers, or game URLs are sent.
function track(eventName, dimensions = {}) {
  if (!ready || !window.Eye?.track) return;
  try { window.Eye.track(eventName, dimensions); } catch {}
}
function delegatedEvents(event) {
  const target = event.target;
  if (!(target instanceof Element)) return;
  if (target.closest('[data-filter]')) {
    const mode = target.closest('[data-filter]').getAttribute('data-filter');
    track('gems_filter_selected', { filter: mode || 'unknown' });
  } else if (target.closest('#view')) {
    track('gems_view_toggled');
  } else if (target.closest('#more')) {
    track('gems_load_more');
  } else if (target.closest('#share')) {
    track('gems_share_link');
  } else if (target.closest('[data-game-id]')) {
    track('gems_bookmark_toggled');
  } else if (target.closest('[data-submit]')) {
    track('gems_submission_opened');
  } else if (target.closest('.card .actions a')) {
    const link = target.closest('a');
    track('gems_game_action', {
      action: link.classList.contains('primary') ? 'play' : 'other',
    });
  }
}
if (ready && !navigator.globalPrivacyControl && navigator.doNotTrack !== '1') {
  const script = document.createElement('script');
  script.src = 'https://cdn.jsdelivr.net/gh/arashrasoulzadeh/eye@cdn/eye.min.js';
  script.async = true;
  script.onload = () => {
    if (!window.Eye?.init) return;
    try {
      window.Eye.init({
        tenant: config.tenant,
        apiKey: config.publicKey,
        endpoint: config.endpoint,
        // Use only meaningful navigation and basic reliability metrics;
        // prevent collection of free-text, query strings, DOM identifiers.
        autoTrack: {
          pageView: true,
          pageExit: true,
          scrollDepth: true,
          outboundLinks: true,
          jsErrors: true,
          clicks: false,
          formSubmit: false,
          fieldChanges: false,
          search: false,
          copyText: false,
          urlPath: false,
          domIdentifiers: false,
          pageTitle: false,
          clickText: false,
          errorMessage: false,
        },
      });
      document.addEventListener('click', delegatedEvents, { passive: true });
      document.getElementById('submission')?.addEventListener('submit', () => {
        track('gems_submission_started');
      });
      document.getElementById('search')?.addEventListener('input', () => {
        if (!window.__gemsEyeSearchUsed) {
          window.__gemsEyeSearchUsed = true;
          track('gems_search_used');
        }
      }, { passive: true });
    } catch {
      // Analytics must never prevent visitors from browsing the catalog.
    }
  };
  document.head.appendChild(script);
}
