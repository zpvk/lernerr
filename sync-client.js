(function () {
  const SYNC_KEY_STORAGE = 'learningHubSyncKey';
  const DEFAULT_SYNC_KEY = 'default';

  function safeParse(raw, fallback) {
    try {
      return raw ? JSON.parse(raw) : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function supportsBackend() {
    return window.location.protocol === 'http:' || window.location.protocol === 'https:';
  }

  function normalizeSyncKey(value) {
    const key = (value || '').trim();
    return key || DEFAULT_SYNC_KEY;
  }

  function readQuerySyncKey() {
    return normalizeSyncKey(new URLSearchParams(window.location.search).get('sync'));
  }

  function getSyncKey() {
    const queryKey = readQuerySyncKey();
    if (queryKey && queryKey !== DEFAULT_SYNC_KEY) {
      localStorage.setItem(SYNC_KEY_STORAGE, queryKey);
      return queryKey;
    }

    const storedKey = normalizeSyncKey(localStorage.getItem(SYNC_KEY_STORAGE));
    localStorage.setItem(SYNC_KEY_STORAGE, storedKey);
    return storedKey;
  }

  function setSyncKey(value) {
    const syncKey = normalizeSyncKey(value);
    localStorage.setItem(SYNC_KEY_STORAGE, syncKey);
    return syncKey;
  }

  function buildSyncedUrl(path) {
    const url = new URL(path, window.location.href);
    url.searchParams.set('sync', getSyncKey());
    return url.pathname + url.search;
  }

  async function requestJson(path, options) {
    const response = await fetch(path, options);
    if (response.status === 404) return null;
    if (!response.ok) {
      throw new Error('Request failed with status ' + response.status);
    }
    return response.status === 204 ? null : response.json();
  }

  async function loadTrack(trackId, fallbackData) {
    if (!supportsBackend()) return fallbackData;

    const syncKey = encodeURIComponent(getSyncKey());
    const track = encodeURIComponent(trackId);
    const payload = await requestJson(`/api/progress/${track}?sync_key=${syncKey}`);

    if (!payload || !payload.data) {
      await saveTrack(trackId, fallbackData);
      return fallbackData;
    }

    return payload.data;
  }

  async function saveTrack(trackId, data) {
    if (!supportsBackend()) return;

    const syncKey = encodeURIComponent(getSyncKey());
    const track = encodeURIComponent(trackId);
    await requestJson(`/api/progress/${track}?sync_key=${syncKey}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ data })
    });
  }

  function readLocalBundle() {
    return {
      roadmap: {
        state: safeParse(localStorage.getItem('roadmap_v3'), {}),
        sessionsToday: parseInt(localStorage.getItem('roadmap_sessions_today') || '0', 10) || 0,
        totalSessions: parseInt(localStorage.getItem('roadmap_total_sessions') || '0', 10) || 0,
        totalSeconds: parseInt(localStorage.getItem('roadmap_total_seconds') || '0', 10) || 0,
        openPhases: safeParse(localStorage.getItem('roadmap_open_phases'), { 'phase-1': true })
      },
      algo: safeParse(localStorage.getItem('algoDojo90_v2'), { done: [], streak: 0, lastDate: '' }),
      ml: safeParse(localStorage.getItem('mlLearningProgress_v1'), {
        completed: ['matmul'],
        streak: 1,
        lastCompletedDate: '',
        lastLesson: 'matmul'
      })
    };
  }

  function hydrateLocalBundle(bundle) {
    if (!bundle || typeof bundle !== 'object') return;

    if (bundle.roadmap) {
      localStorage.setItem('roadmap_v3', JSON.stringify(bundle.roadmap.state || {}));
      localStorage.setItem('roadmap_sessions_today', String(bundle.roadmap.sessionsToday || 0));
      localStorage.setItem('roadmap_total_sessions', String(bundle.roadmap.totalSessions || 0));
      localStorage.setItem('roadmap_total_seconds', String(bundle.roadmap.totalSeconds || 0));
      localStorage.setItem('roadmap_open_phases', JSON.stringify(bundle.roadmap.openPhases || { 'phase-1': true }));
    }

    if (bundle.algo) {
      localStorage.setItem('algoDojo90_v2', JSON.stringify(bundle.algo));
    }

    if (bundle.ml) {
      localStorage.setItem('mlLearningProgress_v1', JSON.stringify(bundle.ml));
    }
  }

  async function loadBundle() {
    const localBundle = readLocalBundle();
    if (!supportsBackend()) return localBundle;

    const syncKey = encodeURIComponent(getSyncKey());
    const payload = await requestJson(`/api/progress_bundle?sync_key=${syncKey}`);
    if (!payload || !payload.tracks || Object.keys(payload.tracks).length === 0) {
      await saveBundle(localBundle);
      return localBundle;
    }

    hydrateLocalBundle(payload.tracks);
    return payload.tracks;
  }

  async function saveBundle(tracks) {
    hydrateLocalBundle(tracks);
    if (!supportsBackend()) return;

    const syncKey = encodeURIComponent(getSyncKey());
    await requestJson(`/api/progress_bundle?sync_key=${syncKey}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tracks })
    });
  }

  window.ProgressSync = {
    buildSyncedUrl,
    getSyncKey,
    hydrateLocalBundle,
    loadBundle,
    loadTrack,
    readLocalBundle,
    saveBundle,
    saveTrack,
    setSyncKey,
    supportsBackend
  };
})();
