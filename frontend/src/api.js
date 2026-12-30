const ENV_API = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '');
const STORAGE_KEY = 'cc-backend-url';
const CLIENT_ID_KEY = 'cc-client-id';
const LOCAL_FALLBACK_URL = 'http://127.0.0.1:8000';

let cachedBase = null;
let resolvingPromise = null;

export function isLocalBrowserHost() {
  if (typeof window === 'undefined') return true;
  return ['localhost', '127.0.0.1', '::1'].includes(window.location.hostname);
}

export function getClientId() {
  if (isLocalBrowserHost()) return 'demo-student';
  try {
    let existing = window.localStorage.getItem(CLIENT_ID_KEY);
    if (!existing) {
      const rand = typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID().replace(/-/g, '').slice(0, 12)
        : Math.random().toString(36).slice(2, 14);
      existing = `visitor-${rand}`;
      window.localStorage.setItem(CLIENT_ID_KEY, existing);
    }
    return existing;
  } catch {
    return 'demo-student';
  }
}

export function getSavedBackendUrl() {
  try {
    return (window.localStorage.getItem(STORAGE_KEY) || '').trim().replace(/\/+$/, '');
  } catch {
    return '';
  }
}

export function setSavedBackendUrl(url) {
  const cleaned = (url || '').trim().replace(/\/+$/, '');
  try {
    if (cleaned) window.localStorage.setItem(STORAGE_KEY, cleaned);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {}
  cachedBase = cleaned || null;
  resolvingPromise = null;
  return cleaned;
}

async function probeBackend(baseUrl) {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), 1800);
  try {
    const response = await fetch(`${baseUrl}/api/agents/status`, {
      signal: controller.signal,
    });
    const contentType = response.headers.get('content-type') || '';
    if (!response.ok || !contentType.includes('application/json')) return false;
    await response.json();
    return true;
  } catch {
    return false;
  } finally {
    window.clearTimeout(timer);
  }
}

export async function resolveApiBase(force = false) {
  if (ENV_API) return ENV_API;
  if (!force && cachedBase !== null) return cachedBase;
  if (!force && resolvingPromise) return resolvingPromise;

  resolvingPromise = (async () => {
    const saved = getSavedBackendUrl();
    if (saved && (await probeBackend(saved))) {
      cachedBase = saved;
      return cachedBase;
    }
    if (isLocalBrowserHost() && (await probeBackend(''))) {
      cachedBase = '';
      return cachedBase;
    }
    if (await probeBackend(LOCAL_FALLBACK_URL)) {
      cachedBase = LOCAL_FALLBACK_URL;
      return cachedBase;
    }
    cachedBase = saved || (isLocalBrowserHost() ? '' : LOCAL_FALLBACK_URL);
    return cachedBase;
  })();

  try {
    return await resolvingPromise;
  } finally {
    resolvingPromise = null;
  }
}

export async function apiFetch(path, options = {}) {
  const base = await resolveApiBase();
  const headers = new Headers(options.headers || {});
  if (!headers.has('X-Client-Id')) {
    headers.set('X-Client-Id', getClientId());
  }
  return fetch(`${base}${path}`, { ...options, headers });
}

export async function readApiJson(response, fallbackError = 'Could not reach the backend API.') {
  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('application/json')) {
    throw new Error(
      'Backend API is not connected on this host. Start FastAPI locally (port 8000) or set your Backend URL.',
    );
  }
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || fallbackError);
  }
  return data;
}

export async function streamAiChat(payload, { signal, onMeta, onToken } = {}) {
  const response = await apiFetch('/api/ai/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...payload, stream: true }),
    signal,
  });

  const contentType = response.headers.get('content-type') || '';
  if (!response.ok || contentType.includes('application/json')) {
    const data = await readApiJson(response, 'Your assistant is temporarily unavailable.');
    if (data.response && onToken) {
      onMeta?.(data);
      onToken(data.response);
    }
    return data;
  }

  if (!contentType.includes('text/event-stream') || !response.body) {
    throw new Error(
      'Backend API is not connected on this host. Start FastAPI locally (port 8000) or set your Backend URL.',
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let meta = {};
  let fullText = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop() || '';
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line.startsWith('data:')) continue;
      const payloadStr = line.slice(5).trim();
      if (!payloadStr || payloadStr === '[DONE]') continue;
      let event;
      try {
        event = JSON.parse(payloadStr);
      } catch {
        continue;
      }
      if (event.error) {
        throw new Error(event.error);
      }
      if (event.conversation_id || event.provider) {
        meta = { ...meta, ...event };
        onMeta?.(meta);
      }
      if (event.token) {
        fullText += event.token;
        onToken?.(event.token, fullText);
      }
    }
  }
  return { ...meta, response: fullText };
}
