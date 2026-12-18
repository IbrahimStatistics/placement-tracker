import { VALID_PAGE_SIZES } from '../utils/urlState.js';

/**
 * Accessible server-side pagination footer shared across Students and Companies.
 */
export default function PaginationControls({
  total,
  page,
  limit,
  itemCount,
  isBusy = false,
  onPageChange,
  onLimitChange,
  limitSelectId = 'page-limit-select',
}) {
  const offset = (page - 1) * limit;
  const start = total === 0 || itemCount === 0 ? 0 : offset + 1;
  const end = total === 0 ? 0 : Math.min(offset + itemCount, total);
  const canPrev = page > 1 && !isBusy;
  const canNext = offset + limit < total && !isBusy;

  return (
    <nav className="pub-pagination" aria-label="Pagination">
      <div className="pub-pagination__summary">
        Showing {start}–{end} of {total}
      </div>

      <div className="pub-pagination__controls">
        <div className="pub-pagination__limit">
          <label className="pub-label" htmlFor={limitSelectId}>
            Per page
          </label>
          <select
            id={limitSelectId}
            className="pub-select"
            value={limit}
            onChange={(event) => onLimitChange(Number(event.target.value))}
          >
            {VALID_PAGE_SIZES.map((size) => (
              <option key={size} value={size}>
                {size}
              </option>
            ))}
          </select>
        </div>

        <div className="pub-pagination__buttons">
          <button
            type="button"
            className="pub-btn"
            onClick={() => onPageChange(Math.max(1, page - 1))}
            disabled={!canPrev}
          >
            Previous
          </button>
          <button
            type="button"
            className="pub-btn"
            onClick={() => onPageChange(page + 1)}
            disabled={!canNext}
          >
            Next
          </button>
        </div>
      </div>
    </nav>
  );
}
