import BehaviorRadar from "../check/charts/BehaviorRadar.jsx";
import VerdictCard from "../check/verdict/VerdictCard.jsx";
import { DEMO_ANALYSIS } from "../../utils/constants.js";

export default function WhatThisToolDoes() {
  return (
    <>
      <h2 id="sample-title">Sample report</h2>
      <p>Illustrative stats from a fictional player. Scores alone cannot establish cheating.</p>
      <div className="sample__report">
        <BehaviorRadar data={DEMO_ANALYSIS.radar} compact />
        <VerdictCard verdict={DEMO_ANALYSIS.verdict} probabilities={DEMO_ANALYSIS.probabilities} compact tone="yellow" />
      </div>
    </>
  );
}
