/**
 * Public read-only API service functions built atop the centralized apiClient module.
 */

import { apiRequest } from './apiClient.js';

export async function fetchMeta(options = {}) {
  return apiRequest('/api/meta', options);
}

export async function fetchStats({ batch = '', branch = '' } = {}, options = {}) {
  const params = new URLSearchParams();
  if (batch) {
    params.set('batch', batch);
  }
  if (branch) {
    params.set('branch', branch);
  }
  const qs = params.toString();
  return apiRequest(qs ? `/api/stats?${qs}` : '/api/stats', options);
}

export async function fetchBatches({ branch = '' } = {}, options = {}) {
  const params = new URLSearchParams();
  if (branch) {
    params.set('branch', branch);
  }
  const qs = params.toString();
  return apiRequest(qs ? `/api/batches?${qs}` : '/api/batches', options);
}

export async function fetchStudents(
  {
    limit = 25,
    offset = 0,
    q = '',
    batch = '',
    branch = '',
    company = '',
    multi_only = false,
    sort = 'post_date',
    dir = 'desc',
  } = {},
  options = {}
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
  if (multi_only === true) {
    params.set('multi_only', 'true');
  }

  return apiRequest(`/api/students?${params.toString()}`, options);
}

export async function fetchStudentDetail(compositeKey, options = {}) {
  const params = new URLSearchParams();
  params.set('key', compositeKey);
  return apiRequest(`/api/student?${params.toString()}`, options);
}

export async function fetchCompanies(
  {
    limit = 25,
    offset = 0,
    q = '',
    batch = '',
    sort = 'offers_count',
    dir = 'desc',
  } = {},
  options = {}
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

  return apiRequest(`/api/companies?${params.toString()}`, options);
}
