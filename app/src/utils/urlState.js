/**
 * Authoritative URL query parsing and link-building helpers for public routes.
 */

export const VALID_PAGE_SIZES = [25, 50, 100];
export const STUDENT_SORT_FIELDS = ['name', 'company', 'post_date', 'offer_count'];
export const COMPANY_SORT_FIELDS = [
  'offers_count',
  'students_count',
  'latest_post_date',
  'company',
];
export const VALID_DIRECTIONS = ['asc', 'desc'];

export const STUDENTS_CONTEXT_KEYS = [
  'q',
  'batch',
  'branch',
  'company',
  'multi_only',
  'sort',
  'dir',
  'page',
  'limit',
];

function parsePositiveInt(raw, fallback) {
  if (raw === null || raw === undefined || !/^\d+$/.test(String(raw).trim())) {
    return fallback;
  }
  const parsed = Number.parseInt(String(raw).trim(), 10);
  return Number.isSafeInteger(parsed) && parsed >= 1 ? parsed : fallback;
}

function parseLimit(raw, fallback = 25) {
  const parsed = parsePositiveInt(raw, fallback);
  return VALID_PAGE_SIZES.includes(parsed) ? parsed : fallback;
}

function parseAllowed(raw, allowed, fallback) {
  if (!raw) {
    return fallback;
  }
  const cleaned = String(raw).trim();
  return allowed.includes(cleaned) ? cleaned : fallback;
}

function cleanParam(raw) {
  if (raw === null || raw === undefined) {
    return '';
  }
  return String(raw).trim();
}

export function parseOverviewParams(searchParams) {
  return {
    batch: cleanParam(searchParams.get('batch')),
    branch: cleanParam(searchParams.get('branch')),
  };
}

export function buildOverviewSearchParams({ batch = '', branch = '' }) {
  const next = new URLSearchParams();
  if (cleanParam(batch)) {
    next.set('batch', cleanParam(batch));
  }
  if (cleanParam(branch)) {
    next.set('branch', cleanParam(branch));
  }
  return next;
}

export function parseStudentsParams(searchParams) {
  return {
    q: searchParams.get('q') ?? '',
    batch: cleanParam(searchParams.get('batch')),
    branch: cleanParam(searchParams.get('branch')),
    company: cleanParam(searchParams.get('company')),
    multi_only: searchParams.get('multi_only') === 'true',
    sort: parseAllowed(searchParams.get('sort'), STUDENT_SORT_FIELDS, 'post_date'),
    dir: parseAllowed(searchParams.get('dir'), VALID_DIRECTIONS, 'desc'),
    page: parsePositiveInt(searchParams.get('page'), 1),
    limit: parseLimit(searchParams.get('limit'), 25),
  };
}

export function buildStudentsSearchParams(state) {
  const next = new URLSearchParams();
  const q = typeof state.q === 'string' ? state.q.trim() : '';
  const batch = cleanParam(state.batch);
  const branch = cleanParam(state.branch);
  const company = cleanParam(state.company);
  const sort = parseAllowed(state.sort, STUDENT_SORT_FIELDS, 'post_date');
  const dir = parseAllowed(state.dir, VALID_DIRECTIONS, 'desc');
  const page = Number.isInteger(state.page) && state.page >= 1 ? state.page : 1;
  const limit = VALID_PAGE_SIZES.includes(state.limit) ? state.limit : 25;

  if (q) {
    next.set('q', q);
  }
  if (batch) {
    next.set('batch', batch);
  }
  if (branch) {
    next.set('branch', branch);
  }
  if (company) {
    next.set('company', company);
  }
  if (state.multi_only === true) {
    next.set('multi_only', 'true');
  }
  if (sort !== 'post_date') {
    next.set('sort', sort);
  }
  if (dir !== 'desc') {
    next.set('dir', dir);
  }
  if (page !== 1) {
    next.set('page', String(page));
  }
  if (limit !== 25) {
    next.set('limit', String(limit));
  }
  return next;
}

export function parseCompaniesParams(searchParams) {
  return {
    q: searchParams.get('q') ?? '',
    batch: cleanParam(searchParams.get('batch')),
    sort: parseAllowed(searchParams.get('sort'), COMPANY_SORT_FIELDS, 'offers_count'),
    dir: parseAllowed(searchParams.get('dir'), VALID_DIRECTIONS, 'desc'),
    page: parsePositiveInt(searchParams.get('page'), 1),
    limit: parseLimit(searchParams.get('limit'), 25),
  };
}

export function buildCompaniesSearchParams(state) {
  const next = new URLSearchParams();
  const q = typeof state.q === 'string' ? state.q.trim() : '';
  const batch = cleanParam(state.batch);
  const sort = parseAllowed(state.sort, COMPANY_SORT_FIELDS, 'offers_count');
  const dir = parseAllowed(state.dir, VALID_DIRECTIONS, 'desc');
  const page = Number.isInteger(state.page) && state.page >= 1 ? state.page : 1;
  const limit = VALID_PAGE_SIZES.includes(state.limit) ? state.limit : 25;

  if (q) {
    next.set('q', q);
  }
  if (batch) {
    next.set('batch', batch);
  }
  if (sort !== 'offers_count') {
    next.set('sort', sort);
  }
  if (dir !== 'desc') {
    next.set('dir', dir);
  }
  if (page !== 1) {
    next.set('page', String(page));
  }
  if (limit !== 25) {
    next.set('limit', String(limit));
  }
  return next;
}

export function buildStudentDetailUrl(studentKey, currentSearchParams = null) {
  const basePath = `/student/${encodeURIComponent(studentKey)}`;
  if (!currentSearchParams) {
    return basePath;
  }
  const forwarded = new URLSearchParams();
  for (const key of STUDENTS_CONTEXT_KEYS) {
    const val = currentSearchParams.get(key);
    if (val !== null && val !== '') {
      forwarded.set(key, val);
    }
  }
  const qs = forwarded.toString();
  return qs ? `${basePath}?${qs}` : basePath;
}

export function extractStudentsReturnUrl(detailSearchParams) {
  if (!detailSearchParams) {
    return '/students';
  }
  const preserved = new URLSearchParams();
  for (const key of STUDENTS_CONTEXT_KEYS) {
    const val = detailSearchParams.get(key);
    if (val !== null && val !== '') {
      preserved.set(key, val);
    }
  }
  const qs = preserved.toString();
  return qs ? `/students?${qs}` : '/students';
}
