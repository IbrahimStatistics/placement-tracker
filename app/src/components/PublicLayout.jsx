import { Link, useLocation } from 'react-router-dom';

/**
 * Shared public navigation header and page landmark wrapper.
 * Intentionally omits `/admin` links and decorative chrome.
 */
export default function PublicLayout({ children }) {
  const { pathname } = useLocation();

  const isOverview = pathname === '/';
  const isStudents = pathname === '/students' || pathname.startsWith('/student/');
  const isCompanies = pathname === '/companies';

  return (
    <div className="pub-shell">
      <header className="pub-header">
        <div className="pub-header__inner">
          <span className="pub-brand">College Placement Tracker</span>
          <nav className="pub-nav" aria-label="Primary navigation">
            <Link
              to="/"
              className="pub-nav__link"
              aria-current={isOverview ? 'page' : undefined}
            >
              Overview
            </Link>
            <Link
              to="/students"
              className="pub-nav__link"
              aria-current={isStudents ? 'page' : undefined}
            >
              Students
            </Link>
            <Link
              to="/companies"
              className="pub-nav__link"
              aria-current={isCompanies ? 'page' : undefined}
            >
              Companies
            </Link>
          </nav>
        </div>
      </header>

      <main className="pub-main">{children}</main>
    </div>
  );
}
