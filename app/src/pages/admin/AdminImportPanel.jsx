import { useState } from 'react';
import { ApiError } from '../../services/apiClient.js';
import { importWorkbook } from '../../services/adminService.js';

function formatCompCell(row) {
  if (!row.compensation_raw) {
    return '—';
  }
  const hasRange = row.comp_min_lpa !== null && row.comp_max_lpa !== null;
  if (!hasRange) {
    return `${row.compensation_raw} (${row.comp_period || 'unknown'})`;
  }
  const bounds =
    row.comp_min_lpa === row.comp_max_lpa
      ? `${row.comp_min_lpa} LPA`
      : `${row.comp_min_lpa}–${row.comp_max_lpa} LPA`;
  return `${row.compensation_raw} · ${bounds} (${row.comp_period})`;
}

/**
 * Excel workbook import workflow with dry-run preview, duplicate handling,
 * structured header/row validation display, confirmation prompt, and re-dry-run.
 */
export default function AdminImportPanel({ token, onUnauthorized }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [duplicatesMode, setDuplicatesMode] = useState('skip');
  const [dryRunResult, setDryRunResult] = useState(null);
  const [previewContext, setPreviewContext] = useState(null);
  const [commitResult, setCommitResult] = useState(null);
  const [headerMismatch, setHeaderMismatch] = useState(null);
  const [blockedValidation, setBlockedValidation] = useState(null);
  const [fatalError, setFatalError] = useState('');
  const [postCommitWarning, setPostCommitWarning] = useState('');
  const [isConfirmOpen, setIsConfirmOpen] = useState(false);
  const [isDryRunning, setIsDryRunning] = useState(false);
  const [isImporting, setIsImporting] = useState(false);

  const isBusy = isDryRunning || isImporting;

  const hasMatchingDryRun = Boolean(
    selectedFile &&
      dryRunResult &&
      previewContext &&
      previewContext.file === selectedFile &&
      previewContext.duplicates === duplicatesMode
  );

  const isImportEnabled =
    hasMatchingDryRun && (dryRunResult.invalid_rows ?? 0) === 0 && !isBusy;

  function invalidatePreview({ clearCommit = true } = {}) {
    setDryRunResult(null);
    setPreviewContext(null);
    setHeaderMismatch(null);
    setBlockedValidation(null);
    setFatalError('');
    setPostCommitWarning('');
    setIsConfirmOpen(false);
    if (clearCommit) {
      setCommitResult(null);
    }
  }

  function handleFileChange(event) {
    const file = event.target.files?.[0] || null;
    setSelectedFile(file);
    invalidatePreview();
  }

  function handleDuplicatesChange(event) {
    setDuplicatesMode(event.target.value);
    invalidatePreview();
  }

  function handleImportApiError(err, fallbackText) {
    if (err instanceof ApiError && err.status === 401) {
      onUnauthorized();
      return;
    }

    const payload = err instanceof ApiError ? err.data : null;
    if (
      err instanceof ApiError &&
      err.status === 422 &&
      payload &&
      Array.isArray(payload.expected_headers) &&
      Array.isArray(payload.actual_headers)
    ) {
      setHeaderMismatch({
        detail: payload.detail || err.message,
        expected_headers: payload.expected_headers,
        actual_headers: payload.actual_headers,
      });
      return;
    }

    if (
      err instanceof ApiError &&
      err.status === 422 &&
      payload &&
      Array.isArray(payload.errors)
    ) {
      setBlockedValidation({
        detail: payload.detail || err.message,
        ...payload,
      });
      return;
    }

    setFatalError(err?.message || fallbackText);
  }

  async function handleDryRun() {
    if (!selectedFile) {
      setFatalError('Choose an .xlsx workbook before running a dry run.');
      return;
    }

    invalidatePreview();
    setIsDryRunning(true);

    try {
      const response = await importWorkbook(selectedFile, {
        dryRun: true,
        duplicates: duplicatesMode,
        token,
      });
      setDryRunResult(response);
      setPreviewContext({ file: selectedFile, duplicates: duplicatesMode });
    } catch (err) {
      handleImportApiError(err, 'Dry run failed.');
    } finally {
      setIsDryRunning(false);
    }
  }

  function handleRequestImport() {
    if (!isImportEnabled) {
      return;
    }
    setIsConfirmOpen(true);
  }

  async function handleConfirmImport() {
    if (!selectedFile || !hasMatchingDryRun) {
      return;
    }

    setIsImporting(true);
    setHeaderMismatch(null);
    setBlockedValidation(null);
    setFatalError('');
    setPostCommitWarning('');

    let committed = null;
    try {
      committed = await importWorkbook(selectedFile, {
        dryRun: false,
        duplicates: duplicatesMode,
        token,
      });
      setCommitResult(committed);
      setIsConfirmOpen(false);
    } catch (err) {
      setIsConfirmOpen(false);
      handleImportApiError(err, 'Import failed.');
      setIsImporting(false);
      return;
    }

    try {
      const refreshedDryRun = await importWorkbook(selectedFile, {
        dryRun: true,
        duplicates: duplicatesMode,
        token,
      });
      setDryRunResult(refreshedDryRun);
      setPreviewContext({ file: selectedFile, duplicates: duplicatesMode });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      setDryRunResult(null);
      setPreviewContext(null);
      setPostCommitWarning(
        err?.message || 'Import completed, but automatic duplicate verification dry run failed.'
      );
    } finally {
      setIsImporting(false);
    }
  }

  const activeReport = dryRunResult || blockedValidation;

  const summaryItems = dryRunResult
    ? [
        { key: 'total_rows', label: 'Total rows', value: dryRunResult.total_rows, tone: '' },
        { key: 'valid_rows', label: 'Valid rows', value: dryRunResult.valid_rows, tone: '' },
        {
          key: 'invalid_rows',
          label: 'Invalid rows',
          value: dryRunResult.invalid_rows,
          tone: dryRunResult.invalid_rows > 0 ? 'error' : '',
        },
        {
          key: 'duplicate_rows',
          label: 'Duplicate rows',
          value: dryRunResult.duplicate_rows,
          tone: dryRunResult.duplicate_rows > 0 ? 'warning' : '',
        },
        {
          key: 'insertable_rows',
          label: 'Insertable rows',
          value: dryRunResult.insertable_rows,
          tone: dryRunResult.insertable_rows > 0 ? 'success' : '',
        },
        {
          key: 'date_approximated_rows',
          label: 'Approximated dates',
          value: dryRunResult.date_approximated_rows,
          tone: '',
        },
        {
          key: 'unparsed_compensation_rows',
          label: 'Unparsed compensation',
          value: dryRunResult.unparsed_compensation_rows,
          tone: dryRunResult.unparsed_compensation_rows > 0 ? 'warning' : '',
        },
        {
          key: 'total_errors',
          label: 'Total errors',
          value: dryRunResult.total_errors,
          tone: dryRunResult.total_errors > 0 ? 'error' : '',
        },
      ]
    : [];

  return (
    <section className="admin-panel" aria-labelledby="import-panel-title">
      <div className="admin-panel__header">
        <div>
          <h2 id="import-panel-title" className="admin-section-title">
            Excel Placement Import
          </h2>
          <p className="admin-hint">
            Upload the 10-column placement export (.xlsx) and complete a dry run before importing.
          </p>
        </div>
      </div>

      <div className="import-controls">
        <div className="admin-field">
          <label className="admin-label" htmlFor="import-file-input">
            Placement Workbook (.xlsx)
          </label>
          <input
            id="import-file-input"
            type="file"
            accept=".xlsx"
            className="admin-file-input"
            onChange={handleFileChange}
            disabled={isBusy}
          />
        </div>

        <div className="admin-field">
          <label className="admin-label" htmlFor="import-duplicates-select">
            Duplicate Handling
          </label>
          <select
            id="import-duplicates-select"
            className="admin-select"
            value={duplicatesMode}
            onChange={handleDuplicatesChange}
            disabled={isBusy}
          >
            <option value="skip">Skip duplicates</option>
            <option value="include">Include duplicates</option>
          </select>
        </div>

        <div className="admin-actions">
          <button
            type="button"
            className="admin-btn"
            onClick={handleDryRun}
            disabled={!selectedFile || isBusy}
          >
            {isDryRunning ? 'Checking…' : 'Dry run'}
          </button>
          <button
            type="button"
            className="admin-btn admin-btn--primary"
            onClick={handleRequestImport}
            disabled={!isImportEnabled}
          >
            {isImporting ? 'Importing…' : 'Import'}
          </button>
        </div>
      </div>

      {isConfirmOpen && dryRunResult ? (
        <div
          className="import-confirm-box"
          role="dialog"
          aria-modal="false"
          aria-labelledby="import-confirm-text"
        >
          <p id="import-confirm-text" className="import-confirm-box__text">
            Confirm import of {dryRunResult.insertable_rows} placement records?
          </p>
          <div className="admin-actions">
            <button
              type="button"
              className="admin-btn"
              onClick={() => setIsConfirmOpen(false)}
              disabled={isImporting}
            >
              Cancel
            </button>
            <button
              type="button"
              className="admin-btn admin-btn--primary"
              onClick={handleConfirmImport}
              disabled={isImporting}
            >
              {isImporting ? 'Importing…' : 'Confirm import'}
            </button>
          </div>
        </div>
      ) : null}

      <div className="import-live-region" aria-live="polite">
        {fatalError ? (
          <div className="admin-alert admin-alert--error" role="alert">
            {fatalError}
          </div>
        ) : null}

        {commitResult ? (
          <div className="admin-alert admin-alert--success" role="status">
            <strong>Import completed:</strong> inserted_rows = {commitResult.inserted_rows},
            skipped_duplicate_rows = {commitResult.skipped_duplicate_rows}.
            {commitResult.message ? ` ${commitResult.message}` : ''}
          </div>
        ) : null}

        {postCommitWarning ? (
          <div className="admin-alert admin-alert--warning" role="alert">
            {postCommitWarning}
          </div>
        ) : null}

        {headerMismatch ? (
          <div className="admin-alert admin-alert--error" role="alert">
            <strong>Header validation failed:</strong> {headerMismatch.detail}
            <div className="header-compare-grid">
              <div className="header-compare-card">
                <h3 className="header-compare-card__title">Expected headers</h3>
                <ol className="header-compare-list">
                  {headerMismatch.expected_headers.map((hdr, idx) => (
                    <li key={`exp-${idx}`}>{hdr}</li>
                  ))}
                </ol>
              </div>
              <div className="header-compare-card">
                <h3 className="header-compare-card__title">Actual headers found</h3>
                <ol className="header-compare-list">
                  {headerMismatch.actual_headers.map((hdr, idx) => (
                    <li key={`act-${idx}`}>{hdr || '(blank)'}</li>
                  ))}
                </ol>
              </div>
            </div>
          </div>
        ) : null}

        {blockedValidation ? (
          <div className="admin-alert admin-alert--error" role="alert">
            <strong>Import blocked:</strong> {blockedValidation.detail} (invalid_rows:{' '}
            {blockedValidation.invalid_rows ?? 0}, total_errors:{' '}
            {blockedValidation.total_errors ?? blockedValidation.errors.length})
          </div>
        ) : null}

        {dryRunResult ? (
          <>
            <div className="import-subsection">
              <h3 className="import-subsection__title">Dry-Run Summary</h3>
              {dryRunResult.invalid_rows > 0 ? (
                <p className="admin-alert admin-alert--error" role="status">
                  Import disabled because {dryRunResult.invalid_rows} row(s) contain validation
                  errors.
                </p>
              ) : null}
              <div className="import-summary-grid">
                {summaryItems.map((item) => (
                  <div
                    key={item.key}
                    className={`import-stat ${item.tone ? `import-stat--${item.tone}` : ''}`}
                  >
                    <span className="import-stat__label">{item.label}</span>
                    <span className="import-stat__value">{item.value}</span>
                  </div>
                ))}
              </div>
            </div>
          </>
        ) : null}

        {activeReport?.errors?.length > 0 ? (
          <div className="import-subsection">
            <h3 className="import-subsection__title">
              Validation Errors ({activeReport.errors.length})
            </h3>
            <div className="admin-table-wrap admin-table-wrap--compact">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th scope="col">Excel row</th>
                    <th scope="col">Field</th>
                    <th scope="col">Error message</th>
                    <th scope="col">Source value</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.errors.map((issue, idx) => (
                    <tr key={`err-${issue.row}-${issue.column}-${idx}`}>
                      <td>{issue.row}</td>
                      <td>{issue.column}</td>
                      <td>{issue.message}</td>
                      <td className="admin-mono">{issue.value || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}

        {activeReport?.warnings?.length > 0 ? (
          <div className="import-subsection">
            <h3 className="import-subsection__title">
              Warnings ({activeReport.warnings.length})
            </h3>
            <div className="admin-table-wrap admin-table-wrap--compact">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th scope="col">Excel row</th>
                    <th scope="col">Field</th>
                    <th scope="col">Warning reason</th>
                    <th scope="col">Source value</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.warnings.map((warn, idx) => (
                    <tr key={`warn-${warn.row}-${warn.column}-${idx}`}>
                      <td>{warn.row}</td>
                      <td>{warn.column}</td>
                      <td>{warn.message}</td>
                      <td className="admin-mono">{warn.value || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}

        {activeReport?.duplicates?.length > 0 ? (
          <div className="import-subsection">
            <h3 className="import-subsection__title">
              Duplicates Detected ({activeReport.duplicates.length})
            </h3>
            <div className="admin-table-wrap admin-table-wrap--compact">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th scope="col">Excel row</th>
                    <th scope="col">Existing placement ID</th>
                    <th scope="col">Student key</th>
                    <th scope="col">Company</th>
                    <th scope="col">Role</th>
                    <th scope="col">Post date</th>
                    <th scope="col">Origin</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.duplicates.map((dup, idx) => (
                    <tr key={`dup-${dup.row}-${dup.student_key}-${idx}`}>
                      <td>{dup.row}</td>
                      <td>{dup.existing_id ?? '—'}</td>
                      <td className="admin-mono">{dup.student_key}</td>
                      <td>{dup.company}</td>
                      <td>{dup.role || '—'}</td>
                      <td>{dup.post_date || '—'}</td>
                      <td>{dup.in_file ? 'Duplicate in file' : 'Existing database row'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}

        {activeReport?.preview ? (
          <div className="import-subsection">
            <h3 className="import-subsection__title">
              Preview Records ({activeReport.preview.length})
            </h3>
            <div className="admin-table-wrap admin-table-wrap--compact">
              <table className="admin-table">
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col">Student key</th>
                    <th scope="col">Name</th>
                    <th scope="col">Enrollment</th>
                    <th scope="col">Branch</th>
                    <th scope="col">Batch</th>
                    <th scope="col">Company</th>
                    <th scope="col">Role</th>
                    <th scope="col">Compensation</th>
                    <th scope="col">Post date</th>
                    <th scope="col">Needs check</th>
                  </tr>
                </thead>
                <tbody>
                  {activeReport.preview.length === 0 ? (
                    <tr>
                      <td className="admin-table__state-cell" colSpan={11}>
                        No insertable records in preview.
                      </td>
                    </tr>
                  ) : (
                    activeReport.preview.map((row, idx) => (
                      <tr key={`prev-${row.student_key}-${row.company}-${idx}`}>
                        <td>{idx + 1}</td>
                        <td className="admin-mono">{row.student_key}</td>
                        <td>{row.name}</td>
                        <td className="admin-mono">{row.enrollment_no || '—'}</td>
                        <td>{row.branch || '—'}</td>
                        <td>{row.batch || '—'}</td>
                        <td>{row.company}</td>
                        <td>{row.role || '—'}</td>
                        <td>{formatCompCell(row)}</td>
                        <td>{row.post_date || '—'}</td>
                        <td>
                          <span
                            className={`admin-badge ${
                              row.needs_check ? 'admin-badge--warning' : 'admin-badge--success'
                            }`}
                          >
                            {row.needs_check ? 'Needs check' : 'Clear'}
                          </span>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        ) : null}
      </div>
    </section>
  );
}
