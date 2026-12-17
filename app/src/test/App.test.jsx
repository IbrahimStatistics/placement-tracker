import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from '../App.jsx';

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

  it('renders empty admin workspace at /admin', () => {
    renderAt('/admin');

    expect(screen.getByRole('heading', { name: 'Admin Workspace' })).toBeInTheDocument();
    expect(
      screen.getByText('Empty admin route ready for Execution Checkpoint 2.')
    ).toBeInTheDocument();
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
