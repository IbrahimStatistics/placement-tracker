import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import AdminPage from '../pages/AdminPage.jsx';
import {
  ADMIN_TOKEN_STORAGE_KEY,
  clearAdminToken,
  getAdminToken,
} from '../services/adminService.js';

function LocationMirror() {
  const loc = useLocation();
  return <div data-testid="location-mirror">{`${loc.pathname}${loc.search}`}</div>;
}

function renderAdmin(initialEntry = '/admin') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <AdminPage />
      <LocationMirror />
    </MemoryRouter>
  );
}

function jsonResponse(payload, status = 200, headers = {}) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  });
}

function sampleRow(overrides = {}) {
  return {
    id: 101,
    student_key: 'enr:20220001001',
    enrollment_no: '20220001001',
    name: 'Aarav Sharma',
    branch: 'AI-DS',
    batch: '2022-26',
    company: 'Nimbus Cloud',
    role: 'Software Engineer',
    compensation_raw: '6.5 LPA',
    comp_min_lpa: 6.5,
    comp_max_lpa: 6.5,
    comp_period: 'annual',
    confidence: 'High',
    compensation_source: 'TNP Email',
    offer_type: 'Full Time',
    post_date: '2026-03-01',
    needs_check: false,
    created_at: '2026-03-01T10:00:00Z',
    updated_at: '2026-03-02T12:00:00Z',
    ...overrides,
  };
}

function sampleDryRunResponse(overrides = {}) {
  return {
    dry_run: true,
    duplicates_mode: 'skip',
    message: 'Dry-run validation completed.',
    total_rows: 3,
    valid_rows: 3,
    invalid_rows: 0,
    duplicate_rows: 1,
    insertable_rows: 2,
    inserted_rows: 0,
    skipped_duplicate_rows: 1,
    date_approximated_rows: 1,
    unparsed_compensation_rows: 1,
    total_errors: 0,
    errors: [],
    warnings: [
      {
        row: 3,
        column: 'Expected Compensation',
        value: 'TBD',
        message: 'Could not parse compensation string; stored raw text only.',
      },
    ],
    duplicates: [
      {
        row: 4,
        student_key: 'enr:20220009999',
        company: 'Acme Robotics',
        role: 'Analyst',
        post_date: '2026-02-01',
        existing_id: 19,
        in_file: false,
      },
    ],
    preview: [
      sampleRow({
        id: null,
        student_key: 'name:meera nair',
        enrollment_no: null,
        name: 'Meera Nair',
        company: 'Vertex Analytics',
        role: 'Data Analyst',
        needs_check: true,
      }),
    ],
    by_batch: [{ batch: '2022-26', rows: 3 }],
    by_branch: [{ branch: 'AI-DS', rows: 3 }],
    ...overrides,
  };
}

