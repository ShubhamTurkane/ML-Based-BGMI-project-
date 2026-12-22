import { useNavigate } from "react-router-dom";
import Hero from "../components/home/Hero.jsx";
import HowItWorks from "../components/home/HowItWorks.jsx";

const questions = [
  ["Which screenshot should I upload?", "Open the player’s BGMI profile and select Statistics. Capture the full screen in landscape with matches played, F/D or K/D, and headshot rate visible. Include wins, Top 10 and average damage for a more complete check."],
  ["What does the score mean?", "CheatCheck compares stats with simulated player profiles. The scores describe patterns in those examples. They cannot tell you the chance that a real player cheated. Reaction time and recoil control are estimates derived from the same stats."],
  ["Why did I get a request to review stats?", "Small digits and decimal points can be hard to read. Open the screenshot preview and fill in the highlighted fields. You can also edit the stats after a scan."],
  ["Why is there no result for some players?", "The model needs at least 20 matches. It also skips certain combinations of stats that are missing from its training data."],
];

export default function Home() {
  const navigate = useNavigate();
  return (
    <>
      <Hero onAnalyze={(file) => navigate("/check", { state: { file } })} />
      <HowItWorks />
      <section className="faq page" id="faq">
        <h2 className="section-title">FAQ</h2>
        <div>
          {questions.map(([title, answer]) => (
            <details key={title}>
              <summary>{title}</summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </section>
    </>
  );
}
