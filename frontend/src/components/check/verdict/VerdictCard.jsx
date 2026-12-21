import CheatProbabilities from "./CheatProbabilities.jsx";
import { clamp, formatPercent, verdictTone } from "../../../utils/formatters.js";

const LONG_LABEL_LENGTH = 8;
const INSUFFICIENT_MESSAGE = "Insufficient data for a reliable check.";

function WarningIcon() {
  return (
    <svg className="verdict-icon" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <path className="verdict-icon__shape" d="M32 7 L60 56 H4 Z" />
      <path className="verdict-icon__mark" d="M32 23 V39" />
      <circle className="verdict-icon__dot" cx="32" cy="47" r="3" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg className="verdict-icon" viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <circle className="verdict-icon__shape" cx="32" cy="32" r="27" />
      <path className="verdict-icon__mark" d="M20 33 L29 42 L45 24" />
    </svg>
  );
}

export default function VerdictCard({ verdict, probabilities, compact = false, tone }) {
  if (!verdict) {
    return null;
  }

  const isInsufficient = verdict.level === "insufficient";
  const isClean = verdict.level === "clean";
  const titleOnly = isClean || isInsufficient;
  const color = isInsufficient ? "amber" : verdictTone(verdict.level);
  const confidence = clamp(verdict.confidence, 0, 100);
  const confidenceText = formatPercent(confidence, 0);
  const probabilityTone = tone === "yellow" || tone === "red" ? tone : compact ? "yellow" : "red";
  const Icon = isClean ? CheckIcon : WarningIcon;
  const headline = titleOnly ? verdict.title : `${verdict.title}: ${verdict.label}`;
  const bigLabel = titleOnly ? verdict.title : verdict.label;
  const classes = [
    "verdict-card",
    compact ? "verdict-card--compact" : "verdict-card--wide",
    `verdict-card--${color}`,
  ].join(" ");
  const labelClass =
    bigLabel.length > LONG_LABEL_LENGTH
      ? "verdict-card__label verdict-card__label--long"
      : "verdict-card__label";

  if (isInsufficient) {
    const message = (
      <p className="verdict-card__confidence">
        <span className="verdict-card__confidence-label">{INSUFFICIENT_MESSAGE}</span>
      </p>
    );

    if (compact) {
      return (
        <section className={classes} aria-label="Final verdict">
          <h3 className="verdict-card__heading">Final verdict</h3>
          <div className="verdict-card__badge">
            <span className="verdict-card__badge-icon">
              <Icon />
            </span>
            <span className="verdict-card__badge-text">{headline}</span>
          </div>
          {message}
        </section>
      );
    }

    return (
      <section className={classes} aria-label="Verdict">
        <div className="verdict-card__surface">
          <div className="verdict-card__grid">
            <div className="verdict-card__zone verdict-card__zone--lead">
              <span className="verdict-card__icon">
                <Icon />
              </span>
              <div className="verdict-card__headline">
                <p className={labelClass}>{bigLabel}</p>
              </div>
            </div>
            <div className="verdict-card__zone verdict-card__zone--meter">{message}</div>
          </div>
        </div>
      </section>
    );
  }

  const meter = (
    <div
      className="verdict-card__meter"
      role="progressbar"
      aria-label="Model score"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(confidence)}
    >
      <div key={confidence} className="verdict-card__meter-fill" style={{ width: `${confidence}%` }} />
    </div>
  );

  const confidenceLine = (
    <p className="verdict-card__confidence">
      <span className="verdict-card__confidence-label">Model score</span>{" "}
      <strong className="verdict-card__confidence-value">{confidenceText}</strong>
    </p>
  );

  if (compact) {
    return (
      <section className={classes} aria-label="Final verdict">
        <h3 className="verdict-card__heading">Final verdict</h3>
        <div className="verdict-card__badge">
          <span className="verdict-card__badge-icon">
            <Icon />
          </span>
          <span className="verdict-card__badge-text">{headline}</span>
        </div>
        {confidenceLine}
        {meter}
        <CheatProbabilities probabilities={probabilities} tone={probabilityTone} />
      </section>
    );
  }

  return (
    <section className={classes} aria-label="Verdict">
      <div className="verdict-card__surface">
        <div className="verdict-card__grid">
          <div className="verdict-card__zone verdict-card__zone--lead">
            <span className="verdict-card__icon">
              <Icon />
            </span>
            <div className="verdict-card__headline">
              {titleOnly ? null : <p className="verdict-card__title">{verdict.title}:</p>}
              <p className={labelClass}>{bigLabel}</p>
            </div>
          </div>
          <div className="verdict-card__zone verdict-card__zone--meter">
            {confidenceLine}
            {meter}
          </div>
          <div className="verdict-card__zone verdict-card__zone--probs">
            <CheatProbabilities probabilities={probabilities} tone={probabilityTone} />
          </div>
        </div>
      </div>
    </section>
  );
}
