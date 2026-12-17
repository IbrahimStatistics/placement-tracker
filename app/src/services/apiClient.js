/**
 * Centralized HTTP client targeting the FastAPI backend.
 * Uses VITE_API_BASE_URL when configured (e.g. production Netlify -> Render)
 * and relative paths locally so requests go through Vite's /api dev proxy.
 */

export function getApiBaseUrl() {
  const configured = import.meta.env?.VITE_API_BASE_URL;
  if (!configured || !String(configured).trim()) {
    return '';
  }
  return String(configured).trim().replace(/\/+$/, '');
}

export class ApiError extends Error {
  constructor(message, status, data = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.data = data;
  }
}

export async function apiRequest(path, options = {}) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${getApiBaseUrl()}${normalizedPath}`;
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
    const detail = parsed?.detail || `Request failed with status ${response.status}`;
    throw new ApiError(detail, response.status, parsed);
  }

  return parsed;
}
