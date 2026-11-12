import { Link, NavLink, useLocation } from "react-router-dom";

function linkClass({ isActive }) {
  return isActive ? "navbar__link navbar__link--active" : "navbar__link";
}

export default function Navbar() {
  const { pathname } = useLocation();
  const isHome = pathname === "/";

  return (
    <header className="navbar">
      <div className="navbar__inner">
        <Link to="/" className="navbar__brand" aria-label="CheatCheck BGMI home">
          <span className="logo-badge" aria-hidden="true">
            <span className="logo-badge__main">BGMI</span>
            <span className="logo-badge__sub">KRAFTON</span>
          </span>
        </Link>
        <span className="navbar__divider" aria-hidden="true" />
        {isHome ? (
          <>
            <span className="navbar__wordmark">CHEATCHECK</span>
            <span className="navbar__divider" aria-hidden="true" />
          </>
        ) : null}
        <nav className="navbar__links" aria-label="Primary">
          <NavLink to="/" end className={linkClass}>
            HOME
          </NavLink>
          <NavLink to="/check" className={linkClass}>
            CHECK PLAYER
          </NavLink>
        </nav>
      </div>
    </header>
  );
}