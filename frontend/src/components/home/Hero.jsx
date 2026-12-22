import { useRef } from "react";
import PageBackground from "../layout/PageBackground.jsx";
import WhatThisToolDoes from "./WhatThisToolDoes.jsx";
import UploadCard from "./UploadCard.jsx";

export default function Hero({ onAnalyze }) {
  const sample = useRef(null);
  return (
    <section className="hero">
      <PageBackground />
      <div className="page hero__inner">
        <p className="eyebrow">Community fair play tool</p>
        <h1>BGMI Cheat <span>Detector</span></h1>
        <p className="hero__text">Scan a player’s stats screenshot for unusual patterns in aim, recoil and match results.</p>
        <UploadCard onAnalyze={onAnalyze} onSample={() => sample.current.showModal()} />
      </div>
      <dialog ref={sample} className="sample" aria-labelledby="sample-title">
        <form method="dialog"><button aria-label="Close sample">×</button></form>
        <WhatThisToolDoes />
      </dialog>
    </section>
  );
}
