import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, useLocation } from 'react-router-dom';
import App from '../App.jsx';
import { formatDateDdMmYyyy, formatPackageLpa } from '../utils/formatters.js';
import { parseCompaniesParams, parseStudentsParams } from '../utils/urlState.js';

function LocationMirror() {
  const loc = useLocation();
  return <div data-testid="location-mirror">{`${loc.pathname}${loc.search}`}</div>;
}

function renderPublic(initialEntry) {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <App />
      <LocationMirror />
    </MemoryRouter>
  );
}

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('Date formatting and URL parameter normalization utilities', () => {
  it('formats YYYY-MM-DD dates as dd-mm-yyyy without timezone shift', () => {
    expect(formatDateDdMmYyyy('2026-01-05')).toBe('05-01-2026');
    expect(formatDateDdMmYyyy('2026-12-31T23:59:59Z')).toBe('31-12-2026');
    expect(formatDateDdMmYyyy(null)).toBeNull();
    expect(formatPackageLpa(7.5)).toBe('7.50 LPA');
    expect(formatPackageLpa(null)).toBeNull();
  });

  it('safely defaults invalid Students and Companies query parameters', () => {
    const s = parseStudentsParams(
      new URLSearchParams('sort=hacker&dir=sideways&page=-5&limit=999&multi_only=yes')
    );
    expect(s).toEqual({
      q: '',
      batch: '',
      branch: '',
      company: '',
      multi_only: false,
      sort: 'post_date',
      dir: 'desc',
      page: 1,
      limit: 25,
    });

    const c = parseCompaniesParams(new URLSearchParams('sort=bad&dir=up&page=0&limit=33'));
    expect(c).toEqual({
      q: '',
      batch: '',
      sort: 'offers_count',
      dir: 'desc',
      page: 1,
      limit: 25,
    });
  });
});

