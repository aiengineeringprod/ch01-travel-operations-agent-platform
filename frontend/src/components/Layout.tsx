import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router';
import { DOMAIN_NAV, KB_NAV } from '../nav';
import { useAuth } from '../api/auth';

export function Sidebar() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="nav-toggle"
        aria-expanded={open}
        aria-controls="main-nav"
        onClick={() => setOpen((v) => !v)}
      >
        Menu
      </button>
      <nav aria-label="Main navigation" id="main-nav" className={open ? 'sidebar open' : 'sidebar'}>
        <div className="brand">Travel Ops</div>
        <ul className="nav-list">
          {DOMAIN_NAV.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} end={item.to === '/'} onClick={() => setOpen(false)}>
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
        <h2 className="nav-section">Knowledge Base</h2>
        <ul className="nav-list" aria-label="Knowledge Base">
          {KB_NAV.map((item) => (
            <li key={item.to}>
              <NavLink to={item.to} onClick={() => setOpen(false)}>
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}

export function Layout() {
  const { me, signOut } = useAuth();
  const location = useLocation();
  return (
    <div className="app-shell">
      <Sidebar />
      <div className="main-column">
        <header className="topbar">
          <span className="muted">
            {me ? `${me.display_name} (${me.role})` : 'Not signed in'}
          </span>
          {me && (
            <button type="button" className="btn btn-ghost" onClick={signOut}>
              Sign out
            </button>
          )}
        </header>
        <main className="content" id="content">
          <div className="page-fade" key={location.pathname}>
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
