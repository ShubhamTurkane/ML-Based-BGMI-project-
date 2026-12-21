import { useId } from "react";
import Button from "../common/Button.jsx";
import Panel from "../common/Panel.jsx";
import BehaviorRadar from "./charts/BehaviorRadar.jsx";
import KDTrendChart from "./charts/KDTrendChart.jsx";
import PlayerVsNormal from "./charts/PlayerVsNormal.jsx";
import VerdictCard from "./verdict/VerdictCard.jsx";
import WhyWeThinkSo from "./verdict/WhyWeThinkSo.jsx";
import ActionButtons from "./verdict/ActionButtons.jsx";
import { formatSeconds } from "../../utils/formatters.js";

const FIELD_LABELS = {
  matches: "Matches",
  kd_ratio: "K/D ratio",
  headshot_pct: "Headshot %",
  wins: "Wins",
  top10: "Top 10",
  damage: "Damage",
};

const ERROR_TITLES = {
  insufficient_stats: "Not enough stats found",
  ocr_failed: "Could not read the screenshot",
  invalid_image: "Image problem",
  blank_image: "That image is blank",
  invalid_file_type: "Unsupported file",
  file_too_large: "File too large",
  rate_limited: "Slow down a little",
  timeout: "Analysis timed out",
  network_error: "Server unreachable",
};

const SCREENSHOT_TIP = "Use a sharp, uncropped screenshot of the full stats screen.";

const ERROR_TIPS = {
  insufficient_stats: SCREENSHOT_TIP,
  ocr_failed: SCREENSHOT_TIP,
  invalid_image: "Make sure the file is a real screenshot and not damaged.",
  blank_image: "Make sure the file is a real screenshot and not damaged.",
};

const IMPUTED_LABELS = {
  wins: "Wins",
  top10: "Top 10",
  damage: "Damage",
};

const RING_LEVELS = [80, 60, 40, 20];

function WarningIcon() {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <path d="M32 7 L60 56 H4 Z" fill="none" stroke="currentColor" strokeWidth="4" strokeLinejoin="round" />
      <path d="M32 23 V39" fill="none" stroke="currentColor" strokeWidth="5" strokeLinecap="round" />
      <circle cx="32" cy="47" r="3" fill="currentColor" />
    </svg>
  );
}

function UploadIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
    >
      <path d="M12 16V4" />
      <path d="M7 9l5-5 5 5" />
      <path d="M4 15.5V20h16v-4.5" />
    </svg>
  );
}

function ringPoints(radius) {
  return Array.from({ length: 5 }, (_, index) => {
    const angle = ((-90 + 72 * index) * Math.PI) / 180;
    return `${(100 + radius * Math.cos(angle)).toFixed(1)},${(100 + radius * Math.sin(angle)).toFixed(1)}`;
  }).join(" ");
}

function RadarOutline() {
  const rim = ringPoints(RING_LEVELS[0]).split(" ");
  return (
    <svg className="empty__radar" viewBox="0 0 200 200" aria-hidden="true" focusable="false">
      {RING_LEVELS.map((radius) => (
        <polygon key={radius} className="empty__ring" points={ringPoints(radius)} />
      ))}
      {rim.map((point) => {
        const [x, y] = point.split(",");
        return <line key={point} className="empty__axis" x1="100" y1="100" x2={x} y2={y} />;
      })}
    </svg>
  );
}

function InnerPanel({ title, className = "", children }) {
  const id = useId();
  const classes = ["inner", className].filter(Boolean).join(" ");

  return (
    <section className={classes} aria-labelledby={id}>
      <h3 id={id} className="inner__title">
        {title}
      </h3>
      <div className="inner__body">{children}</div>
    </section>
  );
}

function EmptyState() {
  return (
    <div className="empty">
      <RadarOutline />
      <p className="empty__title">Upload a screenshot to see the AI analysis</p>
      <p className="empty__hint">Add a BGMI stats screenshot, then press Analyze.</p>
    </div>
  );
}

function LoadingState({ stage }) {
  const text = stage === "uploading" ? "Uploading screenshot..." : "Reading stats and scoring...";

  return (
    <div className="skeleton" aria-busy="true">
      <span className="skeleton__scan" aria-hidden="true" />
      <p className="skeleton__status">{text}</p>
      <div className="skeleton__block skeleton__block--verdict" aria-hidden="true" />
      <div className="analysis__row" aria-hidden="true">
        <div className="skeleton__block skeleton__block--inner" />
        <div className="skeleton__block skeleton__block--inner" />
        <div className="skeleton__block skeleton__block--inner" />
      </div>
      <div className="skeleton__block skeleton__block--strip" aria-hidden="true" />
      <div className="skeleton__block skeleton__block--actions" aria-hidden="true" />
    </div>
  );
}

