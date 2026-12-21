import { describeError } from '../../lib/errors';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { ApiError, setUnauthorizedHandler } from '../../api/http';
import { fetchMe, login as apiLogin } from '../../api/services';
import { clearSession, loadSession, saveSession } from './sessionStorageAdapter';

type AuthState =
  | { status: 'loading' } | { status: 'anon' } | { status: 'error'; message: string }
  | { status: 'authed'; userName: string; shopName: string };
type Ctx = { state: AuthState; login: (phone: string, password: string) => Promise<void>; logout: () => void; retry: () => void };
const AuthCtx = createContext<Ctx | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [state, setState] = useState<AuthState>(() => (loadSession() ? { status: 'loading' } : { status: 'anon' }));

  const logout = useCallback(() => {
    clearSession();
    qc.clear(); // no data from one shop may linger for the next login
    setState({ status: 'anon' });
  }, [qc]);

  const restore = useCallback(async () => {
    if (!loadSession()) return setState({ status: 'anon' });
    setState({ status: 'loading' });
    try {
      const me = await fetchMe();
      setState({ status: 'authed', userName: me.user.name, shopName: me.shop.name });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) logout();
      else setState({ status: 'error', message: describeError(e, 'restore your session') });
    }
  }, [logout]);

  useEffect(() => {
    setUnauthorizedHandler(logout);
    void restore();
    return () => setUnauthorizedHandler(null);
  }, [logout, restore]);

  const login = useCallback(async (phone: string, password: string) => {
    const r = await apiLogin(phone, password);
    saveSession(r.access_token, r.expires_in);
    setState({ status: 'authed', userName: r.user.name, shopName: r.shop.name });
  }, []);

  const value = useMemo(() => ({ state, login, logout, retry: () => void restore() }), [state, login, logout, restore]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthCtx);
  if (!c) throw new Error('useAuth must be used inside AuthProvider');
  return c;
}
