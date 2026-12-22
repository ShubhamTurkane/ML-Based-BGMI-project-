import { useState } from "react";
import { Link, useLocation } from "react-router-dom";

const sections = [["", "Home"], ["#how", "How it works"], ["#faq", "FAQ"]];

export default function Navbar() {
  const { pathname, hash } = useLocation();
  const [open, setOpen] = useState(false);

  return (
    <header className="navbar" onKeyDown={(e) => e.key === "Escape" && setOpen(false)}>
      <Link to="/" className="brand" onClick={() => setOpen(false)} aria-label="CheatCheck home">
        <svg width="40" height="44" viewBox="0 0 40 44" fill="none" aria-hidden="true">
          <path fill="currentColor" d="M1 2h38v8l-5 5V7H6v17l14 12 14-12v-3l5-5v10L20 43 1 26z" />
          <path fill="var(--color-yellow)" d="m9 19 4-4 7 7L35 7l4 4-19 19z" />
        </svg>
        <span>Cheat<span>Check</span></span>
      </Link>
      <nav className="navbar__links" id="navigation" aria-label="Primary" data-open={open}>
        {sections.map(([anchor, label]) => (
          <Link key={label} to={"/" + anchor} onClick={() => setOpen(false)}
            aria-current={pathname === "/" && hash === anchor ? "page" : undefined}>
            {label}
          </Link>
        ))}
      </nav>
      <Link to="/check" className="navbar__cta" onClick={() => {
        setOpen(false);
        if (pathname === "/check") window.scrollTo(0, 0);
      }}>
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <circle cx="12" cy="12" r="8"/><path d="M12 0v7m0 10v7M0 12h7m10 0h7"/><circle cx="12" cy="12" r="1"/>
        </svg>
        Check player
      </Link>
      <button className="navbar__menu" aria-controls="navigation" aria-expanded={open}
        aria-label="Navigation menu" onClick={() => setOpen(!open)}>
        <svg width="25" height="25" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d={open ? "M4 4l16 16M20 4L4 20" : "M2 5h20M2 12h20M2 19h20"} />
        </svg>
      </button>
    </header>
  );
}
