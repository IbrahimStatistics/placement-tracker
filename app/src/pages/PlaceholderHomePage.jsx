import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { fetchMeta } from '../services/placementService';

/**
 * Minimal placeholder route for `/` until Phase 3 adds public screens.
 * Intentionally includes no public navigation or links to `/admin`.
 */
export default function PlaceholderHomePage() {
  const [metaStatus, setMetaStatus] = useState({ state: 'loading', data: null, error: '' });

  useEffect(() => {
    let active = true;
    fetchMeta()
      .then((data) => {
        if (active) {
          setMetaStatus({ state: 'ready', data, error: '' });
        }
      })
      .catch((err) => {
        if (active) {
          setMetaStatus({
            state: 'error',
            data: null,
            error: err?.message || 'Unable to reach API.',
          });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const statusClassName =
    metaStatus.state === 'error' ? 'status-banner status-banner--error' : 'status-banner';

  return (
    <main className="page-shell">
      <motion.section
        className="surface-card"
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.18, ease: [0.2, 0, 0, 1] }}
      >
        <h1 className="page-title">College Placement Tracker</h1>
        <p className="page-subtitle">
          Frontend foundation active. Public placement screens (Overview, Students, and Companies)
          arrive in Phase 3.
        </p>

        <div role="status" className={statusClassName}>
          {metaStatus.state === 'loading' ? 'Checking /api/meta...' : null}
          {metaStatus.state === 'error' ? `API check failed: ${metaStatus.error}` : null}
          {metaStatus.state === 'ready'
            ? `/api/meta OK (${metaStatus.data.batches.length} batches, ${metaStatus.data.branches.length} branches, ${metaStatus.data.companies.length} companies)`
            : null}
        </div>
      </motion.section>
    </main>
  );
}
