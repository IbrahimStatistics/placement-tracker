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

  it('renders placeholder home page at / and checks /api/meta', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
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

    renderAt('/');

    expect(screen.getByRole('heading', { name: 'College Placement Tracker' })).toBeInTheDocument();
    expect(await screen.findByRole('status')).toHaveTextContent(
      '/api/meta OK (1 batches, 1 branches, 1 companies)'
    );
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
