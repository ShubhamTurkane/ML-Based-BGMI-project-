import { useNavigate } from "react-router-dom";
import Hero from "../components/home/Hero.jsx";
import HowItWorks from "../components/home/HowItWorks.jsx";

const questions = [
  ["Which screenshot should I upload?", "Open the player’s BGMI profile and select Statistics. Capture the full screen in landscape with matches played, F/D or K/D, and headshot rate visible. Include accuracy, most finishes, average assists, wins, Top 10 and average damage when available."],
  ["What does the score mean?", "CheatCheck compares stats with simulated player profiles. The scores describe patterns in those examples. They cannot tell you the chance that a real player cheated. A clean score is 100 minus the highest category score."],
  ["Which community rules apply?", "At 20 matches, F/D of 35 or 80 finishes in one match triggers a flag. Accuracy of 30% counts from 25 matches. Headshots of 40% count from 51 matches. Each cutoff includes higher values. These are community estimates."],
  ["Why did I get a request to review stats?", "Small digits and decimal points can be hard to read. Open the screenshot preview and fill in the highlighted fields. You can also edit the stats after a scan."],
  ["Why is there no result for some players?", "Players need 20 matches. A community rule can then trigger a verdict without a model score. Check any flagged values for OCR errors."],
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