describe('Overview screen (/)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders stats, batches, package rules, recent offers, unavailable share tooltip, and scoped filters without sending batch to /api/batches', async () => {
    const user = userEvent.setup();
    const calls = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      calls.push(target);
      if (target.includes('/api/meta')) {
        return Promise.resolve(
          jsonResponse({
            batches: ['2023-27', '2022-26'],
            branches: ['AI-DS', 'AI-ML'],
            companies: ['Alpha Tech'],
            offer_types: ['Full-Time'],
          })
        );
      }
      if (target.includes('/api/batches')) {
        const isBranchFiltered = target.includes('branch=AI-DS');
        return Promise.resolve(
          jsonResponse({
            items: [
              {
                batch: '2023-27',
                offers_count: isBranchFiltered ? 10 : 40,
                students_count: isBranchFiltered ? 8 : 30,
                roster_size: isBranchFiltered ? null : 240,
                placement_share_percentage: isBranchFiltered ? null : 12.5,
                placement_share_available: !isBranchFiltered,
              },
              {
                batch: '2022-26',
                offers_count: 15,
                students_count: 12,
                roster_size: null,
                placement_share_percentage: null,
                placement_share_available: false,
              },
              {
                batch: null,
                offers_count: 2,
                students_count: 2,
                roster_size: null,
                placement_share_percentage: null,
                placement_share_available: false,
              },
            ],
          })
        );
      }
      if (target.includes('/api/stats')) {
        return Promise.resolve(
          jsonResponse({
            total_offers: 57,
            total_placed_students: 44,
            total_companies: 14,
            students_with_multiple_offers: 8,
            roster_size: null,
            placement_share_percentage: null,
            placement_share_available: false,
            verified_compensation_count: 20,
            average_package: 7.45,
            median_package: 6.5,
            highest_package: 18.0,
            compensation_unit: 'LPA',
            by_company: [],
            recent_placements: [
              {
                id: 5,
                student_key: 'name:100% genuine',
                enrollment_no: null,
                name: '100% Genuine',
                branch: 'AI-DS',
                batch: '2023-27',
                company: 'Alpha Tech',
                role: null,
                compensation_raw: '25K / month',
                comp_min_lpa: 3.0,
                comp_max_lpa: 3.0,
                comp_period: 'monthly',
                confidence: 'High',
                offer_type: 'Internship',
                post_date: '2026-11-09',
                needs_check: false,
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });

    renderPublic('/');

    // Shared header navigation marks Overview active and excludes /admin
    const nav = screen.getByRole('navigation', { name: 'Primary navigation' });
    expect(within(nav).getByRole('link', { name: 'Overview' })).toHaveAttribute('aria-current', 'page');
    expect(within(nav).getByRole('link', { name: 'Students' })).not.toHaveAttribute('aria-current');
    expect(within(nav).getByRole('link', { name: 'Companies' })).toBeInTheDocument();
    expect(document.querySelector('a[href="/admin"]')).toBeNull();

    expect(await screen.findByText('44')).toBeInTheDocument();
    expect(screen.getByText('57')).toBeInTheDocument();
    expect(screen.getByText('14')).toBeInTheDocument();

    // Offers by batch renders share percentage & unavailable explanation tooltip, preserving NULL batch cleanly
    expect(screen.getAllByText('12.5%').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Roster size not configured/i).length).toBeGreaterThanOrEqual(1);
    expect(document.body.textContent).not.toMatch(/on roster/i);

    // Package figures show LPA + disclaimer, while recent offer retains raw monthly text & dd-mm-yyyy
    expect(
      screen.getByText(/These figures cover verified annual packages only/i)
    ).toBeInTheDocument();
    expect(screen.getByText('7.45 LPA')).toBeInTheDocument();
    expect(screen.getByText('6.50 LPA')).toBeInTheDocument();
    expect(screen.getByText('18.00 LPA')).toBeInTheDocument();
    expect(screen.getByText('25K / month')).toBeInTheDocument();
    expect(screen.getByText('09-11-2026')).toBeInTheDocument();

    const studentLink = screen.getByRole('link', { name: '100% Genuine' });
    expect(studentLink).toHaveAttribute('href', '/student/name%3A100%25%20genuine');

    // Select Batch filter + Branch filter -> updates URL, passes branch to /api/batches (NEVER batch!)
    await user.selectOptions(screen.getByLabelText('Batch'), '2023-27');
    await user.selectOptions(screen.getByLabelText('Branch'), 'AI-DS');

    await waitFor(() => {
      expect(screen.getByTestId('location-mirror')).toHaveTextContent('/?batch=2023-27&branch=AI-DS');
    });

    const batchCalls = calls.filter((u) => u.includes('/api/batches'));
    expect(batchCalls.some((u) => u.includes('branch=AI-DS'))).toBe(true);
    expect(batchCalls.every((u) => !u.includes('batch='))).toBe(true);
    expect(
      screen.getAllByText(/Branch-specific roster size not configured/i).length
    ).toBeGreaterThanOrEqual(1);
  });

  it('displays explicit error with Retry button when stats API fails', async () => {
    const user = userEvent.setup();
    let shouldFail = true;
    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      if (target.includes('/api/meta')) {
        return Promise.resolve(jsonResponse({ batches: [], branches: [], companies: [], offer_types: [] }));
      }
      if (shouldFail) {
        return Promise.resolve(jsonResponse({ detail: 'Backend unavailable' }, 503));
      }
      if (target.includes('/api/batches')) {
        return Promise.resolve(jsonResponse({ items: [] }));
      }
      return Promise.resolve(
        jsonResponse({
          total_offers: 3,
          total_placed_students: 3,
          total_companies: 2,
          students_with_multiple_offers: 0,
          roster_size: null,
          placement_share_percentage: null,
          placement_share_available: false,
          verified_compensation_count: 0,
          average_package: null,
          median_package: null,
          highest_package: null,
          compensation_unit: 'LPA',
          by_company: [],
          recent_placements: [],
        })
      );
    });

    renderPublic('/');
    expect(await screen.findByRole('alert')).toHaveTextContent('Backend unavailable');

    shouldFail = false;
    await user.click(screen.getByRole('button', { name: 'Retry' }));
    expect(
      await screen.findByText(/No verified annual compensation records are available/i)
    ).toBeInTheDocument();
  });
});

