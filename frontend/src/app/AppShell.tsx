import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  BrandMark,
  CloseIcon,
  CustomersIcon,
  InventoryIcon,
  LogOutIcon,
  MenuIcon,
  OrdersIcon,
  ReportsIcon,
} from '../components/Icons';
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
  const [drawerOpen, setDrawerOpen] = useState(false);
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  const shopName = state.status === 'authed' ? state.shopName : t.appName;

  // Close tablet drawer on route change and move focus to main content for keyboard / screen-reader users.
  useEffect(() => {
    setDrawerOpen(false);
    if (first.current) {
      first.current = false;
      return;
    }
    main.current?.focus();
  }, [pathname]);

  // Allow Escape to close the tablet navigation drawer.
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setDrawerOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [drawerOpen]);

  return (
    <div className="shell">
      <a className="skip" href="#main">{t.skipToContent}</a>

      <header className="topbar">
        <div className="topbar-row">
          <div className="topbar-brand">
            <button
              type="button"
              className="drawer-toggle"
              aria-label="Open navigation menu"
              aria-expanded={drawerOpen}
              aria-controls="main-nav"
              onClick={() => setDrawerOpen(true)}
            >
              <MenuIcon size={20} />
            </button>
            <BrandMark size={30} className="topbar-logo" />
            <span className="topbar-shop" dir="auto">{shopName}</span>
          </div>
          <div className="topbar-actions">
            <div className="topbar-mode-inline">
              <ModeBadge />
            </div>
            <button type="button" className="link logout-btn" onClick={logout} aria-label="Sign out">
              <LogOutIcon size={16} />
              <span className="logout-label">Sign out</span>
            </button>
          </div>
        </div>
        <div className="topbar-env-strip">
          <ModeBadge />
        </div>
      </header>

      {drawerOpen && (
        <div
          className="nav-backdrop"
          aria-hidden="true"
          onClick={() => setDrawerOpen(false)}
        />
      )}

      <nav
        id="main-nav"
        className={`nav${drawerOpen ? ' is-open' : ''}`}
        aria-label="Main"
      >
        <div className="nav-head">
          <div className="nav-brand">
            <BrandMark size={36} />
            <div className="nav-brand-text">
              <span className="nav-brand-name">{t.appName}</span>
              <span className="nav-brand-sub">Shop dashboard</span>
            </div>
          </div>
          <button
            type="button"
            className="drawer-close"
            aria-label="Close navigation menu"
            onClick={() => setDrawerOpen(false)}
          >
            <CloseIcon size={20} />
          </button>
        </div>

        <p className="nav-section-label" aria-hidden="true">Workspace</p>

        <div className="nav-items">
          {items.map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              onClick={() => setDrawerOpen(false)}
              className={({ isActive }) => (isActive ? 'active' : undefined)}
            >
              <Icon size={18} className="nav-icon" />
              <span className="nav-label">{label}</span>
            </NavLink>
          ))}
        </div>

        <div className="nav-footer">
          <div className="nav-shop-card">
            <span className="nav-footer-label">Active shop</span>
            <p className="nav-footer-shop" dir="auto">{shopName}</p>
          </div>
        </div>
      </nav>

      <main ref={main} id="main" className="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
