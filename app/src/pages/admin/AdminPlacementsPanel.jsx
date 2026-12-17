import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from '../../services/apiClient.js';
import { fetchMeta } from '../../services/placementService.js';
import {
  deletePlacement,
  listPlacements,
  patchPlacement,
} from '../../services/adminService.js';

const CANONICAL_BRANCHES = ['IIoT', 'A&R', 'AI-DS', 'AI-ML'];
const PAGE_SIZES = [25, 50, 100];

const SORTABLE_COLUMNS = [
  { key: 'id', label: 'ID', defaultDir: 'desc' },
  { key: 'name', label: 'Student', defaultDir: 'asc' },
  { key: 'enrollment_no', label: 'Enrollment', defaultDir: 'asc' },
  { key: 'branch', label: 'Branch', defaultDir: 'asc' },
  { key: 'batch', label: 'Batch', defaultDir: 'asc' },
  { key: 'company', label: 'Company', defaultDir: 'asc' },
  { key: 'role', label: 'Role', defaultDir: 'asc' },
  { key: 'comp_max_lpa', label: 'Compensation', defaultDir: 'desc' },
  { key: 'post_date', label: 'Post date', defaultDir: 'desc' },
  { key: 'needs_check', label: 'Needs check', defaultDir: 'desc' },
  { key: 'updated_at', label: 'Updated', defaultDir: 'desc' },
];

const EDITABLE_STRING_FIELDS = [
  'enrollment_no',
  'name',
  'branch',
  'batch',
  'company',
  'role',
  'compensation_raw',
  'confidence',
  'compensation_source',
  'offer_type',
  'post_date',
];

function formatCompensation(row) {
  if (!row.compensation_raw && row.comp_max_lpa === null) {
    return '—';
  }
  const hasNumeric = row.comp_min_lpa !== null && row.comp_max_lpa !== null;
  if (!hasNumeric) {
    return row.compensation_raw || '—';
  }
  const lpaLabel =
    row.comp_min_lpa === row.comp_max_lpa
      ? `${row.comp_min_lpa} LPA`
      : `${row.comp_min_lpa}–${row.comp_max_lpa} LPA`;
  return `${row.compensation_raw || lpaLabel} (${lpaLabel} · ${row.comp_period || 'unknown'})`;
}

function formatTimestamp(isoString) {
  if (!isoString) {
    return '—';
  }
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) {
    return isoString;
  }
  return parsed.toISOString().slice(0, 16).replace('T', ' ');
}

function buildInitialEditState(row) {
  return {
    enrollment_no: row.enrollment_no ?? '',
    name: row.name ?? '',
    branch: row.branch ?? '',
    batch: row.batch ?? '',
    company: row.company ?? '',
    role: row.role ?? '',
    compensation_raw: row.compensation_raw ?? '',
    confidence: row.confidence ?? '',
    compensation_source: row.compensation_source ?? '',
    offer_type: row.offer_type ?? '',
    post_date: row.post_date ?? '',
    needs_check: Boolean(row.needs_check),
  };
}

function computePatchPayload(originalRow, formState) {
  const changes = {};
  for (const field of EDITABLE_STRING_FIELDS) {
    const rawForm = String(formState[field] ?? '');
    const trimmedForm = rawForm.trim();
    const nextVal = trimmedForm === '' ? null : trimmedForm;

    const rawOrig = originalRow[field];
    const origVal =
      rawOrig === null || rawOrig === undefined || String(rawOrig).trim() === ''
        ? null
        : String(rawOrig).trim();

    if (nextVal !== origVal) {
      changes[field] = nextVal;
    }
  }

  if (Boolean(formState.needs_check) !== Boolean(originalRow.needs_check)) {
    changes.needs_check = Boolean(formState.needs_check);
  }

  return changes;
}

