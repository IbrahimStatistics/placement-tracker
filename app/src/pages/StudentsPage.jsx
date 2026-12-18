import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import PublicLayout from '../components/PublicLayout.jsx';
import PaginationControls from '../components/PaginationControls.jsx';
import { fetchMeta, fetchStudents } from '../services/placementService.js';
import { cleanDisplayValue, formatDateDdMmYyyy } from '../utils/formatters.js';
import {
  buildStudentDetailUrl,
  buildStudentsSearchParams,
  parseStudentsParams,
  STUDENT_SORT_FIELDS,
} from '../utils/urlState.js';

const SORT_COLUMNS = [
  { key: 'name', label: 'Name', defaultDir: 'asc' },
  { key: 'company', label: 'Company', defaultDir: 'asc' },
  { key: 'post_date', label: 'Post date', defaultDir: 'desc' },
  { key: 'offer_count', label: 'Offer count', defaultDir: 'desc' },
];

const SORT_LABELS = {
  name: 'Name',
  company: 'Company',
  post_date: 'Post date',
  offer_count: 'Offer count',
};

function SortHeaderButton({ columnKey, label, activeSort, activeDir, onToggle }) {
  const isActive = activeSort === columnKey;
  const indicator = isActive ? (activeDir === 'asc' ? '↑' : '↓') : '↕';
  return (
    <th
      scope="col"
      aria-sort={isActive ? (activeDir === 'asc' ? 'ascending' : 'descending') : 'none'}
    >
      <button
        type="button"
        className={`pub-sort-btn ${isActive ? 'pub-sort-btn--active' : ''}`}
        onClick={() => onToggle(columnKey)}
        aria-label={`Sort by ${label}`}
      >
        <span>{label}</span>
        <span aria-hidden="true">{indicator}</span>
      </button>
    </th>
  );
}

/**
 * Public Students directory (`/students`): server-grouped, filtered, sorted, paginated list.
 */
