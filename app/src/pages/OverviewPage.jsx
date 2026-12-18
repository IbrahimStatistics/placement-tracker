import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import PublicLayout from '../components/PublicLayout.jsx';
import { fetchBatches, fetchMeta, fetchStats } from '../services/placementService.js';
import {
  cleanDisplayValue,
  formatDateDdMmYyyy,
  formatPackageLpa,
} from '../utils/formatters.js';
import {
  buildOverviewSearchParams,
  parseOverviewParams,
} from '../utils/urlState.js';

function UnavailableShareDash({ reason, id }) {
  return (
    <span className="pub-share-wrap">
      <button
        type="button"
        className="pub-share-trigger"
        aria-label={`Placement share unavailable: ${reason}`}
        aria-describedby={id}
        title={reason}
      >
        —
      </button>
      <span id={id} role="tooltip" className="pub-share-tooltip">
        {reason}
      </span>
    </span>
  );
}

/**
 * Public Overview screen (`/`): headline stats, offers by batch, package summary, and recent offers.
 */
export default function OverviewPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { batch, branch } = useMemo(
    () => parseOverviewParams(searchParams),
    [searchParams]
  );

  const [meta, setMeta] = useState({ batches: [], branches: [] });
  const [stats, setStats] = useState(null);
  const [batchesData, setBatchesData] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isUpdating, setIsUpdating] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [reloadSeq, setReloadSeq] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    fetchMeta({ signal: controller.signal })
      .then((res) => {
        setMeta({
          batches: Array.isArray(res?.batches) ? res.batches : [],
          branches: Array.isArray(res?.branches) ? res.branches : [],
        });
      })
      .catch(() => {
        // Primary data fetches handle visible API error states cleanly.
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    if (stats === null) {
      setIsLoading(true);
    } else {
      setIsUpdating(true);
    }
    setErrorMessage('');

    Promise.all([
      fetchStats({ batch, branch }, { signal: controller.signal }),
      fetchBatches({ branch }, { signal: controller.signal }),
    ])
      .then(([statsRes, batchesRes]) => {
        setStats(statsRes);
        setBatchesData(Array.isArray(batchesRes?.items) ? batchesRes.items : []);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') {
          return;
        }
        setErrorMessage(err?.message || 'Unable to load overview statistics.');
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
          setIsUpdating(false);
        }
      });

    return () => controller.abort();
  }, [batch, branch, reloadSeq]);

  const handleFilterChange = useCallback(
    (nextBatch, nextBranch) => {
      setSearchParams(buildOverviewSearchParams({ batch: nextBatch, branch: nextBranch }));
    },
    [setSearchParams]
  );

  const displayedBatches = useMemo(() => {
    if (!batch) {
      return batchesData;
    }
    return batchesData.filter((row) => row.batch === batch);
  }, [batchesData, batch]);

  const unavailableReason = branch
    ? 'Branch-specific roster size not configured'
    : 'Roster size not configured';

  const hasActiveFilters = Boolean(batch || branch);

  return (
    <PublicLayout>
      <div className="pub-page-head">
        <div className="pub-page-head__row">
          <h1 className="pub-h1">Placement Overview</h1>
        </div>
        <p className="pub-lead">
          Verified offer activity, grouped student outcomes, and batch breakdowns.
        </p>
      </div>

      <section className="pub-overview-filters" aria-label="Overview filters">
        <div className="pub-filter-item">
          <label className="pub-label" htmlFor="overview-batch-filter">
            Batch
          </label>
          <select
            id="overview-batch-filter"
            className="pub-select"
            value={batch}
            onChange={(e) => handleFilterChange(e.target.value, branch)}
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
          <label className="pub-label" htmlFor="overview-branch-filter">
            Branch
          </label>
          <select
            id="overview-branch-filter"
            className="pub-select"
            value={branch}
            onChange={(e) => handleFilterChange(batch, e.target.value)}
          >
            <option value="">All branches</option>
            {meta.branches.map((br) => (
              <option key={br} value={br}>
                {br}
              </option>
            ))}
          </select>
        </div>

        {hasActiveFilters ? (
          <div>
            <button
              type="button"
              className="pub-btn pub-btn--subtle"
              onClick={() => handleFilterChange('', '')}
            >
              Clear filters
            </button>
          </div>
        ) : null}
      </section>

      <div className="pub-status-row" role="status" aria-live="polite">
        <span>
          {isLoading ? 'Loading placement overview…' : isUpdating ? 'Updating figures…' : ''}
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

      {stats ? (
        <>
          <section className="pub-section" aria-labelledby="headline-stats-heading">
            <h2 id="headline-stats-heading" className="pub-h2">
              Summary
            </h2>
            <div className="pub-headline-grid">
              <div className="pub-headline-cell">
                <span className="pub-headline-cell__label">Total offers</span>
                <span className="pub-headline-cell__value">{stats.total_offers}</span>
              </div>
              <div className="pub-headline-cell">
                <span className="pub-headline-cell__label">Students placed</span>
                <span className="pub-headline-cell__value">{stats.total_placed_students}</span>
              </div>
              <div className="pub-headline-cell">
                <span className="pub-headline-cell__label">Companies</span>
                <span className="pub-headline-cell__value">{stats.total_companies}</span>
              </div>
            </div>
          </section>

          <section className="pub-section" aria-labelledby="offers-by-batch-heading">
            <h2 id="offers-by-batch-heading" className="pub-h2">
              Offers by batch
            </h2>

            {displayedBatches.length === 0 ? (
              <div className="pub-empty">
                <p className="pub-empty__text">No batch records match the selected filters.</p>
              </div>
            ) : (
              <>
                <div className="pub-card-list">
                  {displayedBatches.map((row, idx) => (
                    <article className="pub-data-card" key={row.batch ?? `null-${idx}`}>
                      <div className="pub-data-card__line1">
                        <strong>
                          {row.batch ?? <span className="pub-muted">Batch unspecified</span>}
                        </strong>
                        <span className="pub-num">
                          {row.placement_share_available && row.placement_share_percentage !== null
                            ? `${row.placement_share_percentage}% placement share`
                            : (
                              <>
                                Placement share:{' '}
                                <UnavailableShareDash
                                  reason={unavailableReason}
                                  id={`card-share-tip-${idx}`}
                                />
                              </>
                            )}
                        </span>
                      </div>
                      <div className="pub-card-stats">
                        <span className="pub-num">Offers: {row.offers_count}</span>
                        <span className="pub-num">Students: {row.students_count}</span>
                      </div>
                    </article>
                  ))}
                </div>

                <div className="pub-table-wrap">
                  <table className="pub-table">
                    <thead>
                      <tr>
                        <th scope="col">Batch</th>
                        <th scope="col">Offer count</th>
                        <th scope="col">Student count</th>
                        <th scope="col">Placement share</th>
                      </tr>
                    </thead>
                    <tbody>
                      {displayedBatches.map((row, idx) => (
                        <tr key={row.batch ?? `null-row-${idx}`}>
                          <td>
                            {row.batch ?? <span className="pub-muted">Unspecified</span>}
                          </td>
                          <td className="pub-num">{row.offers_count}</td>
                          <td className="pub-num">{row.students_count}</td>
                          <td className="pub-num">
                            {row.placement_share_available &&
                            row.placement_share_percentage !== null ? (
                              `${row.placement_share_percentage}%`
                            ) : (
                              <UnavailableShareDash
                                reason={unavailableReason}
                                id={`tbl-share-tip-${idx}`}
                              />
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>

          <section className="pub-section" aria-labelledby="package-figures-heading">
            <h2 id="package-figures-heading" className="pub-h2">
              Package figures
            </h2>
            <div className="pub-pkg-panel">
              <p className="pub-lead">
                These figures cover verified annual packages only. Monthly stipends and records
                requiring verification are excluded.
              </p>

              {stats.verified_compensation_count === 0 ? (
                <p className="pub-lead">
                  No verified annual compensation records are available for the selected filters.
                </p>
              ) : (
                <div className="pub-pkg-grid">
                  <div className="pub-pkg-item">
                    <span className="pub-pkg-item__label">Average package</span>
                    <span className="pub-pkg-item__value">
                      {formatPackageLpa(stats.average_package)}
                    </span>
                  </div>
                  <div className="pub-pkg-item">
                    <span className="pub-pkg-item__label">Median package</span>
                    <span className="pub-pkg-item__value">
                      {formatPackageLpa(stats.median_package)}
                    </span>
                  </div>
                  <div className="pub-pkg-item">
                    <span className="pub-pkg-item__label">Highest package</span>
                    <span className="pub-pkg-item__value">
                      {formatPackageLpa(stats.highest_package)}
                    </span>
                  </div>
                </div>
              )}
            </div>
          </section>

          <section className="pub-section" aria-labelledby="recent-offers-heading">
            <div className="pub-section__header">
              <h2 id="recent-offers-heading" className="pub-h2">
                Recent offers
              </h2>
              <Link className="pub-inline-link" to="/students">
                Browse all students
              </Link>
            </div>

            {stats.recent_placements.length === 0 ? (
              <div className="pub-empty">
                <p className="pub-empty__text">No recent placement offers recorded for this view.</p>
              </div>
            ) : (
              <ul className="pub-recent-list">
                {stats.recent_placements.map((item) => {
                  const roleText = cleanDisplayValue(item.role);
                  const compText = cleanDisplayValue(item.compensation_raw);
                  const dateText = formatDateDdMmYyyy(item.post_date);
                  return (
                    <li className="pub-recent-item" key={item.id}>
                      <div>
                        <div className="pub-recent-item__top">
                          <Link
                            className="pub-inline-link"
                            to={`/student/${encodeURIComponent(item.student_key)}`}
                          >
                            {item.name}
                          </Link>
                        </div>
                        <div className="pub-recent-item__meta">
                          <span>{item.company}</span>
                          <span>{roleText ?? <span className="pub-muted">—</span>}</span>
                        </div>
                      </div>
                      <div className="pub-recent-item__meta">
                        <span>{compText ?? <span className="pub-muted">—</span>}</span>
                        <span className="pub-mono">
                          {dateText ?? <span className="pub-muted">—</span>}
                        </span>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      ) : null}
    </PublicLayout>
  );
}
