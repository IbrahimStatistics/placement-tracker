import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import PublicLayout from '../components/PublicLayout.jsx';
import PaginationControls from '../components/PaginationControls.jsx';
import { fetchCompanies, fetchMeta } from '../services/placementService.js';
import { formatDateDdMmYyyy } from '../utils/formatters.js';
import {
  buildCompaniesSearchParams,
  COMPANY_SORT_FIELDS,
  parseCompaniesParams,
} from '../utils/urlState.js';

const SORT_COLUMNS = [
  { key: 'company', label: 'Company', defaultDir: 'asc' },
  { key: 'offers_count', label: 'Offers', defaultDir: 'desc' },
  { key: 'students_count', label: 'Students', defaultDir: 'desc' },
  { key: 'latest_post_date', label: 'Latest date', defaultDir: 'desc' },
];

const SORT_LABELS = {
  offers_count: 'Offers',
  students_count: 'Students',
  latest_post_date: 'Latest date',
  company: 'Company',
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
 * Public Companies screen (`/companies`): server-side aggregated recruiting company directory.
 */
export default function CompaniesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlState = useMemo(() => parseCompaniesParams(searchParams), [searchParams]);

  const [searchInput, setSearchInput] = useState(urlState.q);
  const [isMobileFiltersOpen, setIsMobileFiltersOpen] = useState(false);

  const [batchesMeta, setBatchesMeta] = useState([]);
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
        setBatchesMeta(Array.isArray(res?.batches) ? res.batches : []);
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
        buildCompaniesSearchParams({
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
    fetchCompanies(
      {
        limit: urlState.limit,
        offset,
        q: urlState.q,
        batch: urlState.batch,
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
        setErrorMessage(err?.message || 'Unable to load recruiting company data.');
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
          setIsUpdating(false);
        }
      });

    return () => controller.abort();
  }, [urlState, hasLoadedOnce, reloadSeq]);

  const activeFilterCount = urlState.batch ? 1 : 0;
  const hasAnySearchOrFilter = activeFilterCount > 0 || Boolean(urlState.q);

  const updateUrlState = useCallback(
    (patch) => {
      setSearchParams(buildCompaniesSearchParams({ ...urlState, ...patch }));
    },
    [urlState, setSearchParams]
  );

  const handleClearFilters = useCallback(() => {
    setSearchInput('');
    setIsMobileFiltersOpen(false);
    setSearchParams(
      buildCompaniesSearchParams({
        ...urlState,
        q: '',
        batch: '',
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
          : col?.defaultDir || 'desc';
      updateUrlState({ sort: colKey, dir: nextDir, page: 1 });
    },
    [urlState, updateUrlState]
  );

  return (
    <PublicLayout>
      <div className="pub-page-head">
        <div className="pub-page-head__row">
          <h1 className="pub-h1">Companies</h1>
          <span className="pub-lead pub-num">{data.total} companies</span>
        </div>
        <p className="pub-lead">
          Recruiting activity grouped by company, with direct links to filtered student rosters.
        </p>
      </div>

      <section className="pub-controls-bar" aria-label="Search and filter companies">
        <div className="pub-search-row">
          <div className="pub-search-field">
            <label className="pub-label" htmlFor="companies-search-input">
              Search
            </label>
            <input
              id="companies-search-input"
              type="search"
              className="pub-input"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Company name"
            />
          </div>

          <button
            type="button"
            className="pub-btn pub-filter-trigger"
            aria-expanded={isMobileFiltersOpen}
            aria-controls="companies-filters-panel"
            onClick={() => setIsMobileFiltersOpen((prev) => !prev)}
          >
            {activeFilterCount > 0 ? `Filters (${activeFilterCount})` : 'Filters'}
          </button>
        </div>

        <div
          id="companies-filters-panel"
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
              <label className="pub-label" htmlFor="companies-batch-filter">
                Batch
              </label>
              <select
                id="companies-batch-filter"
                className="pub-select"
                value={urlState.batch}
                onChange={(e) => updateUrlState({ batch: e.target.value, page: 1 })}
              >
                <option value="">All batches</option>
                {batchesMeta.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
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
          <label className="pub-label" htmlFor="companies-mobile-sort">
            Sort by
          </label>
          <select
            id="companies-mobile-sort"
            className="pub-select"
            value={urlState.sort}
            onChange={(e) => updateUrlState({ sort: e.target.value, page: 1 })}
          >
            {COMPANY_SORT_FIELDS.map((field) => (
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
          {isLoading ? 'Loading companies…' : isUpdating ? 'Updating companies…' : ''}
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
            <p className="pub-empty__text">
              {hasAnySearchOrFilter
                ? 'No companies match the active search or batch filter. Use Clear filters to reset.'
                : 'No recruiting companies recorded yet.'}
            </p>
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
                const companyUrl = `/students?company=${encodeURIComponent(row.company)}`;
                const dateText = formatDateDdMmYyyy(row.latest_post_date);
                return (
                  <article className="pub-data-card" key={row.company}>
                    <div className="pub-data-card__line1">
                      <Link className="pub-inline-link" to={companyUrl}>
                        {row.company}
                      </Link>
                      <span className="pub-mono pub-muted">{dateText ?? '—'}</span>
                    </div>

                    <div className="pub-card-stats">
                      <span className="pub-num">Offers: {row.offers_count}</span>
                      <span className="pub-num">Students: {row.students_count}</span>
                      <span className="pub-num">Roles: {row.roles_count}</span>
                    </div>

                    <div className="pub-chips">
                      {row.batches.length === 0 ? (
                        <span className="pub-muted">—</span>
                      ) : (
                        row.batches.map((b) => (
                          <Link
                            key={`${row.company}-${b}`}
                            className="pub-chip-link"
                            to={`/students?batch=${encodeURIComponent(b)}`}
                          >
                            {b}
                          </Link>
                        ))
                      )}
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
                      columnKey="company"
                      label="Company"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <SortHeaderButton
                      columnKey="offers_count"
                      label="Offers"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <SortHeaderButton
                      columnKey="students_count"
                      label="Students"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                    <th scope="col">Roles</th>
                    <th scope="col">Batches</th>
                    <SortHeaderButton
                      columnKey="latest_post_date"
                      label="Latest post date"
                      activeSort={urlState.sort}
                      activeDir={urlState.dir}
                      onToggle={handleSortToggle}
                    />
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((row) => {
                    const companyUrl = `/students?company=${encodeURIComponent(row.company)}`;
                    const dateText = formatDateDdMmYyyy(row.latest_post_date);
                    return (
                      <tr key={row.company}>
                        <td>
                          <Link className="pub-inline-link" to={companyUrl}>
                            {row.company}
                          </Link>
                        </td>
                        <td className="pub-num">{row.offers_count}</td>
                        <td className="pub-num">{row.students_count}</td>
                        <td className="pub-num">{row.roles_count}</td>
                        <td>
                          {row.batches.length === 0 ? (
                            <span className="pub-muted">—</span>
                          ) : (
                            <div className="pub-chips">
                              {row.batches.map((b) => (
                                <Link
                                  key={`${row.company}-${b}`}
                                  className="pub-chip-link"
                                  to={`/students?batch=${encodeURIComponent(b)}`}
                                >
                                  {b}
                                </Link>
                              ))}
                            </div>
                          )}
                        </td>
                        <td className="pub-mono">
                          {dateText ?? <span className="pub-muted">—</span>}
                        </td>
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
        limitSelectId="companies-page-limit"
      />
    </PublicLayout>
  );
}
