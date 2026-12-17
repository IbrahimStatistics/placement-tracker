import { useCallback, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { clearAdminToken, getAdminToken, logout } from '../services/adminService.js';
import AdminLogin from './admin/AdminLogin.jsx';
import AdminImportPanel from './admin/AdminImportPanel.jsx';
import AdminPlacementsPanel from './admin/AdminPlacementsPanel.jsx';

/**
 * `/admin` login gate and authenticated two-tab management workspace.
 */
export default function AdminPage() {
  const [token, setToken] = useState(() => getAdminToken());
  const [sessionMessage, setSessionMessage] = useState('');
  const [searchParams, setSearchParams] = useSearchParams();

  const rawView = searchParams.get('view');
  const activeView = rawView === 'placements' ? 'placements' : 'import';

  const handleLoginSuccess = useCallback((nextToken) => {
    setToken(nextToken);
    setSessionMessage('');
  }, []);

  const handleLogout = useCallback(() => {
    logout();
    setToken(null);
    setSessionMessage('');
  }, []);

  const handleUnauthorized = useCallback(() => {
    clearAdminToken();
    setToken(null);
    setSessionMessage('Your session expired. Sign in again with the administrator key.');
  }, []);

  const selectView = useCallback(
    (nextView) => {
      setSearchParams({ view: nextView === 'placements' ? 'placements' : 'import' });
    },
    [setSearchParams]
  );

  function handleTabKeyDown(event) {
    if (event.key === 'ArrowRight' || event.key === 'ArrowLeft') {
      event.preventDefault();
      selectView(activeView === 'import' ? 'placements' : 'import');
    }
  }

  if (!token) {
    return (
      <AdminLogin onLoginSuccess={handleLoginSuccess} sessionMessage={sessionMessage} />
    );
  }

  return (
    <main className="admin-workspace">
      <header className="admin-topbar">
        <div className="admin-topbar__meta">
          <h1 className="page-title">Admin Workspace</h1>
          <p className="page-subtitle page-subtitle--tight">
            Manage Excel workbook imports and individual placement offer records.
          </p>
        </div>

        <button type="button" className="admin-btn" onClick={handleLogout}>
          Sign out
        </button>
      </header>

      <div className="admin-tabs" role="tablist" aria-label="Admin sections">
        <button
          id="tab-import"
          type="button"
          role="tab"
          aria-selected={activeView === 'import'}
          aria-controls="panel-import"
          className={`admin-tab ${activeView === 'import' ? 'admin-tab--active' : ''}`}
          onClick={() => selectView('import')}
          onKeyDown={handleTabKeyDown}
        >
          Import
        </button>
        <button
          id="tab-placements"
          type="button"
          role="tab"
          aria-selected={activeView === 'placements'}
          aria-controls="panel-placements"
          className={`admin-tab ${activeView === 'placements' ? 'admin-tab--active' : ''}`}
          onClick={() => selectView('placements')}
          onKeyDown={handleTabKeyDown}
        >
          Placements
        </button>
      </div>

      <motion.div
        key={activeView}
        id={activeView === 'import' ? 'panel-import' : 'panel-placements'}
        role="tabpanel"
        aria-labelledby={activeView === 'import' ? 'tab-import' : 'tab-placements'}
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.14, ease: [0.2, 0, 0, 1] }}
      >
        {activeView === 'import' ? (
          <AdminImportPanel token={token} onUnauthorized={handleUnauthorized} />
        ) : (
          <AdminPlacementsPanel token={token} onUnauthorized={handleUnauthorized} />
        )}
      </motion.div>
    </main>
  );
}
