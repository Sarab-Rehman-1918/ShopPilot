import { useState, type FormEvent } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ApiError } from '../../api/http';
import { ModeBadge } from '../../components/ModeBadge';
import { describeError } from '../../lib/errors';
import { apiMode } from '../../lib/mode';
import { Field } from '../../components/Field';
import { useAuth } from './AuthContext';

export function LoginPage() {
  const { state, login } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/orders';
  const [phone, setPhone] = useState('');
  const [password, setPassword] = useState('');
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
      setError(err instanceof ApiError && err.status === 401 ? `Wrong phone or password.${apiMode().kind === 'mock' ? ' Mock mode: use the sample account from the README.' : ''}` : describeError(err, 'sign in'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <ModeBadge />
      <h1>Sign in</h1>
      <form onSubmit={onSubmit} noValidate>
        <Field id="phone" label="Phone number (with +92)" type="tel" autoComplete="username" value={phone} onChange={(e) => setPhone(e.target.value)} />
        <Field id="password" label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <p role="alert" className="err">{error}</p>}
        <button className="btn" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </main>
  );
}