function validatePatchChanges(changes) {
  if (Object.keys(changes).length === 0) {
    return 'Change at least one field before saving.';
  }
  if ('name' in changes && !changes.name) {
    return 'Student name cannot be empty.';
  }
  if ('company' in changes && !changes.company) {
    return 'Company cannot be empty.';
  }
  if (
    'enrollment_no' in changes &&
    changes.enrollment_no !== null &&
    !/^not found$/i.test(changes.enrollment_no) &&
    !/^\d{9,11}$/.test(changes.enrollment_no)
  ) {
    return 'Enrollment number must be 9 to 11 digits, or leave blank.';
  }
  if (
    'batch' in changes &&
    changes.batch !== null &&
    !/^not found$/i.test(changes.batch) &&
    !/^\d{4}-\d{2}$/.test(changes.batch)
  ) {
    return 'Batch must follow YYYY-YY format (e.g. 2022-26), or leave blank.';
  }
  return '';
}

/**
 * Server-side paginated, filtered, and sorted admin placements management table.
 */
export default function AdminPlacementsPanel({ token, onUnauthorized }) {
  const [metaOptions, setMetaOptions] = useState({
    batches: [],
    branches: [],
    companies: [],
  });
  const [metaWarning, setMetaWarning] = useState('');

  const [limit, setLimit] = useState(25);
  const [offset, setOffset] = useState(0);
  const [searchInput, setSearchInput] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [batchFilter, setBatchFilter] = useState('');
  const [branchFilter, setBranchFilter] = useState('');
  const [companyFilter, setCompanyFilter] = useState('');
  const [needsCheckFilter, setNeedsCheckFilter] = useState('');
  const [sort, setSort] = useState('updated_at');
  const [dir, setDir] = useState('desc');

  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [fetchError, setFetchError] = useState('');
  const [actionBanner, setActionBanner] = useState(null);

  const [editingRow, setEditingRow] = useState(null);
  const [editForm, setEditForm] = useState(null);
  const [editError, setEditError] = useState('');
  const [isSavingEdit, setIsSavingEdit] = useState(false);

  const [deletingRow, setDeletingRow] = useState(null);
  const [deleteError, setDeleteError] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);

  const requestCounterRef = useRef(0);
  const hasLoadedOnceRef = useRef(false);

  useEffect(() => {
    let active = true;
    fetchMeta()
      .then((data) => {
        if (!active) {
          return;
        }
        setMetaOptions({
          batches: Array.isArray(data?.batches) ? data.batches : [],
          branches: Array.isArray(data?.branches) ? data.branches : [],
          companies: Array.isArray(data?.companies) ? data.companies : [],
        });
        setMetaWarning('');
      })
      .catch((err) => {
        if (active) {
          setMetaWarning(err?.message || 'Filter dropdown metadata unavailable.');
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (searchInput === debouncedQ) {
      return undefined;
    }
    const timer = window.setTimeout(() => {
      setDebouncedQ(searchInput);
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, debouncedQ]);

  const loadPlacements = useCallback(async () => {
    const reqId = ++requestCounterRef.current;
    if (hasLoadedOnceRef.current) {
      setIsRefreshing(true);
    } else {
      setIsInitialLoading(true);
    }
    setFetchError('');

    try {
      const data = await listPlacements(
        {
          limit,
          offset,
          q: debouncedQ,
          batch: batchFilter,
          branch: branchFilter,
          company: companyFilter,
          needs_check: needsCheckFilter,
          sort,
          dir,
        },
        token
      );
      if (reqId !== requestCounterRef.current) {
        return;
      }
      setItems(Array.isArray(data?.items) ? data.items : []);
      setTotal(Number.isFinite(data?.total) ? data.total : 0);
      hasLoadedOnceRef.current = true;
    } catch (err) {
      if (reqId !== requestCounterRef.current) {
        return;
      }
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setFetchError(err?.message || 'Unable to load placement records.');
    } finally {
      if (reqId === requestCounterRef.current) {
        setIsInitialLoading(false);
        setIsRefreshing(false);
      }
    }
  }, [
    limit,
    offset,
    debouncedQ,
    batchFilter,
    branchFilter,
    companyFilter,
    needsCheckFilter,
    sort,
    dir,
    token,
    onUnauthorized,
  ]);

  useEffect(() => {
    loadPlacements();
  }, [loadPlacements]);

  useEffect(() => {
    if (!editingRow && !deletingRow) {
      return undefined;
    }
    function handleKeyDown(event) {
      if (event.key !== 'Escape') {
        return;
      }
      if (editingRow && !isSavingEdit) {
        setEditingRow(null);
        setEditForm(null);
        setEditError('');
      } else if (deletingRow && !isDeleting) {
        setDeletingRow(null);
        setDeleteError('');
      }
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [editingRow, deletingRow, isSavingEdit, isDeleting]);

  function handleSortClick(col) {
    setOffset(0);
    if (sort === col.key) {
      setDir((prev) => (prev === 'asc' ? 'desc' : 'asc'));
    } else {
      setSort(col.key);
      setDir(col.defaultDir);
    }
  }

  function handleResetFilters() {
    setSearchInput('');
    setDebouncedQ('');
    setBatchFilter('');
    setBranchFilter('');
    setCompanyFilter('');
    setNeedsCheckFilter('');
    setOffset(0);
  }

  function openEditModal(row) {
    setActionBanner(null);
    setEditError('');
    setEditingRow(row);
    setEditForm(buildInitialEditState(row));
  }

  function closeEditModal() {
    if (isSavingEdit) {
      return;
    }
    setEditingRow(null);
    setEditForm(null);
    setEditError('');
  }

  async function handleSaveEdit(event) {
    event.preventDefault();
    if (!editingRow || !editForm) {
      return;
    }
    const changes = computePatchPayload(editingRow, editForm);
    const clientValidationError = validatePatchChanges(changes);
    if (clientValidationError) {
      setEditError(clientValidationError);
      return;
    }

    setIsSavingEdit(true);
    setEditError('');

    try {
      const updated = await patchPlacement(editingRow.id, changes, token);
      setEditingRow(null);
      setEditForm(null);
      setActionBanner({
        tone: 'success',
        message: `Saved changes to placement #${updated.id} (${updated.name} at ${updated.company}).`,
      });
      await loadPlacements();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setEditError(err?.message || 'Unable to update placement record.');
    } finally {
      setIsSavingEdit(false);
    }
  }

  function openDeleteModal(row) {
    setActionBanner(null);
    setDeleteError('');
    setDeletingRow(row);
  }

  function closeDeleteModal() {
    if (isDeleting) {
      return;
    }
    setDeletingRow(null);
    setDeleteError('');
  }

  async function handleConfirmDelete() {
    if (!deletingRow) {
      return;
    }
    const targetRow = deletingRow;
    const isFinalRowOnFinalPage = items.length === 1 && offset > 0 && offset + items.length >= total;

    setIsDeleting(true);
    setDeleteError('');

    try {
      await deletePlacement(targetRow.id, token);
      setDeletingRow(null);
      setActionBanner({
        tone: 'success',
        message: `Deleted placement record #${targetRow.id} for ${targetRow.name} at ${targetRow.company}.`,
      });
      if (isFinalRowOnFinalPage) {
        setOffset((prev) => Math.max(0, prev - limit));
      } else {
        await loadPlacements();
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      const message = err?.message || 'Unable to delete placement record.';
      setDeleteError(message);
      setActionBanner({
        tone: 'error',
        message: `Failed to delete placement #${targetRow.id}: ${message}`,
      });
    } finally {
      setIsDeleting(false);
    }
  }

  const branchChoices = Array.from(
    new Set([
      ...CANONICAL_BRANCHES,
      ...(metaOptions.branches || []),
      ...(editingRow?.branch ? [editingRow.branch] : []),
    ])
  );

  const hasActiveFilters = Boolean(
    searchInput || batchFilter || branchFilter || companyFilter || needsCheckFilter
  );

  const rangeStart = total === 0 || items.length === 0 ? 0 : offset + 1;
  const rangeEnd = total === 0 ? 0 : Math.min(offset + items.length, total);

  return (
    <section className="admin-panel" aria-labelledby="placements-panel-title">
      <div className="admin-panel__header">
        <div>
          <h2 id="placements-panel-title" className="admin-section-title">
            Placement Records
          </h2>
          <p className="admin-hint">
            Server-side paginated management across all placement offer rows.
          </p>
        </div>
        <button
          type="button"
          className="admin-btn admin-btn--sm"
          onClick={() => loadPlacements()}
          disabled={isInitialLoading || isRefreshing}
        >
          Refresh
        </button>
      </div>

      {metaWarning ? (
        <div className="admin-alert admin-alert--warning" role="status">
          {metaWarning}
        </div>
      ) : null}

      <div className="placements-toolbar">
        <div className="admin-field">
          <label className="admin-label" htmlFor="placements-search-input">
            Search
          </label>
          <input
            id="placements-search-input"
            type="search"
            className="admin-input"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Name, enrollment, company, or role"
          />
        </div>

        <div className="admin-field">
          <label className="admin-label" htmlFor="placements-batch-filter">
            Batch
          </label>
          <select
            id="placements-batch-filter"
            className="admin-select"
            value={batchFilter}
            onChange={(event) => {
              setBatchFilter(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">All batches</option>
            {metaOptions.batches.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </div>

        <div className="admin-field">
          <label className="admin-label" htmlFor="placements-branch-filter">
            Branch
          </label>
          <select
            id="placements-branch-filter"
            className="admin-select"
            value={branchFilter}
            onChange={(event) => {
              setBranchFilter(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">All branches</option>
            {metaOptions.branches.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </div>

        <div className="admin-field">
          <label className="admin-label" htmlFor="placements-company-filter">
            Company
          </label>
          <select
            id="placements-company-filter"
            className="admin-select"
            value={companyFilter}
            onChange={(event) => {
              setCompanyFilter(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">All companies</option>
            {metaOptions.companies.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </div>

        <div className="admin-field">
          <label className="admin-label" htmlFor="placements-needs-check-filter">
            Needs check
          </label>
          <select
            id="placements-needs-check-filter"
            className="admin-select"
            value={needsCheckFilter}
            onChange={(event) => {
              setNeedsCheckFilter(event.target.value);
              setOffset(0);
            }}
          >
            <option value="">All</option>
            <option value="true">True</option>
            <option value="false">False</option>
          </select>
        </div>

        <div className="admin-actions">
          <button
            type="button"
            className="admin-btn"
            onClick={handleResetFilters}
            disabled={!hasActiveFilters}
          >
            Clear
          </button>
        </div>
      </div>

      <div className="placements-status-bar">
        <span className="placements-status-slot" role="status" aria-live="polite">
          {isRefreshing ? 'Refreshing records…' : ''}
        </span>
        {actionBanner ? (
          <div
            className={`admin-alert ${
              actionBanner.tone === 'error' ? 'admin-alert--error' : 'admin-alert--success'
            }`}
            role={actionBanner.tone === 'error' ? 'alert' : 'status'}
          >
            {actionBanner.message}
          </div>
        ) : null}
      </div>

      {fetchError ? (
        <div className="admin-alert admin-alert--error" role="alert">
          {fetchError}{' '}
          <button type="button" className="admin-btn admin-btn--sm" onClick={() => loadPlacements()}>
            Retry
          </button>
        </div>
      ) : null}

      <div className="admin-table-wrap admin-table-wrap--placements">
        <table className="admin-table">
          <thead>
            <tr>
              {SORTABLE_COLUMNS.map((col) => {
                const isActive = sort === col.key;
                const ariaSort = isActive
                  ? dir === 'asc'
                    ? 'ascending'
                    : 'descending'
                  : 'none';
                const arrow = isActive ? (dir === 'asc' ? '↑' : '↓') : '↕';
                return (
                  <th key={col.key} scope="col" aria-sort={ariaSort}>
                    <button
                      type="button"
                      className={`sort-button ${isActive ? 'sort-button--active' : ''}`}
                      onClick={() => handleSortClick(col)}
                      aria-label={`Sort by ${col.label}`}
                    >
                      <span>{col.label}</span>
                      <span className="sort-indicator" aria-hidden="true">
                        {arrow}
                      </span>
                    </button>
                  </th>
                );
              })}
              <th scope="col">Actions</th>
            </tr>
          </thead>
          <tbody>
            {isInitialLoading ? (
              <tr>
                <td className="admin-table__state-cell" colSpan={SORTABLE_COLUMNS.length + 1}>
                  Loading placement records…
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td className="admin-table__state-cell" colSpan={SORTABLE_COLUMNS.length + 1}>
                  No matching placement records found.
                </td>
              </tr>
            ) : (
              items.map((row) => (
                <tr key={row.id}>
                  <td className="admin-mono">{row.id}</td>
                  <td>
                    <div className="admin-cell-stack">
                      <span>{row.name}</span>
                      <span className="admin-cell-sub">{row.student_key}</span>
                    </div>
                  </td>
                  <td className="admin-mono">{row.enrollment_no || '—'}</td>
                  <td>{row.branch || '—'}</td>
                  <td>{row.batch || '—'}</td>
                  <td>{row.company}</td>
                  <td>{row.role || '—'}</td>
                  <td>{formatCompensation(row)}</td>
                  <td className="admin-mono">{row.post_date || '—'}</td>
                  <td>
                    <span
                      className={`admin-badge ${
                        row.needs_check ? 'admin-badge--warning' : 'admin-badge--success'
                      }`}
                    >
                      {row.needs_check ? 'Needs check' : 'Verified'}
                    </span>
                  </td>
                  <td className="admin-mono">{formatTimestamp(row.updated_at)}</td>
                  <td>
                    <div className="admin-actions">
                      <button
                        type="button"
                        className="admin-btn admin-btn--sm"
                        onClick={() => openEditModal(row)}
                        aria-label={`Edit ${row.name} at ${row.company}`}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="admin-btn admin-btn--sm admin-btn--danger"
                        onClick={() => openDeleteModal(row)}
                        aria-label={`Delete ${row.name} at ${row.company}`}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="placements-pagination">
        <div className="placements-pagination__range">
          {rangeStart}–{rangeEnd} of {total}
        </div>

        <div className="placements-pagination__controls">
          <div className="placements-page-size">
            <label className="admin-label" htmlFor="placements-page-size">
              Page size
            </label>
            <select
              id="placements-page-size"
              className="admin-select"
              value={limit}
              onChange={(event) => {
                setLimit(Number(event.target.value));
                setOffset(0);
              }}
            >
              {PAGE_SIZES.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </div>

          <div className="admin-actions">
            <button
              type="button"
              className="admin-btn admin-btn--sm"
              onClick={() => setOffset((prev) => Math.max(0, prev - limit))}
              disabled={offset === 0 || isInitialLoading || isRefreshing}
            >
              Previous
            </button>
            <button
              type="button"
              className="admin-btn admin-btn--sm"
              onClick={() => setOffset((prev) => prev + limit)}
              disabled={offset + limit >= total || isInitialLoading || isRefreshing}
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {editingRow && editForm ? (
        <div
          className="admin-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="edit-placement-title"
        >
          <div className="admin-modal">
            <div className="admin-modal__header">
              <div>
                <h3 id="edit-placement-title" className="admin-section-title">
                  Edit Placement #{editingRow.id}
                </h3>
                <p className="admin-hint">
                  Student key: <span className="admin-mono">{editingRow.student_key}</span>
                </p>
              </div>
              <button
                type="button"
                className="admin-btn admin-btn--sm"
                onClick={closeEditModal}
                disabled={isSavingEdit}
              >
                Close
              </button>
            </div>

            <form onSubmit={handleSaveEdit} noValidate>
              {editError ? (
                <div className="admin-alert admin-alert--error" role="alert">
                  {editError}
                </div>
              ) : null}

              <div className="edit-form-grid">
                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-name">
                    Name *
                  </label>
                  <input
                    id="edit-name"
                    type="text"
                    className="admin-input"
                    value={editForm.name}
                    onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                    required
                    autoFocus
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-enrollment-no">
                    Enrollment No (9–11 digits or blank)
                  </label>
                  <input
                    id="edit-enrollment-no"
                    type="text"
                    className="admin-input admin-mono"
                    value={editForm.enrollment_no}
                    onChange={(e) => setEditForm({ ...editForm, enrollment_no: e.target.value })}
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-branch">
                    Branch
                  </label>
                  <select
                    id="edit-branch"
                    className="admin-select"
                    value={editForm.branch}
                    onChange={(e) => setEditForm({ ...editForm, branch: e.target.value })}
                  >
                    <option value="">None (NULL)</option>
                    {branchChoices.map((b) => (
                      <option key={b} value={b}>
                        {b}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-batch">
                    Batch (YYYY-YY or blank)
                  </label>
                  <input
                    id="edit-batch"
                    type="text"
                    className="admin-input"
                    value={editForm.batch}
                    onChange={(e) => setEditForm({ ...editForm, batch: e.target.value })}
                    placeholder="2022-26"
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-company">
                    Company *
                  </label>
                  <input
                    id="edit-company"
                    type="text"
                    className="admin-input"
                    value={editForm.company}
                    onChange={(e) => setEditForm({ ...editForm, company: e.target.value })}
                    required
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-role">
                    Role
                  </label>
                  <input
                    id="edit-role"
                    type="text"
                    className="admin-input"
                    value={editForm.role}
                    onChange={(e) => setEditForm({ ...editForm, role: e.target.value })}
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-compensation-raw">
                    Expected Compensation (raw)
                  </label>
                  <input
                    id="edit-compensation-raw"
                    type="text"
                    className="admin-input"
                    value={editForm.compensation_raw}
                    onChange={(e) => setEditForm({ ...editForm, compensation_raw: e.target.value })}
                    placeholder="e.g. 6.5 LPA or 25K / month"
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-post-date">
                    Post Date
                  </label>
                  <input
                    id="edit-post-date"
                    type="date"
                    className="admin-input"
                    value={editForm.post_date}
                    onChange={(e) => setEditForm({ ...editForm, post_date: e.target.value })}
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-confidence">
                    Confidence
                  </label>
                  <input
                    id="edit-confidence"
                    type="text"
                    className="admin-input"
                    value={editForm.confidence}
                    onChange={(e) => setEditForm({ ...editForm, confidence: e.target.value })}
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-compensation-source">
                    Compensation Source
                  </label>
                  <input
                    id="edit-compensation-source"
                    type="text"
                    className="admin-input"
                    value={editForm.compensation_source}
                    onChange={(e) =>
                      setEditForm({ ...editForm, compensation_source: e.target.value })
                    }
                  />
                </div>

                <div className="admin-field">
                  <label className="admin-label" htmlFor="edit-offer-type">
                    Offer Type
                  </label>
                  <input
                    id="edit-offer-type"
                    type="text"
                    className="admin-input"
                    value={editForm.offer_type}
                    onChange={(e) => setEditForm({ ...editForm, offer_type: e.target.value })}
                  />
                </div>

                <div className="edit-checkbox-row">
                  <input
                    id="edit-needs-check"
                    type="checkbox"
                    checked={editForm.needs_check}
                    onChange={(e) => setEditForm({ ...editForm, needs_check: e.target.checked })}
                  />
                  <label className="admin-label" htmlFor="edit-needs-check">
                    Needs check
                  </label>
                </div>
              </div>

              <div className="admin-modal__footer">
                <button
                  type="button"
                  className="admin-btn"
                  onClick={closeEditModal}
                  disabled={isSavingEdit}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="admin-btn admin-btn--primary"
                  disabled={isSavingEdit}
                >
                  {isSavingEdit ? 'Saving…' : 'Save changes'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}

      {deletingRow ? (
        <div
          className="admin-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-placement-title"
        >
          <div className="admin-modal admin-modal--narrow">
            <div className="admin-modal__header">
              <h3 id="delete-placement-title" className="admin-section-title">
                Confirm Deletion
              </h3>
            </div>

            <p className="page-subtitle">
              Permanently delete placement #{deletingRow.id} for{' '}
              <strong>{deletingRow.name}</strong> at <strong>{deletingRow.company}</strong>?
            </p>

            {deleteError ? (
              <div className="admin-alert admin-alert--error" role="alert">
                {deleteError}
              </div>
            ) : null}

            <div className="admin-modal__footer">
              <button
                type="button"
                className="admin-btn"
                onClick={closeDeleteModal}
                disabled={isDeleting}
                autoFocus
              >
                Cancel
              </button>
              <button
                type="button"
                className="admin-btn admin-btn--danger"
                onClick={handleConfirmDelete}
                disabled={isDeleting}
              >
                {isDeleting ? 'Deleting…' : 'Confirm delete'}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