describe('Admin authentication and workspace navigation', () => {
  beforeEach(() => {
    clearAdminToken();
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it('renders login form, submits credentials, and handles 401/429/503/success states', async () => {
    const user = userEvent.setup();
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse({ detail: 'Unauthorized' }, 401))
      .mockResolvedValueOnce(
        jsonResponse({ detail: 'Too many attempts' }, 429, { 'Retry-After': '240' })
      )
      .mockResolvedValueOnce(jsonResponse({ detail: 'Auth not configured' }, 503))
      .mockResolvedValueOnce(
        jsonResponse({ access_token: 'jwt-valid-token', token_type: 'bearer', expires_in: 3600 })
      );

    renderAdmin('/admin');

    const keyInput = screen.getByLabelText('Administrator Key');
    expect(keyInput).toHaveAttribute('type', 'password');
    const submitBtn = screen.getByRole('button', { name: 'Sign in' });

    await user.type(keyInput, 'wrong-key');
    await user.click(submitBtn);
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid administrator key.');
    expect(screen.queryByRole('tab', { name: 'Import' })).not.toBeInTheDocument();

    await user.clear(keyInput);
    await user.type(keyInput, 'wrong-again');
    await user.click(submitBtn);
    expect(await screen.findByRole('alert')).toHaveTextContent(/240 seconds/i);

    await user.click(submitBtn);
    expect(await screen.findByRole('alert')).toHaveTextContent(/not configured on the server/i);

    await user.clear(keyInput);
    await user.type(keyInput, 'correct-secret');
    await user.click(submitBtn);

    expect(await screen.findByRole('tab', { name: 'Import' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Placements' })).toBeInTheDocument();
    expect(window.sessionStorage.getItem(ADMIN_TOKEN_STORAGE_KEY)).toBe('jwt-valid-token');
    expect(getAdminToken()).toBe('jwt-valid-token');
    expect(fetchSpy).toHaveBeenCalledTimes(4);
  });

  it('survives refresh via sessionStorage, clears token on sign-out, and handles later 401 expiry', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'persisted-jwt');

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      if (String(url).includes('/api/meta')) {
        return Promise.resolve(jsonResponse({ batches: [], branches: [], companies: [], offer_types: [] }));
      }
      if (String(url).includes('/api/admin/placements')) {
        return Promise.resolve(jsonResponse({ detail: 'Unauthorized' }, 401));
      }
      return Promise.resolve(jsonResponse({}));
    });

    renderAdmin('/admin?view=placements');

    expect(await screen.findByRole('alert')).toHaveTextContent(/session expired/i);
    expect(screen.getByLabelText('Administrator Key')).toBeInTheDocument();
    expect(window.sessionStorage.getItem(ADMIN_TOKEN_STORAGE_KEY)).toBeNull();
    expect(getAdminToken()).toBeNull();

    // Restore valid session and test Sign out
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'fresh-jwt');
    renderAdmin('/admin?view=import');
    const signOutButtons = await screen.findAllByRole('button', { name: 'Sign out' });
    await user.click(signOutButtons[0]);
    expect(window.sessionStorage.getItem(ADMIN_TOKEN_STORAGE_KEY)).toBeNull();
    expect(getAdminToken()).toBeNull();
  });

  it('syncs Import/Placements tabs with URL query and handles invalid view fallback', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'tok-nav');

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      if (String(url).includes('/api/meta')) {
        return Promise.resolve(jsonResponse({ batches: ['2022-26'], branches: ['AI-DS'], companies: ['Nimbus Cloud'], offer_types: [] }));
      }
      if (String(url).includes('/api/admin/placements')) {
        return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 25, offset: 0 }));
      }
      return Promise.resolve(jsonResponse({}));
    });

    const first = renderAdmin('/admin?view=bogus');
    expect(screen.getByRole('tab', { name: 'Import' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('heading', { name: 'Excel Placement Import' })).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: 'Placements' }));
    expect(screen.getByTestId('location-mirror')).toHaveTextContent('/admin?view=placements');
    expect(await screen.findByRole('heading', { name: 'Placement Records' })).toBeInTheDocument();

    first.unmount();

    renderAdmin('/admin?view=placements');
    expect(await screen.findByRole('tab', { name: 'Placements' })).toHaveAttribute(
      'aria-selected',
      'true'
    );
    expect(screen.getByRole('heading', { name: 'Placement Records' })).toBeInTheDocument();
  });
});

