import { useState, type FormEvent } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ApiError } from '../../api/http';
import { Field } from '../../components/Field';
import { AlertCircleIcon, BrandMark, EyeIcon, EyeOffIcon } from '../../components/Icons';
import { ModeBadge } from '../../components/ModeBadge';
import { describeError } from '../../lib/errors';
import { apiMode } from '../../lib/mode';
import { useAuth } from './AuthContext';

export function LoginPage() {
  const { state, login } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/orders';
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (state.status === 'authed') return <Navigate to={from} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!phone.trim() || !password) return setError('Enter your phone number and password.');
    setBusy(true);
    setError('');
    try {
      await login(phone.trim(), password);
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 401
          ? `Wrong phone or password.${apiMode().kind === 'mock' ? ' Mock mode: use the sample account from the README.' : ''}`
          : describeError(err, 'sign in'),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <BrandMark size={34} />
          <div>
            <p className="auth-brand-name">ShopPilot</p>
            <p className="auth-brand-sub">Shop dashboard</p>
          </div>
        </div>

        <div className="auth-head">
          <h1>Sign in</h1>
          <p className="auth-subtitle">Access your bills, inventory, khata, and sales reports.</p>
        </div>

        <form className="auth-form" onSubmit={onSubmit} noValidate>
          <Field
            id="phone"
            label="Phone number (with +92)"
            type="tel"
            autoComplete="username"
            placeholder="+923000000001"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
          />

          <div className="field">
            <label htmlFor="password">Password</label>
            <div className="password-wrap">
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className="password-toggle"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
                aria-pressed={showPassword}
                onClick={() => setShowPassword((v) => !v)}
              >
                {showPassword ? <EyeOffIcon size={18} /> : <EyeIcon size={18} />}
              </button>
            </div>
          </div>

          {error && (
            <div role="alert" className="auth-error">
              <AlertCircleIcon size={18} className="auth-error-icon" />
              <span>{error}</span>
            </div>
          )}

          <button className="btn auth-submit" type="submit" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <div className="auth-footer">
          <ModeBadge />
        </div>
      </div>
    </main>
  );
}
