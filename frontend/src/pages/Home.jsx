import { useCallback } from "react";
import { useNavigate } from "react-router-dom";
import Hero from "../components/home/Hero.jsx";
import UploadCard from "../components/home/UploadCard.jsx";
import WhatThisToolDoes from "../components/home/WhatThisToolDoes.jsx";
import HowItWorks from "../components/home/HowItWorks.jsx";

export default function Home() {
  const navigate = useNavigate();

  const handleCheckNow = useCallback(() => {
    navigate("/check");
  }, [navigate]);

  const handleAnalyze = useCallback(
    (file) => {
      navigate("/check", { state: { file } });
    },
    [navigate]
  );

  return (
    <div className="page home">
      <Hero onCheckNow={handleCheckNow} />
      <div className="home__row">
        <UploadCard onAnalyze={handleAnalyze} />
        <WhatThisToolDoes />
      </div>
      <HowItWorks />
    </div>
  );
}