import { Link } from 'react-router-dom';

export default function NotFound() {
  return (
    <main className="page-shell">
      <section className="surface-card surface-card--narrow">
        <h1 className="page-title page-title--sm">404 — Page not found.</h1>
        <Link to="/" className="back-link">
          Return to home
        </Link>
      </section>
    </main>
  );
}