describe('AdminImportPanel', () => {
  beforeEach(() => {
    clearAdminToken();
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'tok-import');
    vi.restoreAllMocks();
  });

  it('enforces dry-run gating, invalidation on file/duplicate change, confirmation count, commit, and re-dry-run', async () => {
    const user = userEvent.setup();
    const importRequests = [];
    let hasCommitted = false;

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (_url, init) => {
      const formData = init.body;
      const dryRunFlag = formData.get('dry_run');
      const duplicatesFlag = formData.get('duplicates');
      const uploadedFile = formData.get('file');
      importRequests.push({
        dryRun: dryRunFlag,
        duplicates: duplicatesFlag,
        filename: uploadedFile?.name,
      });

      if (dryRunFlag === 'false') {
        hasCommitted = true;
        return jsonResponse(
          sampleDryRunResponse({
            dry_run: false,
            duplicates_mode: duplicatesFlag,
            message: 'Imported 3 placement records.',
            inserted_rows: 3,
            skipped_duplicate_rows: 0,
          })
        );
      }

      if (hasCommitted) {
        return jsonResponse(
          sampleDryRunResponse({
            dry_run: true,
            duplicates_mode: duplicatesFlag,
            duplicate_rows: 3,
            insertable_rows: 0,
          })
        );
      }

      return jsonResponse(
        sampleDryRunResponse({
          dry_run: true,
          duplicates_mode: duplicatesFlag,
          duplicate_rows: duplicatesFlag === 'include' ? 0 : 1,
          insertable_rows: duplicatesFlag === 'include' ? 3 : 2,
        })
      );
    });

    renderAdmin('/admin?view=import');

    const importBtn = screen.getByRole('button', { name: 'Import' });
    const dryRunBtn = screen.getByRole('button', { name: 'Dry run' });
    expect(importBtn).toBeDisabled();
    expect(dryRunBtn).toBeDisabled();

    const file1 = new File(['xlsx-bytes-1'], 'placements.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    });
    const fileInput = screen.getByLabelText('Placement Workbook (.xlsx)');
    await user.upload(fileInput, file1);

    expect(dryRunBtn).toBeEnabled();
    expect(importBtn).toBeDisabled();

    await user.click(dryRunBtn);

    expect(await screen.findByText('Dry-Run Summary')).toBeInTheDocument();
    expect(screen.getByText('Warnings (1)')).toBeInTheDocument();
    expect(screen.getByText('Duplicates Detected (1)')).toBeInTheDocument();
    expect(screen.getByText('Preview Records (1)')).toBeInTheDocument();
    expect(screen.getByText('enr:20220009999')).toBeInTheDocument();
    expect(
      screen.getByText('Could not parse compensation string; stored raw text only.')
    ).toBeInTheDocument();
    expect(importBtn).toBeEnabled();

    // Changing duplicate option invalidates preview and disables Import
    await user.selectOptions(screen.getByLabelText('Duplicate Handling'), 'include');
    expect(importBtn).toBeDisabled();
    expect(screen.queryByText('Dry-Run Summary')).not.toBeInTheDocument();

    // Changing file also invalidates preview after a dry run
    await user.click(dryRunBtn);
    await screen.findByText('Dry-Run Summary');
    expect(importBtn).toBeEnabled();

    const file2 = new File(['xlsx-bytes-2'], 'placements-v2.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    });
    await user.upload(fileInput, file2);
    expect(importBtn).toBeDisabled();
    expect(screen.queryByText('Dry-Run Summary')).not.toBeInTheDocument();

    // Run dry run on file2, request confirmation, confirm commit, and verify automatic re-dry-run
    await user.click(dryRunBtn);
    await screen.findByText('Dry-Run Summary');
    const callsBeforeConfirm = importRequests.length;

    await user.click(importBtn);
    expect(screen.getByText('Confirm import of 3 placement records?')).toBeInTheDocument();
    expect(importRequests).toHaveLength(callsBeforeConfirm);

    await user.click(screen.getByRole('button', { name: 'Confirm import' }));

    await waitFor(() => {
      expect(screen.getByText(/inserted_rows = 3/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/skipped_duplicate_rows = 0/i)).toBeInTheDocument();
    expect(importRequests.slice(callsBeforeConfirm)).toEqual([
      { dryRun: 'false', duplicates: 'include', filename: 'placements-v2.xlsx' },
      { dryRun: 'true', duplicates: 'include', filename: 'placements-v2.xlsx' },
    ]);
  });

  it('displays 422 header mismatch lists side by side and row-level validation errors', async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(
        jsonResponse(
          {
            detail: 'Worksheet headers do not match the expected 10-column export.',
            expected_headers: ['Enrollment No', 'Name', 'Offer Type Check'],
            actual_headers: ['Enrollment No', 'Name', 'Offer Type'],
          },
          422
        )
      )
      .mockResolvedValueOnce(
        jsonResponse(
          sampleDryRunResponse({
            invalid_rows: 1,
            total_errors: 1,
            errors: [
              {
                row: 5,
                column: 'Batch',
                value: '1999',
                message: 'Batch must be one of the accepted formats.',
              },
            ],
            preview: [],
          }),
          200
        )
      );

    renderAdmin('/admin?view=import');
    const file = new File(['xlsx'], 'bad-headers.xlsx', {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    });
    await user.upload(screen.getByLabelText('Placement Workbook (.xlsx)'), file);

    await user.click(screen.getByRole('button', { name: 'Dry run' }));
    expect(await screen.findByText('Expected headers')).toBeInTheDocument();
    expect(screen.getByText('Actual headers found')).toBeInTheDocument();
    expect(screen.getByText('Offer Type Check')).toBeInTheDocument();
    expect(screen.getByText('Offer Type')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Dry run' }));
    expect(await screen.findByText('Validation Errors (1)')).toBeInTheDocument();
    expect(screen.getByText('Batch must be one of the accepted formats.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Import' })).toBeDisabled();
  });
});

describe('AdminPlacementsPanel', () => {
  beforeEach(() => {
    clearAdminToken();
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'tok-placements');
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders 1 server page, paginates, changes page size, filters from /api/meta, sorts, edits changed fields, and deletes with confirmation', async () => {
    const user = userEvent.setup();
    const calls = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url, init = {}) => {
      const target = String(url);
      calls.push({ url: target, method: init.method || 'GET', body: init.body });

      if (target.includes('/api/meta')) {
        return Promise.resolve(
          jsonResponse({
            batches: ['2022-26', '2023-27'],
            branches: ['AI-DS', 'AI-ML'],
            companies: ['Nimbus Cloud', 'Vertex Analytics'],
            offer_types: ['Full Time'],
          })
        );
      }
      if (target.includes('/api/admin/placements/101') && init.method === 'PATCH') {
        return Promise.resolve(
          jsonResponse(sampleRow({ id: 101, role: 'Platform Engineer', needs_check: true }))
        );
      }
      if (target.includes('/api/admin/placements/102') && init.method === 'DELETE') {
        return Promise.resolve(new Response(null, { status: 204 }));
      }
      if (target.includes('/api/admin/placements')) {
        if (target.includes('offset=25')) {
          return Promise.resolve(
            jsonResponse({
              items: [sampleRow({ id: 102, name: 'Diya Mehta', student_key: 'name:diya mehta', enrollment_no: null })],
              total: 26,
              limit: 25,
              offset: 25,
            })
          );
        }
        return Promise.resolve(
          jsonResponse({
            items: [sampleRow({ id: 101 })],
            total: 26,
            limit: target.includes('limit=50') ? 50 : 25,
            offset: 0,
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });

    renderAdmin('/admin?view=placements');

    expect(await screen.findByText('Aarav Sharma')).toBeInTheDocument();
    expect(screen.getByText('enr:20220001001')).toBeInTheDocument();
    expect(screen.getByText('1–1 of 26')).toBeInTheDocument();

    // Filter + Sort + Page size + Pagination
    await user.selectOptions(screen.getByLabelText('Batch'), '2022-26');
    await user.selectOptions(screen.getByLabelText('Needs check'), 'true');
    await user.click(screen.getByRole('button', { name: 'Sort by Company' }));
    await user.selectOptions(screen.getByLabelText('Page size'), '50');

    await waitFor(() => {
      const listCalls = calls.filter((c) => c.url.includes('/api/admin/placements?'));
      const lastUrl = listCalls[listCalls.length - 1].url;
      expect(lastUrl).toContain('batch=2022-26');
      expect(lastUrl).toContain('needs_check=true');
      expect(lastUrl).toContain('sort=company');
      expect(lastUrl).toContain('dir=asc');
      expect(lastUrl).toContain('limit=50');
    });

    // Reset page size back to 25 and navigate to page 2 (1 final row on final page)
    await user.selectOptions(screen.getByLabelText('Page size'), '25');
    await user.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('Diya Mehta')).toBeInTheDocument();
    expect(screen.getByText('26–26 of 26')).toBeInTheDocument();

    // Delete last row on final page -> confirmation names student & company, steps back to offset=0
    await user.click(screen.getByRole('button', { name: /delete diya mehta/i }));
    const deleteDialog = screen.getByRole('dialog', { name: 'Confirm Deletion' });
    expect(within(deleteDialog).getByText(/Diya Mehta/i)).toBeInTheDocument();
    expect(within(deleteDialog).getByText(/Nimbus Cloud/i)).toBeInTheDocument();

    await user.click(within(deleteDialog).getByRole('button', { name: 'Confirm delete' }));
    expect(await screen.findByText('Aarav Sharma')).toBeInTheDocument();

    // Edit row 101: change ONLY role and needs_check -> PATCH body has ONLY those 2 fields
    await user.click(screen.getByRole('button', { name: /edit aarav sharma/i }));
    const editDialog = screen.getByRole('dialog', { name: 'Edit Placement #101' });
    const roleInput = within(editDialog).getByLabelText('Role');
    await user.clear(roleInput);
    await user.type(roleInput, 'Platform Engineer');
    await user.click(within(editDialog).getByLabelText('Needs check'));
    await user.click(within(editDialog).getByRole('button', { name: 'Save changes' }));

    await waitFor(() => {
      const patchCall = calls.find((c) => c.method === 'PATCH');
      expect(patchCall).toBeDefined();
      expect(JSON.parse(patchCall.body)).toEqual({
        role: 'Platform Engineer',
        needs_check: true,
      });
    });
  });

  it('debounces search input by 300ms and handles empty, error, and 401 session expiry states', async () => {
    window.sessionStorage.setItem(ADMIN_TOKEN_STORAGE_KEY, 'tok-debounce');
    let rejectWithError = false;
    let trigger401 = false;
    const requestedUrls = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      requestedUrls.push(target);
      if (target.includes('/api/meta')) {
        return Promise.resolve(jsonResponse({ batches: [], branches: [], companies: [], offer_types: [] }));
      }
      if (trigger401) {
        return Promise.resolve(jsonResponse({ detail: 'Unauthorized' }, 401));
      }
      if (rejectWithError) {
        return Promise.resolve(jsonResponse({ detail: 'Database offline' }, 500));
      }
      return Promise.resolve(jsonResponse({ items: [], total: 0, limit: 25, offset: 0 }));
    });

    renderAdmin('/admin?view=placements');
    expect(await screen.findByText('No matching placement records found.')).toBeInTheDocument();

    vi.useFakeTimers();
    const searchBox = screen.getByLabelText('Search');
    fireEvent.change(searchBox, { target: { value: 'kap' } });
    fireEvent.change(searchBox, { target: { value: 'kapoor' } });

    await act(async () => {
      vi.advanceTimersByTime(250);
    });
    expect(requestedUrls.some((u) => u.includes('q=kap'))).toBe(false);

    await act(async () => {
      vi.advanceTimersByTime(60);
      await Promise.resolve();
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(requestedUrls.some((u) => u.includes('q=kapoor'))).toBe(true);
    });

    rejectWithError = true;
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Database offline');

    trigger401 = true;
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByLabelText('Administrator Key')).toBeInTheDocument();
  });
});
