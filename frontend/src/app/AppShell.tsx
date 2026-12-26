import { useEffect, useRef } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { BrandMark, CustomersIcon, InventoryIcon, LogOutIcon, OrdersIcon, ReportsIcon } from '../components/Icons';
import { ModeBadge } from '../components/ModeBadge';
import { useAuth } from '../features/auth/AuthContext';
import { t } from '../strings/en';

const items = [
  { to: '/orders', label: t.nav.orders, Icon: OrdersIcon },
  { to: '/inventory', label: t.nav.inventory, Icon: InventoryIcon },
  { to: '/customers', label: t.nav.customers, Icon: CustomersIcon },
  { to: '/reports', label: t.nav.reports, Icon: ReportsIcon },
];

export function AppShell() {
  const { state, logout } = useAuth();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  const shopName = state.status === 'authed' ? state.shopName : t.appName;

  // After a route change move focus to the content so keyboard and screen-reader users start there.
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    main.current?.focus();
  }, [pathname]);

  return (
    <div className="shell">
      <a className="skip" href="#main">{t.skipToContent}</a>
      <header className="topbar">
        <div className="topbar-brand">
          <BrandMark size={26} />
          <span className="topbar-shop" dir="auto">{shopName}</span>
        </div>
        <div className="topbar-right">
          <ModeBadge />
          <button type="button" className="link logout-btn" onClick={logout}>
            <LogOutIcon size={16} />
            <span>Sign out</span>
          </button>
        </div>
      </header>
      <nav className="nav" aria-label="Main">
        <div className="nav-brand" aria-hidden="true">
          <BrandMark size={24} />
          <span>{t.appName}</span>
        </div>
        <div className="nav-items">
          {items.map(({ to, label, Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? 'active' : undefined)}>
              <Icon size={18} className="nav-icon" />
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
      <main ref={main} id="main" className="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
