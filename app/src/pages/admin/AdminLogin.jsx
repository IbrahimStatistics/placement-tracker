import { useState } from 'react';
import { motion } from 'framer-motion';
import { ApiError } from '../../services/apiClient.js';
import { login } from '../../services/adminService.js';

function formatLoginError(err) {
  if (err instanceof ApiError) {
    if (err.status === 401) {
      return 'Invalid administrator key.';
    }
    if (err.status === 429) {
      const retry = err.retryAfter;
      return retry
        ? `Too many failed sign-in attempts. Retry after ${retry} seconds.`
        : 'Too many failed sign-in attempts. Please wait before trying again.';
    }
    if (err.status === 503) {
      return 'Administrator authentication is not configured on the server.';
    }
    if (err.message) {
      return err.message;
    }
  }
  return 'Unable to sign in. Please try again.';
}

/**
 * Password-gated administrator login form for `/admin`.
 */
export default function AdminLogin({ onLoginSuccess, sessionMessage = '' }) {
  const [adminKey, setAdminKey] = useState('');
  const [errorMessage, setErrorMessage] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const visibleNotice = errorMessage || sessionMessage;
  const noticeClass = errorMessage ? 'admin-alert admin-alert--error' : 'admin-alert admin-alert--warning';

  async function handleSubmit(event) {
    event.preventDefault();
    if (!adminKey) {
      setErrorMessage('Enter the administrator key.');
      return;
    }

    setIsSubmitting(true);
    setErrorMessage('');

    try {
      const response = await login(adminKey);
      setAdminKey('');
      onLoginSuccess(response?.access_token);
    } catch (err) {
      setErrorMessage(formatLoginError(err));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="page-shell">
      <motion.section
        className="surface-card surface-card--narrow"
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.16, ease: [0.2, 0, 0, 1] }}
      >
        <h1 className="page-title page-title--sm">Admin Workspace</h1>
        <p className="page-subtitle">
          Sign in with the administrator key to import placement workbooks and manage offers.
        </p>

        <form className="admin-form-stack" onSubmit={handleSubmit} noValidate>
          {visibleNotice ? (
            <div className={noticeClass} role="alert">
              {visibleNotice}
            </div>
          ) : null}

          <div className="admin-field">
            <label className="admin-label" htmlFor="admin-key-input">
              Administrator Key
            </label>
            <input
              id="admin-key-input"
              name="admin_key"
              type="password"
              className="admin-input"
              value={adminKey}
              onChange={(event) => {
                setAdminKey(event.target.value);
                if (errorMessage) {
                  setErrorMessage('');
                }
              }}
              autoComplete="current-password"
              disabled={isSubmitting}
              required
            />
          </div>

          <div className="admin-actions">
            <button
              type="submit"
              className="admin-btn admin-btn--primary"
              disabled={isSubmitting}
            >
              {isSubmitting ? 'Signing in…' : 'Sign in'}
            </button>
          </div>
        </form>
      </motion.section>
    </main>
  );
}
