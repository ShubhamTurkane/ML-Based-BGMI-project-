import { useState } from "react";
import Button from "../common/Button.jsx";

function StatInput({ name, label, initial, required, min = 0, max, decimal, onChange }) {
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
        placeholder={required ? "Required" : "Optional"}
        defaultValue={initial ?? ""}
        onChange={onChange}
      />
    </label>
  );
}

export default function StatsReview({ error, onReview, onRetry }) {
  const stats = error.partialStats || {};
  const [matches, setMatches] = useState(stats.matches ?? "");
  const [ratio, setRatio] = useState(error.ratioLabel || "K/D");

  function submit(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const reviewed = {};
    for (const [key, value] of values) {
      if (value !== "") reviewed[key] = Number(value);
    }
    onReview({ stats: reviewed, ratio_label: ratio });
  }

  return (
    <form className="stats-review" onSubmit={submit}>
      <h3>Check your stats</h3>
      <p>Check the numbers against your screenshot and fill in any missing required values.</p>
      {error.retryReview && <p role="alert">{error.message}</p>}
      <label className="stats-review__ratio">
        Ratio shown in the screenshot
        <select value={ratio} onChange={(event) => setRatio(event.target.value)}>
          <option value="K/D">K/D Ratio</option>
          <option value="F/D">F/D Ratio</option>
        </select>
      </label>
      <div className="stats-review__fields">
        <StatInput name="matches" label="Matches played" initial={stats.matches} required
          min={1} max={200000} onChange={(event) => setMatches(event.target.value)} />
        <StatInput name="kd_ratio" label={`${ratio} ratio`} initial={stats.kd_ratio} required decimal max={100} />
        <StatInput name="headshot_pct" label="Headshot rate (%)" initial={stats.headshot_pct} required decimal max={100} />
        <StatInput name="wins" label="Wins" initial={stats.wins} max={matches || 200000} />
        <StatInput name="top10" label="Top 10" initial={stats.top10} max={matches || 200000} />
        <StatInput name="damage" label="Avg damage" initial={stats.damage} decimal max={5000} />
      </div>
      <div className="stats-review__actions">
        <Button type="submit">Analyze stats</Button>
        <Button variant="link" onClick={onRetry}>Try another screenshot</Button>
      </div>
    </form>
  );
}
