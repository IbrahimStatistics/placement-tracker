/**
 * Centralized HTTP client targeting the FastAPI backend.
 * - Development: uses relative `/api/...` paths so requests route through Vite's `/api` proxy.
 * - Production (`import.meta.env.PROD`): requires `VITE_API_BASE_URL` (Render service origin)
 *   and fails explicitly instead of falling back to the Netlify frontend origin.
 */

export class ApiError extends Error {
  constructor(message, status, data = null, retryAfter = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
    this.retryAfter = retryAfter;
  }
}

function formatErrorDetail(parsed, status) {
  if (typeof parsed?.detail === 'string' && parsed.detail.trim()) {
    return parsed.detail;
  }
  if (Array.isArray(parsed?.detail) && parsed.detail.length > 0) {
    return parsed.detail
      .map((entry) => {
        const loc = Array.isArray(entry?.loc) ? entry.loc.slice(1).join('.') : '';
        const msg = entry?.msg || 'Validation error';
        return loc ? `${loc}: ${msg}` : msg;
      })
      .join('; ');
  }
  return `Request failed with status ${status}`;
}

export function getApiBaseUrl(env = import.meta.env) {
  const raw = env?.VITE_API_BASE_URL;
  const cleaned = raw === undefined || raw === null ? '' : String(raw).trim();

  if (!cleaned) {
    if (env?.PROD) {
      throw new ApiError(
        'Missing production API configuration: VITE_API_BASE_URL must be set to the backend service URL.',
        0,
        { code: 'MISSING_API_BASE_URL' }
      );
    }
    return '';
  }

  return cleaned.replace(/\/+$/, '').replace(/\/api$/i, '');
}

export function buildApiUrl(path, env = import.meta.env) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${getApiBaseUrl(env)}${normalizedPath}`;
}

export async function apiRequest(path, options = {}) {
  const url = buildApiUrl(path);
  const { headers = {}, token = null, body, ...rest } = options;

  const finalHeaders = { ...headers };
  if (token) {
    finalHeaders.Authorization = `Bearer ${token}`;
  }
  if (body && !(body instanceof FormData) && !finalHeaders['Content-Type']) {
    finalHeaders['Content-Type'] = 'application/json';
  }

  let response;
  try {
    response = await fetch(url, {
      ...rest,
      headers: finalHeaders,
      body,
    });
  } catch {
    throw new ApiError('Network error while contacting backend API.', 0, null);
  }

  let parsed = null;
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const detail = formatErrorDetail(parsed, response.status);
    const retryAfter = response.headers.get('Retry-After');
    throw new ApiError(detail, response.status, parsed, retryAfter);
  }

  return parsed;
}
