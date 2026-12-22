import { useEffect } from "react";
import { HashRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import Navbar from "./components/layout/Navbar.jsx";
import Home from "./pages/Home.jsx";
import CheckPlayer from "./pages/CheckPlayer.jsx";

function Shell() {
  const { pathname, hash } = useLocation();

  useEffect(() => {
    const section = hash && document.getElementById(hash.slice(1));
    if (section) section.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [pathname, hash]);

  return (
    <div className="app">
      <Navbar />
      <main>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/check" element={<CheckPlayer />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="footer">
        <strong>CheatCheck</strong>
        <p>Independent community tool. Unaffiliated with BGMI or KRAFTON. A stats check cannot prove cheating.</p>
      </footer>
    </div>
  );
}

export default function App() {
  return <HashRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><Shell /></HashRouter>;
}
