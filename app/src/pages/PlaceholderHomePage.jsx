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

  return (
    <main
      style={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        padding: 'var(--space-5)',
      }}
    >
      <motion.section
        initial={{ opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.18, ease: [0.2, 0, 0, 1] }}
        style={{
          maxWidth: '520px',
          width: '100%',
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-lg)',
          padding: 'var(--space-6)',
        }}
      >
        <h1 style={{ margin: '0 0 var(--space-2)', fontSize: '20px', fontWeight: 600 }}>
          College Placement Tracker
        </h1>
        <p style={{ margin: '0 0 var(--space-4)', color: 'var(--text-secondary)' }}>
          Frontend foundation active. Public placement screens (Overview, Students, and Companies)
          arrive in Phase 3.
        </p>

        <div
          role="status"
          style={{
            padding: 'var(--space-3)',
            borderRadius: 'var(--radius-md)',
            background: 'var(--bg-elevated)',
            border: '1px solid var(--border-subtle)',
            fontFamily: 'var(--font-mono)',
            fontSize: '12px',
            color: metaStatus.state === 'error' ? 'var(--error)' : 'var(--text-secondary)',
          }}
        >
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
