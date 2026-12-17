/**
 * Empty `/admin` route shell established in Execution Checkpoint 1.
 * Admin login, workbook import, and offer management UI are implemented in Checkpoint 2.
 */
export default function AdminPage() {
  return (
    <main
      style={{
        minHeight: '100vh',
        display: 'grid',
        placeItems: 'center',
        padding: 'var(--space-5)',
      }}
    >
      <section
        style={{
          maxWidth: '480px',
          width: '100%',
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          borderRadius: 'var(--radius-lg)',
          padding: 'var(--space-6)',
        }}
      >
        <h1 style={{ margin: '0 0 var(--space-2)', fontSize: '18px', fontWeight: 600 }}>
          Admin Workspace
        </h1>
        <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
          Empty admin route ready for Execution Checkpoint 2.
        </p>
      </section>
    </main>
  );
}
