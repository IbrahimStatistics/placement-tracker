/**
 * Administrator API service layer (auth, Excel import, placement management).
 * Stores bearer tokens strictly in application memory and sessionStorage.
 */

import { ApiError, apiRequest } from './apiClient.js';

export const ADMIN_TOKEN_STORAGE_KEY = 'placement_tracker_admin_token';

let inMemoryToken = readSessionToken();

function readSessionToken() {
  if (typeof window === 'undefined' || !window.sessionStorage) {
    return null;
  }
  try {
    const stored = window.sessionStorage.getItem(ADMIN_TOKEN_STORAGE_KEY);
    return stored && stored.trim() ? stored : null;
  } catch {
    return null;
  }
}

export function getAdminToken() {
  if (inMemoryToken) {
    return inMemoryToken;
  }
  const restored = readSessionToken();
  if (restored) {
    inMemoryToken = restored;
  }
  return inMemoryToken;
}

export function setAdminToken(token) {
  const clean = typeof token === 'string' && token.trim() ? token : null;
  inMemoryToken = clean;
  if (typeof window === 'undefined' || !window.sessionStorage) {
    return;
  }
  try {
    if (clean) {
      window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, clean);
    } else {
      window.sessionStorage.removeItem(ADMIN_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota/availability errors while preserving in-memory token.
  }
}

export function clearAdminToken() {
  inMemoryToken = null;
  if (typeof window === 'undefined' || !window.sessionStorage) {
    return;
  }
  try {
    window.sessionStorage.removeItem(ADMIN_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors during sign-out cleanup.
  }
}

async function authedAdminRequest(path, { token, ...options } = {}) {
  const activeToken = token ?? getAdminToken();
  try {
    return await apiRequest(path, {
      ...options,
      token: activeToken,
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      clearAdminToken();
    }
    throw err;
  }
}

export async function login(adminKey) {
  const data = await apiRequest('/api/admin/login', {
    method: 'POST',
    body: JSON.stringify({ admin_key: adminKey }),
  });
  if (data?.access_token) {
    setAdminToken(data.access_token);
  }
  return data;
}

export function logout() {
  clearAdminToken();
}

export async function importWorkbook(
  file,
  { dryRun = true, duplicates = 'skip', token } = {}
) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('dry_run', dryRun ? 'true' : 'false');
  formData.append('duplicates', duplicates === 'include' ? 'include' : 'skip');

  return authedAdminRequest('/api/admin/import', {
    method: 'POST',
    body: formData,
    token,
  });
}

export async function listPlacements(
  {
    limit = 25,
    offset = 0,
    q = '',
    batch = '',
    branch = '',
    company = '',
    needs_check = '',
    sort = 'updated_at',
    dir = 'desc',
  } = {},
  token
) {
  const params = new URLSearchParams();
  params.set('limit', String(limit));
  params.set('offset', String(offset));
  params.set('sort', sort);
  params.set('dir', dir);

  const trimmedQ = typeof q === 'string' ? q.trim() : '';
  if (trimmedQ) {
    params.set('q', trimmedQ);
  }
  if (batch) {
    params.set('batch', batch);
  }
  if (branch) {
    params.set('branch', branch);
  }
  if (company) {
    params.set('company', company);
  }
  if (needs_check === true || needs_check === 'true') {
    params.set('needs_check', 'true');
  } else if (needs_check === false || needs_check === 'false') {
    params.set('needs_check', 'false');
  }

  return authedAdminRequest(`/api/admin/placements?${params.toString()}`, { token });
}

export async function patchPlacement(id, changes, token) {
  return authedAdminRequest(`/api/admin/placements/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
    token,
  });
}

export async function deletePlacement(id, token) {
  return authedAdminRequest(`/api/admin/placements/${id}`, {
    method: 'DELETE',
    token,
  });
}
