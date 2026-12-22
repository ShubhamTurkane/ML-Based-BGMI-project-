import { useState } from "react";
import Button from "../common/Button.jsx";

function StatInput({ name, label, initial, required, min = 0, max, decimal, onChange, flagged }) {
  return (
    <label>
      {label}
      <input
        type="number"
        name={name}
        inputMode={decimal ? "decimal" : "numeric"}
        step={decimal ? "any" : 1}
        min={min}
        max={max}
        required={required}
        data-check={flagged || undefined}
        placeholder={required ? "Required" : "Optional"}
        defaultValue={initial ?? ""}
        onChange={onChange}
      />
    </label>
  );
}

export default function StatsReview({ error, onReview, onRetry, onCancelEdit, previewUrl }) {
  const stats = error.partialStats || {};
  const [matches, setMatches] = useState(stats.matches ?? "");
  const [ratio, setRatio] = useState(error.ratioLabel || "K/D");

  const [top10, setTop10] = useState(stats.top10 ?? "");
  const [previewFailed, setPreviewFailed] = useState(false);
  const labels = { matches: "matches played", kd_ratio: ratio + " ratio", headshot_pct: "headshot rate",
    accuracy_pct: "accuracy", avg_assists: "average assists", most_finishes: "most finishes",
    wins: "wins", top10: "Top 10", damage: "average damage" };
  const flagged = (name) => error.missingFields?.includes(name);
  const missing = Object.keys(labels).filter((key) => flagged(key) ||
    (["matches", "kd_ratio", "headshot_pct"].includes(key) && stats[key] == null));
  const winLimit = Math.min(matches || 200000, top10 === "" ? 200000 : Number(top10));

  function submit(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const reviewed = {};
    for (const [key, value] of values) {
      if (key === "ar_play") reviewed.ar_play = true;
      else if (value !== "") reviewed[key] = Number(value);
    }
    onReview({ stats: reviewed, ratio_label: ratio, percentage_unit: "percent" });
  }

  return (
    <form className="stats-review" onSubmit={submit}>
      {error.retryReview ? <p role="alert">{error.message}</p> : missing.length ? (
        <p role="status">We couldn’t verify <strong>{new Intl.ListFormat("en").format(missing.map(key => labels[key]))}</strong>. Check the highlighted fields against the screenshot. You can leave optional fields blank.</p>
      ) : <p>Check each number against the screenshot. You can leave optional stats blank.</p>}
      {previewUrl && !previewFailed && (
        <details className="stats-review__image">
          <summary>View screenshot</summary>
          <img src={previewUrl} alt="Original stats for comparison" onError={() => setPreviewFailed(true)} />
        </details>
      )}
      <label className="stats-review__ratio">
        Ratio shown in the screenshot
        <select value={ratio} onChange={(event) => setRatio(event.target.value)}>
          <option value="K/D">K/D Ratio</option>
          <option value="F/D">F/D Ratio</option>
        </select>
      </label>
      <div className="stats-review__fields">
        <StatInput name="matches" label="Matches played" initial={stats.matches} required
          min={0} max={200000} onChange={(event) => setMatches(event.target.value)} />
        <StatInput name="kd_ratio" label={`${ratio} ratio`} initial={stats.kd_ratio} flagged={missing.includes("kd_ratio")} decimal max={100} />
        <StatInput name="headshot_pct" label="Headshot rate (%)" initial={stats.headshot_pct} flagged={missing.includes("headshot_pct")} decimal max={100} />
        <StatInput name="wins" label="Wins" initial={stats.wins} max={winLimit} flagged={flagged("wins")} />
        <StatInput name="top10" label="Top 10" initial={stats.top10} max={matches || 200000}
          flagged={flagged("top10")} onChange={(event) => setTop10(event.target.value)} />
        <StatInput name="damage" label="Avg damage" initial={stats.damage} decimal max={5000}
          flagged={flagged("damage")} />
        <StatInput name="accuracy_pct" label="Accuracy (%)" initial={stats.accuracy_pct}
          flagged={flagged("accuracy_pct")} decimal max={100} />
        <StatInput name="avg_assists" label="Avg assists" initial={stats.avg_assists}
          flagged={flagged("avg_assists")} decimal max={100} />
        <StatInput name="most_finishes" label="Most finishes" initial={stats.most_finishes}
          flagged={flagged("most_finishes")} max={10000} />
      </div>
      <p className="stats-review__hint">Model scoring needs a ratio and headshot rate. Enter 15.8 for 15.8%. Use the single-match record for most finishes.</p>
      <label className="stats-review__ar">
        <input type="checkbox" name="ar_play" defaultChecked={Boolean(stats.ar_play)} />
        These stats reflect sustained assault rifle play
      </label>
      <div className="stats-review__actions">
        <Button type="submit">Analyze stats</Button>
        {error.editing ? <Button variant="link" onClick={onCancelEdit}>Cancel</Button>
          : <Button variant="link" onClick={onRetry}>Try another screenshot</Button>}
      </div>
    </form>
  );
}