describe('Students screen (/students) and Student detail (/student/:key)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders students, badges multi-offer only when total_offers > 1, filters, sorts, debounces search, paginates, and preserves URL context into detail', async () => {
    const user = userEvent.setup();
    const apiUrls = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      apiUrls.push(target);
      if (target.includes('/api/meta')) {
        return Promise.resolve(
          jsonResponse({
            batches: ['2023-27', '2022-26'],
            branches: ['AI-DS', 'IIoT'],
            companies: ['Alpha Tech', 'Beta Labs'],
            offer_types: ['Full-Time'],
          })
        );
      }
      if (target.includes('/api/students')) {
        return Promise.resolve(
          jsonResponse({
            total: 30,
            limit: 25,
            offset: target.includes('offset=25') ? 25 : 0,
            items: [
              {
                student_key: 'enr:00012345678',
                enrollment_no: '00012345678',
                name: 'Nistha Jha',
                branch: 'AI-DS',
                batch: '2023-27',
                company: 'Alpha Tech',
                role: 'SDE',
                compensation_raw: '8.45 LPA',
                comp_min_lpa: 8.45,
                comp_max_lpa: 8.45,
                comp_period: 'annual',
                confidence: 'High',
                offer_type: 'Full-Time',
                post_date: '2026-12-17',
                needs_check: false,
                total_offers: 2,
                placement_id: 1,
              },
              {
                student_key: 'name:john doe',
                enrollment_no: null,
                name: 'John Doe',
                branch: 'IIoT',
                batch: '2022-26',
                company: 'Beta Labs',
                role: null,
                compensation_raw: null,
                comp_min_lpa: null,
                comp_max_lpa: null,
                comp_period: 'unknown',
                confidence: null,
                offer_type: null,
                post_date: '2026-10-02',
                needs_check: false,
                total_offers: 1,
                placement_id: 2,
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });

    renderPublic('/students?page=2');

    // Initial offset uses (page - 1) * limit = 25
    await waitFor(() => {
      expect(apiUrls.some((u) => u.includes('/api/students') && u.includes('offset=25'))).toBe(true);
    });
    expect(await screen.findAllByText('Nistha Jha')).not.toHaveLength(0);
    expect(screen.getAllByText('2 offers').length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByText('1 offers')).not.toBeInTheDocument();
    expect(screen.getAllByText('17-12-2026').length).toBeGreaterThanOrEqual(1);

    // Selecting filter updates URL, resets page to 1 (offset=0), and updates active filter count trigger
    await user.selectOptions(screen.getByLabelText('Batch'), '2023-27');
    await user.click(screen.getByLabelText('Multiple offers only'));

    await waitFor(() => {
      expect(screen.getByTestId('location-mirror')).toHaveTextContent(
        '/students?batch=2023-27&multi_only=true'
      );
    });
    expect(screen.getByRole('button', { name: 'Filters (2)' })).toBeInTheDocument();

    // Sorting updates URL & request and resets pagination
    await user.click(screen.getByRole('button', { name: 'Sort by Company' }));
    await waitFor(() => {
      expect(screen.getByTestId('location-mirror')).toHaveTextContent(
        '/students?batch=2023-27&multi_only=true&sort=company&dir=asc'
      );
    });
    expect(
      apiUrls.some((u) => u.includes('sort=company') && u.includes('dir=asc') && u.includes('offset=0'))
    ).toBe(true);

    // Pagination Next -> page=2 (offset=25)
    await user.click(screen.getByRole('button', { name: 'Next' }));
    await waitFor(() => {
      expect(screen.getByTestId('location-mirror')).toHaveTextContent('page=2');
    });

    // Student link preserves full query context for back navigation
    const detailLink = screen.getAllByRole('link', { name: 'Nistha Jha' })[0];
    expect(detailLink).toHaveAttribute(
      'href',
      '/student/enr%3A00012345678?batch=2023-27&multi_only=true&sort=company&dir=asc&page=2'
    );

    // Debounced 300ms search
    vi.useFakeTimers();
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'nistha' } });
    await act(async () => {
      vi.advanceTimersByTime(250);
    });
    expect(apiUrls.some((u) => u.includes('q=nistha'))).toBe(false);
    await act(async () => {
      vi.advanceTimersByTime(60);
      await Promise.resolve();
    });
    vi.useRealTimers();
    await waitFor(() => {
      expect(apiUrls.some((u) => u.includes('q=nistha') && u.includes('offset=0'))).toBe(true);
    });
  });

  it('decodes composite keys once cleanly, preserves API order, preserves back link context, and renders 404 state', async () => {
    const requestedKeys = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      if (target.includes('/api/student?')) {
        const parsed = new URL(target, 'http://localhost');
        const keyParam = parsed.searchParams.get('key');
        requestedKeys.push(keyParam);

        if (keyParam === 'name:missing person') {
          return Promise.resolve(jsonResponse({ detail: 'Student not found' }, 404));
        }

        return Promise.resolve(
          jsonResponse({
            student_key: keyParam,
            enrollment_no: keyParam.startsWith('enr:') ? keyParam.slice(4) : null,
            name: '100% Genuine',
            branch: 'AI-ML',
            batch: '2023-27',
            total_offers: 2,
            offers: [
              {
                id: 99,
                enrollment_no: null,
                name: '100% Genuine',
                branch: 'AI-ML',
                batch: '2023-27',
                company: 'Latest Corp',
                role: 'ML Intern',
                compensation_raw: '25K / month',
                comp_min_lpa: 3.0,
                comp_max_lpa: 3.0,
                comp_period: 'monthly',
                confidence: 'High',
                compensation_source: 'Portal',
                offer_type: 'Internship',
                post_date: '2026-12-15',
                needs_check: false,
                created_at: '2026-12-15T09:00:00Z',
              },
              {
                id: 12,
                enrollment_no: null,
                name: '100% Genuine',
                branch: 'AI-ML',
                batch: '2023-27',
                company: 'Earlier Systems',
                role: null,
                compensation_raw: null,
                comp_min_lpa: null,
                comp_max_lpa: null,
                comp_period: 'unknown',
                confidence: null,
                compensation_source: null,
                offer_type: null,
                post_date: null,
                needs_check: true,
                created_at: '2026-10-01T09:00:00Z',
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });

    // Percent-encoded composite key with literal '%', ':', and space -> NO double-decoding!
    const detail = renderPublic(
      '/student/name%3A100%25%20genuine?batch=2023-27&sort=company&dir=asc&page=2'
    );

    const nav = screen.getByRole('navigation', { name: 'Primary navigation' });
    expect(within(nav).getByRole('link', { name: 'Students' })).toHaveAttribute(
      'aria-current',
      'page'
    );

    expect(await screen.findByRole('heading', { name: '100% Genuine' })).toBeInTheDocument();
    expect(requestedKeys).toEqual(['name:100% genuine']);

    // Preserved API order (Latest Corp first), dd-mm-yyyy date, raw monthly preserved, back link retains context
    expect(screen.getAllByText('25K / month').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('15-12-2026').length).toBeGreaterThanOrEqual(1);
    expect(document.body.textContent).not.toMatch(/3\.00 LPA/);
    expect(screen.getByRole('link', { name: /Back to Students/i })).toHaveAttribute(
      'href',
      '/students?batch=2023-27&sort=company&dir=asc&page=2'
    );

    detail.unmount();

    // Without list context -> back link falls back to plain /students, and enrollment key works cleanly
    const enrolled = renderPublic('/student/enr%3A00012345678');
    expect(await screen.findByRole('link', { name: /Back to Students/i })).toHaveAttribute(
      'href',
      '/students'
    );
    expect(requestedKeys[1]).toBe('enr:00012345678');
    enrolled.unmount();

    // 404 renders explicit Student not found state
    renderPublic('/student/name%3Amissing%20person');
    expect(await screen.findByRole('heading', { name: 'Student not found' })).toBeInTheDocument();
  });
});

describe('Companies screen (/companies)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('renders companies, links company/batch chips to /students, filters, sorts, and paginates', async () => {
    const user = userEvent.setup();
    const apiUrls = [];

    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      apiUrls.push(target);
      if (target.includes('/api/meta')) {
        return Promise.resolve(
          jsonResponse({
            batches: ['2023-27', '2022-26'],
            branches: [],
            companies: [],
            offer_types: [],
          })
        );
      }
      if (target.includes('/api/companies')) {
        return Promise.resolve(
          jsonResponse({
            total: 30,
            limit: 25,
            offset: target.includes('offset=25') ? 25 : 0,
            items: [
              {
                company: 'Alpha & Co',
                offers_count: 14,
                students_count: 12,
                roles_count: 3,
                latest_post_date: '2026-12-11',
                batches: ['2023-27', '2022-26'],
              },
            ],
          })
        );
      }
      return Promise.resolve(jsonResponse({}));
    });

    renderPublic('/companies');

    const nav = screen.getByRole('navigation', { name: 'Primary navigation' });
    expect(within(nav).getByRole('link', { name: 'Companies' })).toHaveAttribute(
      'aria-current',
      'page'
    );

    const companyLinks = await screen.findAllByRole('link', { name: 'Alpha & Co' });
    expect(companyLinks[0]).toHaveAttribute('href', '/students?company=Alpha%20%26%20Co');

    const batchLinks = screen.getAllByRole('link', { name: '2023-27' });
    expect(batchLinks[0]).toHaveAttribute('href', '/students?batch=2023-27');
    expect(screen.getAllByText('11-12-2026').length).toBeGreaterThanOrEqual(1);

    await user.selectOptions(screen.getByLabelText('Batch'), '2023-27');
    await user.click(screen.getByRole('button', { name: 'Sort by Company' }));
    await user.click(screen.getByRole('button', { name: 'Next' }));

    await waitFor(() => {
      expect(screen.getByTestId('location-mirror')).toHaveTextContent(
        '/companies?batch=2023-27&sort=company&dir=asc&page=2'
      );
    });
    expect(apiUrls.some((u) => u.includes('/api/companies') && u.includes('offset=25'))).toBe(true);
  });
});