function ErrorState({ error, onRetry }) {
  const missing = Array.isArray(error.missingFields) ? error.missingFields : [];
  const showMissing = error.code === "insufficient_stats" && missing.length > 0;
  const tip = ERROR_TIPS[error.code];

  return (
    <div className="fail">
      <span className="fail__icon">
        <WarningIcon />
      </span>
      <div className="fail__content">
        <h3 className="fail__title">{ERROR_TITLES[error.code] || "Analysis failed"}</h3>
        <p className="fail__message">{error.message}</p>
        {showMissing ? (
          <div className="fail__missing">
            <p className="fail__missing-label">Could not find:</p>
            <ul className="fail__chips">
              {missing.map((field) => (
                <li key={field} className="fail__chip">
                  {FIELD_LABELS[field] || field}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
        {tip ? <p className="fail__tip">{tip}</p> : null}
        <Button variant="primary" icon={<UploadIcon />} onClick={onRetry}>
          Try another screenshot
        </Button>
      </div>
    </div>
  );
}

function noticesFor(result) {
  const meta = result.meta || {};
  const notices = [];
  if (result.verdict?.level !== "insufficient") {
    notices.push(meta.model_source === "trained"
      ? "This model was trained on simulated stats. A screenshot alone cannot establish cheating."
      : "The trained model is unavailable. This estimate uses simplified rules.");
  }
  if (Array.isArray(meta.imputed_fields) && meta.imputed_fields.length > 0) {
    const names = meta.imputed_fields.map((field) => IMPUTED_LABELS[field] || field).join(", ");
    notices.push(`Not found in the screenshot: ${names}. Typical values were used instead.`);
  }
  return notices;
}

function ResultState({ result, onDownload, onShare, onCheckAnother, downloading, actionError }) {
  const notices = noticesFor(result);
  const insufficient = Boolean(result.verdict) && result.verdict.level === "insufficient";

  return (
    <div key={result.analysis_id} className="analysis__result">
      <VerdictCard verdict={result.verdict} probabilities={result.probabilities} />
      {notices.length > 0 ? (
        <ul className="analysis__notices">
          {notices.map((notice) => (
            <li key={notice} className="analysis__notice">
              {notice}
            </li>
          ))}
        </ul>
      ) : null}
      {insufficient ? null : (
        <div className="analysis__row">
          <InnerPanel title="Player behavior overview">
            <BehaviorRadar data={result.radar} />
          </InnerPanel>
          <InnerPanel title="K/D last 7 days">
            <KDTrendChart data={result.kd_trend} />
          </InnerPanel>
          <InnerPanel title="Player vs normal" className="inner--vs">
            <PlayerVsNormal items={result.comparison} />
          </InnerPanel>
        </div>
      )}
      <WhyWeThinkSo reasons={result.reasons} />
      <ActionButtons
        onDownload={onDownload}
        onShare={onShare}
        onCheckAnother={onCheckAnother}
        downloading={downloading}
      />
      {actionError ? <p className="analysis__action-error">{actionError}</p> : null}
    </div>
  );
}

function announcementFor({ stage, result, error, actionError }) {
  if (actionError) {
    return actionError;
  }
  if (stage === "uploading") {
    return "Uploading screenshot.";
  }
  if (stage === "analyzing") {
    return "Reading stats and scoring.";
  }
  if (stage === "error" && error) {
    return error.message;
  }
  if (result && result.verdict) {
    const { verdict } = result;
    if (verdict.level === "insufficient") {
      return `Analysis complete. ${result.reasons?.[0]?.text || "More data is needed."}`;
    }
    const headline = verdict.level === "clean" ? verdict.title : `${verdict.title}: ${verdict.label}`;
    return `Analysis complete. ${headline}. Model score ${Math.round(verdict.confidence)} percent.`;
  }
  return "";
}

export default function AnalysisPanel({
  stage = "idle",
  result = null,
  error = null,
  elapsed = 0,
  onDownload,
  onShare,
  onCheckAnother,
  onRetry,
  downloading = false,
  actionError = null,
}) {
  const busy = stage === "uploading" || stage === "analyzing";
  const failed = stage === "error" && Boolean(error);

  let headerRight = null;
  if (busy) {
    headerRight = (
      <span className="scan-time scan-time--busy">
        <span className="scan-time__dot" aria-hidden="true" />
        Scanning... {formatSeconds(elapsed)}
      </span>
    );
  } else if (result && !failed) {
    headerRight = (
      <span className="scan-time">
        <span className="scan-time__dot" aria-hidden="true" />
        Scanned in {formatSeconds(result.scan_time_seconds)}
      </span>
    );
  }

  let content;
  if (busy) {
    content = <LoadingState stage={stage} />;
  } else if (failed) {
    content = <ErrorState error={error} onRetry={onRetry} />;
  } else if (result) {
    content = (
      <ResultState
        result={result}
        onDownload={onDownload}
        onShare={onShare}
        onCheckAnother={onCheckAnother}
        downloading={downloading}
        actionError={actionError}
      />
    );
  } else {
    content = <EmptyState />;
  }

  return (
    <Panel title="AI Analysis" headerRight={headerRight} className="analysis-panel">
      <p className="sr-only" role="status" aria-live="polite">
        {announcementFor({ stage, result, error, actionError })}
      </p>
      <div className="analysis">{content}</div>
    </Panel>
  );
}
