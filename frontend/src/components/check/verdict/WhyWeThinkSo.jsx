import { useId } from "react";

const MAX_REASONS = 3;

function CrosshairIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="16" cy="16" r="8.5" />
      <circle cx="16" cy="16" r="1.6" />
      <path d="M16 3v6M16 23v6M3 16h6M23 16h6" />
    </svg>
  );
}

function BoltIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M18.5 3L7 18.5h8L13 29l12-16h-8z" />
    </svg>
  );
}

function TrendIcon() {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M5 28V20h5v8M13 28V15h5v13M21 28V10h5v18" />
      <path d="M5 12l8-5 5 3 9-7" />
      <path d="M22 3h5v5" />
    </svg>
  );
}

const ICONS = {
  crosshair: CrosshairIcon,
  bolt: BoltIcon,
  trend: TrendIcon,
};

export default function WhyWeThinkSo({ reasons }) {
  const headingId = useId();
  const items = Array.isArray(reasons)
    ? reasons.filter((reason) => reason && reason.text).slice(0, MAX_REASONS)
    : [];

  return (
    <section className="why" aria-labelledby={headingId}>
      <div className="why__strip">
        <h3 id={headingId} className="why__label">
          Why we think so
        </h3>
        {items.length > 0 ? (
          <ul className="why__list">
            {items.map((reason, index) => {
              const Icon = ICONS[reason.icon] || CrosshairIcon;
              return (
                <li key={reason.key || index} className="why__item">
                  <span className="why__icon">
                    <Icon />
                  </span>
                  <span className="why__text">{reason.text}</span>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="why__empty">No indicators were reported.</p>
        )}
      </div>
    </section>
  );
}