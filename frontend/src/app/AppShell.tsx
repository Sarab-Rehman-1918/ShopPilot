import { useEffect, useRef } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { ModeBadge } from '../components/ModeBadge';
import { useAuth } from '../features/auth/AuthContext';
import { t } from '../strings/en';

const items = [
  { to: '/orders', label: t.nav.orders }, { to: '/inventory', label: t.nav.inventory },
  { to: '/customers', label: t.nav.customers }, { to: '/reports', label: t.nav.reports },
];

export function AppShell() {
  const { state, logout } = useAuth();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  // After a route change move focus to the content so keyboard and screen-reader users start there.
  useEffect(() => { if (first.current) { first.current = false; return; } main.current?.focus(); }, [pathname]);
  return (
    <div className="shell">
      <a className="skip" href="#main">{t.skipToContent}</a>
      <header className="topbar">
        <span>{state.status === 'authed' ? state.shopName : t.appName}</span>
        <ModeBadge />
        <button type="button" className="link" onClick={logout}>Sign out</button>
      </header>
      <nav className="nav" aria-label="Main">
        {items.map((i) => <NavLink key={i.to} to={i.to} className={({ isActive }) => (isActive ? 'active' : undefined)}>{i.label}</NavLink>)}
      </nav>
      <main ref={main} id="main" className="content" tabIndex={-1}><Outlet /></main>
    </div>
  );
}
