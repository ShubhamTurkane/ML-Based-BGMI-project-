function ImageIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="7" y="12" width="50" height="40" rx="4.5" />
      <circle cx="22" cy="26" r="4.2" />
      <path d="M8 46l15-13 11 9 8-6 15 12" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      strokeWidth="3.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="27" cy="27" r="17" />
      <path d="M39.5 39.5L56 56" />
    </svg>
  );
}

function DocumentIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M14 6h25l12 12v40H14z" />
      <path d="M39 6v12h12" />
      <path d="M23 30h10M23 40h22M23 49h22" />
      <path d="M22.5 30h.01" />
    </svg>
  );
}

const STEPS = [
  {
    key: "upload",
    number: "01",
    title: "Upload stats",
    text: "Take a full screenshot of the player’s Statistics tab in BGMI.",
    Icon: ImageIcon,
  },
  {
    key: "analyze",
    number: "02",
    title: "Scan & verify",
    text: "Check the numbers we read and correct any missing stats.",
    Icon: SearchIcon,
  },
  {
    key: "verdict",
    number: "03",
    title: "Review report",
    text: "See which stats stand out and download the breakdown as a PDF.",
    Icon: DocumentIcon,
  },
];

export default function HowItWorks() {
  return (
    <section id="how" className="how page">
      <h2 className="section-title">How it works</h2>
      <ol className="how__list">
        {STEPS.map(({ key, number, title, text, Icon }) => (
          <li key={key} className="how__step">
            <span className="how__icon">
              <Icon />
            </span>
            <div className="how__body">
              <div className="how__head">
                <span className="how__number">{number}</span>
                <h3 className="how__title">{title}</h3>
              </div>
              <p className="how__text">{text}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
