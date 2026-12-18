import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from '../App.jsx';
import { ApiError, buildApiUrl, getApiBaseUrl } from '../services/apiClient';

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>
  );
}

describe('App routing and placeholder pages', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders public Overview page at / with shared header and no /admin link', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation((url) => {
      const target = String(url);
      if (target.includes('/api/meta')) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              batches: ['2023-27'],
              branches: ['AI-ML'],
              companies: ['SampleCloud'],
              offer_types: ['Full-Time'],
            }),
            { status: 200, headers: { 'Content-Type': 'application/json' } }
          )
        );
      }
      if (target.includes('/api/batches')) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [] }), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          })
        );
      }
      return Promise.resolve(
        new Response(
          JSON.stringify({
            total_offers: 12,
            total_placed_students: 10,
            total_companies: 4,
            students_with_multiple_offers: 2,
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
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } }
        )
      );
    });

    renderAt('/');

    expect(screen.getByText('College Placement Tracker')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Placement Overview' })).toBeInTheDocument();
    expect(await screen.findByText('10')).toBeInTheDocument();
    expect(document.querySelector('a[href="/admin"]')).toBeNull();
  });

  it('renders admin login gate at /admin', () => {
    renderAt('/admin');

    expect(screen.getByRole('heading', { name: 'Admin Workspace' })).toBeInTheDocument();
    expect(screen.getByLabelText('Administrator Key')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('renders catch-all 404 page with home link for undefined routes', () => {
    renderAt('/something-unknown');

    expect(screen.getByRole('heading', { name: /404/i })).toHaveTextContent(
      '404 — Page not found.'
    );
    const homeLink = screen.getByRole('link', { name: /return to home/i });
    expect(homeLink).toBeInTheDocument();
    expect(homeLink).toHaveAttribute('href', '/');
  });
});

describe('apiClient base URL resolution', () => {
  it('uses relative proxy paths locally when VITE_API_BASE_URL is empty in non-production', () => {
    expect(getApiBaseUrl({ PROD: false, VITE_API_BASE_URL: '' })).toBe('');
    expect(buildApiUrl('/api/meta', { PROD: false, VITE_API_BASE_URL: '' })).toBe('/api/meta');
  });

  it('normalizes trailing slashes and /api suffixes without duplicating /api', () => {
    expect(
      buildApiUrl('/api/meta', {
        PROD: true,
        VITE_API_BASE_URL: 'https://placement-api.onrender.com/',
      })
    ).toBe('https://placement-api.onrender.com/api/meta');

    expect(
      buildApiUrl('/api/meta', {
        PROD: true,
        VITE_API_BASE_URL: 'https://placement-api.onrender.com/api/',
      })
    ).toBe('https://placement-api.onrender.com/api/meta');
  });

  it('throws a clear configuration error in production when VITE_API_BASE_URL is missing', () => {
    expect(() => getApiBaseUrl({ PROD: true, VITE_API_BASE_URL: '' })).toThrow(ApiError);
    expect(() => buildApiUrl('/api/meta', { PROD: true, VITE_API_BASE_URL: '   ' })).toThrow(
      /VITE_API_BASE_URL/
    );
  });
});
