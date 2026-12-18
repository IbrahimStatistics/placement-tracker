import { useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import PublicLayout from '../components/PublicLayout.jsx';
import { ApiError } from '../services/apiClient.js';
import { fetchStudentDetail } from '../services/placementService.js';
import { cleanDisplayValue, formatDateDdMmYyyy } from '../utils/formatters.js';
import { extractStudentsReturnUrl } from '../utils/urlState.js';

function formatPeriodLabel(period) {
  if (period === 'annual' || period === 'monthly') {
    return period;
  }
  return null;
}

/**
 * Student Detail screen (`/student/:key`): profile summary and chronological offer history.
 * Important: React Router 6 `useParams()` already returns the decoded `:key`; do not decode again.
 */
export default function StudentDetailPage() {
  const { key } = useParams();
  const [searchParams] = useSearchParams();
  const backUrl = useMemo(() => extractStudentsReturnUrl(searchParams), [searchParams]);

  const [student, setStudent] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');
  const [reloadSeq, setReloadSeq] = useState(0);

  useEffect(() => {
    if (!key) {
      setIsLoading(false);
      setNotFound(true);
      return undefined;
    }

    const controller = new AbortController();
    setIsLoading(true);
    setNotFound(false);
    setErrorMessage('');

    fetchStudentDetail(key, { signal: controller.signal })
      .then((res) => {
        setStudent(res);
      })
      .catch((err) => {
        if (err?.name === 'AbortError') {
          return;
        }
        if (err instanceof ApiError && err.status === 404) {
          setNotFound(true);
          setStudent(null);
          return;
        }
        setErrorMessage(err?.message || 'Unable to load student placement history.');
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [key, reloadSeq]);

  return (
    <PublicLayout>
      <Link className="pub-back-link" to={backUrl}>
        ← Back to Students
      </Link>

      {isLoading ? (
        <div className="pub-status-row" role="status" aria-live="polite">
          <span>Loading student record…</span>
        </div>
      ) : notFound ? (
        <section className="pub-empty" aria-labelledby="student-not-found-title">
          <h1 id="student-not-found-title" className="pub-h1">
            Student not found
          </h1>
          <p className="pub-empty__text">
            No placement record matches the requested student identifier.
          </p>
          <Link className="pub-btn" to={backUrl}>
            Return to Students
          </Link>
        </section>
      ) : errorMessage ? (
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
      ) : student ? (
        <>
          <div className="pub-page-head">
            <h1 className="pub-h1">{student.name}</h1>
          </div>

          <section className="pub-profile-grid" aria-label="Student summary">
            <div className="pub-profile-field">
              <span className="pub-profile-field__label">Enrollment number</span>
              <span className="pub-profile-field__value pub-mono">
                {cleanDisplayValue(student.enrollment_no) ?? (
                  <span className="pub-muted">—</span>
                )}
              </span>
            </div>

            <div className="pub-profile-field">
              <span className="pub-profile-field__label">Branch</span>
              <span className="pub-profile-field__value">
                {cleanDisplayValue(student.branch) ?? <span className="pub-muted">—</span>}
              </span>
            </div>

            <div className="pub-profile-field">
              <span className="pub-profile-field__label">Batch</span>
              <span className="pub-profile-field__value">
                {cleanDisplayValue(student.batch) ?? <span className="pub-muted">—</span>}
              </span>
            </div>

            <div className="pub-profile-field">
              <span className="pub-profile-field__label">Total offers</span>
              <span className="pub-profile-field__value pub-num">{student.total_offers}</span>
            </div>
          </section>

          <section className="pub-section" aria-labelledby="offer-history-heading">
            <h2 id="offer-history-heading" className="pub-h2">
              Offer history
            </h2>

            {student.offers.length === 0 ? (
              <div className="pub-empty">
                <p className="pub-empty__text">No offers recorded for this student.</p>
              </div>
            ) : (
              <>
                <div className="pub-card-list">
                  {student.offers.map((offer) => {
                    const roleText = cleanDisplayValue(offer.role);
                    const compText = cleanDisplayValue(offer.compensation_raw);
                    const periodText = formatPeriodLabel(offer.comp_period);
                    const confText = cleanDisplayValue(offer.confidence);
                    const typeText = cleanDisplayValue(offer.offer_type);
                    const dateText = formatDateDdMmYyyy(offer.post_date);
                    return (
                      <article className="pub-data-card" key={offer.id}>
                        <div className="pub-data-card__line1">
                          <strong>{offer.company}</strong>
                          <span className="pub-mono pub-muted">{dateText ?? '—'}</span>
                        </div>
                        <div className="pub-data-card__line2">
                          <span>{roleText ?? <span className="pub-muted">—</span>}</span>
                          <span className="pub-muted">·</span>
                          <span>{compText ?? <span className="pub-muted">—</span>}</span>
                          {periodText ? (
                            <>
                              <span className="pub-muted">·</span>
                              <span className="pub-muted">{periodText}</span>
                            </>
                          ) : null}
                        </div>
                        <div className="pub-data-card__line3">
                          <span>Confidence: {confText ?? '—'}</span>
                          {typeText ? (
                            <>
                              <span>·</span>
                              <span>{typeText}</span>
                            </>
                          ) : null}
                        </div>
                      </article>
                    );
                  })}
                </div>

                <div className="pub-table-wrap">
                  <table className="pub-table">
                    <thead>
                      <tr>
                        <th scope="col">Company</th>
                        <th scope="col">Role</th>
                        <th scope="col">Compensation</th>
                        <th scope="col">Period</th>
                        <th scope="col">Confidence</th>
                        <th scope="col">Offer type</th>
                        <th scope="col">Post date</th>
                      </tr>
                    </thead>
                    <tbody>
                      {student.offers.map((offer) => {
                        const roleText = cleanDisplayValue(offer.role);
                        const compText = cleanDisplayValue(offer.compensation_raw);
                        const periodText = formatPeriodLabel(offer.comp_period);
                        const confText = cleanDisplayValue(offer.confidence);
                        const typeText = cleanDisplayValue(offer.offer_type);
                        const dateText = formatDateDdMmYyyy(offer.post_date);
                        return (
                          <tr key={offer.id}>
                            <td>{offer.company}</td>
                            <td>{roleText ?? <span className="pub-muted">—</span>}</td>
                            <td>{compText ?? <span className="pub-muted">—</span>}</td>
                            <td>{periodText ?? <span className="pub-muted">—</span>}</td>
                            <td>{confText ?? <span className="pub-muted">—</span>}</td>
                            <td>{typeText ?? <span className="pub-muted">—</span>}</td>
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
            )}
          </section>
        </>
      ) : null}
    </PublicLayout>
  );
}
