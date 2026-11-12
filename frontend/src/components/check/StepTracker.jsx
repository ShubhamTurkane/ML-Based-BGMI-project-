import { STEPS } from "../../utils/constants.js";

const STATE_TEXT = {
  done: "completed",
  current: "current step",
  upcoming: "not started",
};

function CheckIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M5.5 12.8l4.2 4.2L18.5 7.5" />
    </svg>
  );
}

function stateFor(number, current) {
  if (number < current) {
    return "done";
  }
  if (number === current) {
    return "current";
  }
  return "upcoming";
}

export default function StepTracker({ currentStep = 1 }) {
  const parsed = Math.round(Number(currentStep));
  const current = Math.min(Math.max(Number.isFinite(parsed) ? parsed : 1, 1), STEPS.length);

  return (
    <div className="steps">
      <ol className="steps__list" aria-label="Progress">
        {STEPS.map((label, index) => {
          const number = index + 1;
          const state = stateFor(number, current);
          const isLast = number === STEPS.length;
          const classes = ["steps__item", `steps__item--${state}`, isLast ? "steps__item--last" : ""]
            .filter(Boolean)
            .join(" ");

          return (
            <li key={label} className={classes} aria-current={state === "current" ? "step" : undefined}>
              <span className="steps__node">
                <span className="steps__circle" aria-hidden="true">
                  {state === "done" ? <CheckIcon /> : number}
                </span>
                <span className="steps__label">
                  {label}
                  <span className="sr-only"> ({STATE_TEXT[state]})</span>
                </span>
              </span>
              {isLast ? null : <span className="steps__line" aria-hidden="true" />}
            </li>
          );
        })}
      </ol>
    </div>
  );
}