/**
 * Date-only and display formatting helpers ensuring zero timezone shifts and no literal null/undefined.
 */

const ISO_DATE_PREFIX_RE = /^(\d{4})-(\d{2})-(\d{2})(?:$|[T\s])/;

/**
 * Format an ISO date string (`YYYY-MM-DD`) strictly as `dd-mm-yyyy` without Date timezone conversion.
 */
export function formatDateDdMmYyyy(value) {
  if (value === null || value === undefined) {
    return null;
  }
  const raw = String(value).trim();
  if (!raw) {
    return null;
  }
  const match = ISO_DATE_PREFIX_RE.exec(raw);
  if (!match) {
    return raw;
  }
  const [, yyyy, mm, dd] = match;
  return `${dd}-${mm}-${yyyy}`;
}

/**
 * Format an aggregate LPA value returned by `/api/stats`, returning null when missing.
 */
export function formatPackageLpa(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return null;
  }
  return `${Number(value).toFixed(2)} LPA`;
}

/**
 * Normalize optional display text so blank values render uniformly as dashes.
 */
export function cleanDisplayValue(value) {
  if (value === null || value === undefined) {
    return null;
  }
  const text = String(value).trim();
  return text ? text : null;
}
