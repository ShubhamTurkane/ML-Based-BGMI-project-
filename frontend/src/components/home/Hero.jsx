import { useId } from "react";
import Button from "../common/Button.jsx";

function ArrowIcon() {
  return (
    <svg
      className="hero__arrow"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M4 12h15" />
      <path d="M13 5.5l6.5 6.5-6.5 6.5" />
    </svg>
  );
}

export default function Hero({ onCheckNow }) {
  const headingId = useId();

  const handleClick = () => {
    if (typeof onCheckNow === "function") {
      onCheckNow();
    }
  };

  return (
    <section className="hero" aria-labelledby={headingId}>
      <div className="hero__inner">
        <h1 id={headingId} className="hero__title">
          <span className="hero__line hero__line--white">
            <span className="hero__slashes" aria-hidden="true">
              <span />
              <span />
              <span />
            </span>
            Scan with AI.
          </span>{" "}
          <span className="hero__line hero__line--yellow">Catch the cheater.</span>
        </h1>
        <p className="hero__text">
          <span className="hero__text-line">
            Upload a screenshot of any player&rsquo;s stats and get an
          </span>{" "}
          <span className="hero__text-line">instant fair-play analysis.</span>
        </p>
        <Button variant="primary" className="hero__cta" onClick={handleClick}>
          Check now
          <ArrowIcon />
        </Button>
      </div>
    </section>
  );
}