export default function StudentsPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlState = useMemo(() => parseStudentsParams(searchParams), [searchParams]);

  const [searchInput, setSearchInput] = useState(urlState.q);
  const [isMobileFiltersOpen, setIsMobileFiltersOpen] = useState(false);

  const [meta, setMeta] = useState({ batches: [], branches: [], companies: [] });
  const [data, setData] = useState({ items: [], total: 0 });
  const [hasLoadedOnce, setHasLoadedOnce] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isUpdating, setIsUpdating] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [reloadSeq, setReloadSeq] = useState(0);

  useEffect(() => {
    setSearchInput(urlState.q);
  }, [urlState.q]);

  useEffect(() => {
    const controller = new AbortController();
    fetchMeta({ signal: controller.signal })
      .then((res) => {
        setMeta({
          batches: Array.isArray(res?.batches) ? res.batches : [],
          branches: Array.isArray(res?.branches) ? res.branches : [],
          companies: Array.isArray(res?.companies) ? res.companies : [],
        });
      })
      .catch(() => {
        // Non-blocking fallback for filter options
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const nextTrimmed = searchInput.trim();
    const currentTrimmed = urlState.q.trim();
    if (nextTrimmed === currentTrimmed) {
      return undefined;
    }
    const timer = window.setTimeout(() => {
      setSearchParams(
        buildStudentsSearchParams({
          ...urlState,
          q: nextTrimmed,
          page: 1,
        })
      );
    }, 300);
    return () => window.clearTimeout(timer);
  }, [searchInput, urlState, setSearchParams]);

  useEffect(() => {
    const controller = new AbortController();
    if (!hasLoadedOnce) {
      setIsLoading(true);
    } else {
      setIsUpdating(true);
    }
    setErrorMessage('');

    const offset = (urlState.page - 1) * urlState.limit;
    fetchStudents(
      {
        limit: urlState.limit,
        offset,
        q: urlState.q,
        batch: urlState.batch,
        branch: urlState.branch,
        company: urlState.company,
        multi_only: urlState.multi_only,
        sort: urlState.sort,
        dir: urlState.dir,
      },
      { signal: controller.signal }
    )
      .then((res) => {
        setData({
          items: Array.isArray(res?.items) ? res.items : [],
          total: Number.isFinite(res?.total) ? res.total : 0,
        });
        setHasLoadedOnce(true);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') {
          return;
        }
        setErrorMessage(err?.message || 'Unable to load student placement records.');
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
          setIsUpdating(false);
        }
      });

    return () => controller.abort();
  }, [urlState, hasLoadedOnce, reloadSeq]);

  const activeFilterCount =
    (urlState.batch ? 1 : 0) +
    (urlState.branch ? 1 : 0) +
    (urlState.company ? 1 : 0) +
    (urlState.multi_only ? 1 : 0);

  const hasAnySearchOrFilter = activeFilterCount > 0 || Boolean(urlState.q);

  const updateUrlState = useCallback(
    (patch) => {
      setSearchParams(buildStudentsSearchParams({ ...urlState, ...patch }));
    },
    [urlState, setSearchParams]
  );

  const handleClearFilters = useCallback(() => {
    setSearchInput('');
    setIsMobileFiltersOpen(false);
    setSearchParams(
      buildStudentsSearchParams({
        ...urlState,
        q: '',
        batch: '',
        branch: '',
        company: '',
        multi_only: false,
        page: 1,
      })
    );
  }, [urlState, setSearchParams]);

  const handleSortToggle = useCallback(
    (colKey) => {
      const col = SORT_COLUMNS.find((c) => c.key === colKey);
      const nextDir =
        urlState.sort === colKey
          ? urlState.dir === 'asc'
            ? 'desc'
            : 'asc'
          : col?.defaultDir || 'asc';
      updateUrlState({ sort: colKey, dir: nextDir, page: 1 });
    },
    [urlState, updateUrlState]
  );

  const describeActiveScope = () => {
    const parts = [];
    if (urlState.q) parts.push(`search "${urlState.q}"`);
    if (urlState.batch) parts.push(`batch ${urlState.batch}`);
    if (urlState.branch) parts.push(`branch ${urlState.branch}`);
    if (urlState.company) parts.push(`company ${urlState.company}`);
    if (urlState.multi_only) parts.push('multiple offers only');
    return parts.length > 0
      ? `No students match ${parts.join(', ')}. Use Clear filters to reset.`
      : 'No student placement records are available yet.';
  };

  return (
    <PublicLayout>
      <div className="pub-page-head">
        <div className="pub-page-head__row">
          <h1 className="pub-h1">Students</h1>
          <span className="pub-lead pub-num">{data.total} students</span>
        </div>
        <p className="pub-lead">
          Grouped student outcomes with latest representative offer and complete offer history links.
        </p>
      </div>

      <section className="pub-controls-bar" aria-label="Search and filter students">
        <div className="pub-search-row">
          <div className="pub-search-field">
            <label className="pub-label" htmlFor="students-search-input">
              Search
            </label>
            <input
              id="students-search-input"
              type="search"
              className="pub-input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Name, enrollment number, or company"
            />
          </div>

          <button
            type="button"
            className="pub-btn pub-filter-trigger"
            aria-expanded={isMobileFiltersOpen}
            aria-controls="students-filters-panel"
            onClick={() => setIsMobileFiltersOpen((prev) => !prev)}
          >
            {activeFilterCount > 0 ? `Filters (${activeFilterCount})` : 'Filters'}
          </button>
        </div>

        <div
          id="students-filters-panel"
          className={`pub-filters-panel ${isMobileFiltersOpen ? 'pub-filters-panel--open' : ''}`}
        >
          <div className="pub-filters-panel__head">
            <h2 className="pub-filters-panel__title">Filters</h2>
            <button
              type="button"
              className="pub-btn pub-btn--subtle pub-filters-actions__done"
              onClick={() => setIsMobileFiltersOpen(false)}
            >
              Done
            </button>
          </div>

          <div className="pub-filters-fields">
            <div className="pub-filter-item">
              <label className="pub-label" htmlFor="students-batch-filter">
                Batch
              </label>
              <select
                id="students-batch-filter"
                className="pub-select"
                value={urlState.batch}
                onChange={(e) => updateUrlState({ batch: e.target.value, page: 1 })}
              >
                <option value="">All batches</option>
                {meta.batches.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
            </div>

            <div className="pub-filter-item">
              <label className="pub-label" htmlFor="students-branch-filter">
                Branch
              </label>
              <select
                id="students-branch-filter"
                className="pub-select"
                value={urlState.branch}
                onChange={(e) => updateUrlState({ branch: e.target.value, page: 1 })}
              >
                <option value="">All branches</option>
                {meta.branches.map((br) => (
                  <option key={br} value={br}>
                    {br}
                  </option>
                ))}
              </select>
            </div>

            <div className="pub-filter-item">
              <label className="pub-label" htmlFor="students-company-filter">
                Company
              </label>
              <select
                id="students-company-filter"
                className="pub-select"
                value={urlState.company}
                onChange={(e) => updateUrlState({ company: e.target.value, page: 1 })}
              >
                <option value="">All companies</option>
                {meta.companies.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div className="pub-filter-item pub-filter-item--checkbox">
              <label className="pub-checkbox-field" htmlFor="students-multi-only">
                <input
                  id="students-multi-only"
                  type="checkbox"
                  checked={urlState.multi_only}
                  onChange={(e) => updateUrlState({ multi_only: e.target.checked, page: 1 })}
                />
                <span>Multiple offers only</span>
              </label>
            </div>
          </div>

          {hasAnySearchOrFilter ? (
            <div className="pub-filters-actions">
              <button
                type="button"
                className="pub-btn pub-btn--subtle"
                onClick={handleClearFilters}
              >
                Clear filters
              </button>
            </div>
          ) : null}
        </div>
      </section>

      <div className="pub-mobile-sort">
        <div className="pub-mobile-sort__field">
          <label className="pub-label" htmlFor="students-mobile-sort">
            Sort by
          </label>
          <select
            id="students-mobile-sort"
            className="pub-select"
            value={urlState.sort}
            onChange={(e) => updateUrlState({ sort: e.target.value, page: 1 })}
          >
            {STUDENT_SORT_FIELDS.map((field) => (
              <option key={field} value={field}>
                {SORT_LABELS[field]}
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          className="pub-btn"
          aria-label={`Sort direction ${urlState.dir === 'asc' ? 'ascending' : 'descending'}`}
          onClick={() =>
            updateUrlState({ dir: urlState.dir === 'asc' ? 'desc' : 'asc', page: 1 })
          }
        >
          {urlState.dir === 'asc' ? 'Asc ↑' : 'Desc ↓'}
        </button>
      </div>

      <div className="pub-status-row" role="status" aria-live="polite">
        <span>
          {isLoading ? 'Loading students…' : isUpdating ? 'Updating results…' : ''}
        </span>
      </div>

      {errorMessage ? (
        <div className="pub-alert pub-alert--error" role="alert">
          <span>{errorMessage}</span>
          <button
            type="button"
            className="pub-btn"
            onClick={() => setReloadSeq((n) => n + 1)}
          >
            Retry
          </button>
        </div>
      ) : null}

      <div className="pub-list-region">
        {!isLoading && data.items.length === 0 ? (
          <div className="pub-empty">
            <p className="pub-empty__text">{describeActiveScope()}</p>
            {hasAnySearchOrFilter ? (
              <button type="button" className="pub-btn" onClick={handleClearFilters}>
                Clear filters
              </button>
            ) : null}
          </div>
        ) : data.items.length > 0 ? (
          <>
            <div className="pub-card-list">
              {data.items.map((row) => {
                const detailUrl = buildStudentDetailUrl(row.student_key, searchParams);
                const roleText = cleanDisplayValue(row.role);
                const compText = cleanDisplayValue(row.compensation_raw);
                const branchText = cleanDisplayValue(row.branch);
                const batchText = cleanDisplayValue(row.batch);
                const dateText = formatDateDdMmYyyy(row.post_date);
                return (
                  <article className="pub-data-card" key={row.student_key}>
                    <div className="pub-data-card__line1">
                      <Link className="pub-inline-link" to={detailUrl}>
                        {row.name}
                      </Link>
                      {row.total_offers > 1 ? (
                        <span
                          className="pub-offer-badge"
                          aria-label={`${row.total_offers} offers`}
                        >
                          {row.total_offers} offers
                        </span>
                      ) : null}
                    </div>

                    <div className="pub-data-card__line2">
                      <span>{row.company}</span>
                      <span className="pub-muted">·</span>
                      <span>{roleText ?? <span className="pub-muted">—</span>}</span>
                      {compText ? (
                        <>
                          <span className="pub-muted">·</span>
                          <span>{compText}</span>
                        </>
                      ) : null}
                    </div>

                    <div className="pub-data-card__line3">
                      <span>{branchText ?? '—'}</span>
                      <span>·</span>
                      <span>{batchText ?? '—'}</span>
                      <span>·</span>
                      <span className="pub-mono">{dateText ?? '—'}</span>
                    </div>
                  </article>
                );
              })}
            </div>

            <div className="pub-table-wrap">
              <table className="pub-table">
                <thead>
                  <tr>
                    <SortHeaderButton
                      columnKey="name"
                      label="Student name"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <th scope="col">Enrollment</th>
                    <th scope="col">Branch</th>
                    <th scope="col">Batch</th>
                    <SortHeaderButton
                      columnKey="company"
                      label="Company"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <th scope="col">Role</th>
                    <th scope="col">Compensation</th>
                    <SortHeaderButton
                      columnKey="post_date"
                      label="Post date"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <SortHeaderButton
                      columnKey="offer_count"
                      label="Offer count"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => {
                    const detailUrl = buildStudentDetailUrl(row.student_key, searchParams);
                    const enrText = cleanDisplayValue(row.enrollment_no);
                    const branchText = cleanDisplayValue(row.branch);
                    const batchText = cleanDisplayValue(row.batch);
                    const roleText = cleanDisplayValue(row.role);
                    const compText = cleanDisplayValue(row.compensation_raw);
                    const dateText = formatDateDdMmYyyy(row.post_date);
                    return (
                      <tr key={row.student_key}>
                        <td>
                          <div className="pub-name-cell">
                            <Link className="pub-inline-link" to={detailUrl}>
                              {row.name}
                            </Link>
                            {row.total_offers > 1 ? (
                              <span
                                className="pub-offer-badge"
                                aria-label={`${row.total_offers} offers`}
                              >
                                {row.total_offers} offers
                              </span>
                            ) : null}
                          </div>
                        </td>
                        <td className="pub-mono">
                          {enrText ?? <span className="pub-muted">—</span>}
                        </td>
                        <td>{branchText ?? <span className="pub-muted">—</span>}</td>
                        <td>{batchText ?? <span className="pub-muted">—</span>}</td>
                        <td>{row.company}</td>
                        <td>{roleText ?? <span className="pub-muted">—</span>}</td>
                        <td>{compText ?? <span className="pub-muted">—</span>}</td>
                        <td className="pub-mono">
                          {dateText ?? <span className="pub-muted">—</span>}
                        </td>
                        <td className="pub-num">{row.total_offers}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>

      <PaginationControls
        total={data.total}
        page={urlState.page}
        limit={urlState.limit}
        itemCount={data.items.length}
        isBusy={isLoading || isUpdating}
        onPageChange={(nextPage) => updateUrlState({ page: nextPage })}
        onLimitChange={(nextLimit) => updateUrlState({ limit: nextLimit, page: 1 })}
        limitSelectId="students-page-limit"
      />
    </PublicLayout>
  );
}
