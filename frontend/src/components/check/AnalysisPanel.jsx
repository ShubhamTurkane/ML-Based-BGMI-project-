import { useId, useState } from "react";
import Button from "../common/Button.jsx";
import Panel from "../common/Panel.jsx";
import StatsReview from "./StatsReview.jsx";
import BehaviorRadar from "./charts/BehaviorRadar.jsx";
import KDTrendChart from "./charts/KDTrendChart.jsx";
import PlayerVsNormal from "./charts/PlayerVsNormal.jsx";
import VerdictCard from "./verdict/VerdictCard.jsx";
import WhyWeThinkSo from "./verdict/WhyWeThinkSo.jsx";
import ActionButtons from "./verdict/ActionButtons.jsx";
import { formatSeconds } from "../../utils/formatters.js";

const ERROR_TITLES = {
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
  ocr_failed: SCREENSHOT_TIP,
  invalid_image: "Make sure the file is a real screenshot and not damaged.",
  blank_image: "Make sure the file is a real screenshot and not damaged.",
};

const IMPUTED_LABELS = {
  wins: "Wins",
  top10: "Top 10",
  damage: "Damage",
  accuracy_pct: "Accuracy",
};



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

function EmptyState({ previewUrl }) {
  const [failed, setFailed] = useState(null);
  const preview = previewUrl && previewUrl !== failed;
  return (
    <div className="guide">
      {preview ? (
        <img src={previewUrl} alt="Selected stats screenshot" onError={() => setFailed(previewUrl)} />
      ) : (
        <div className="guide__example" aria-label="Example of the BGMI statistics screen">
          <div className="guide__heading">Statistics <span>Example</span></div>
          <dl>
            {[["Matches played", "120"], ["F/D ratio", "3.25"], ["Headshot rate", "14.5%"],
              ["Wins", "12"], ["Top 10", "52"], ["Avg damage", "472"],
              ["Accuracy", "16.2%"], ["Avg assists", "1.2"], ["Most finishes", "12"]]
              .map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}
          </dl>
        </div>
      )}
      <h3>{preview ? "Ready to scan" : "What to include"}</h3>
      <p>Capture the full Statistics tab. The model needs matches played, F/D or K/D, headshot rate, wins, Top 10, average damage, accuracy, average assists and most finishes.</p>
      <p>Choose the game mode shown in the screenshot before scanning.</p>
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
  const tip = ERROR_TIPS[error.code];

  return (
    <div className="fail">
      <span className="fail__icon">
        <WarningIcon />
      </span>
      <div className="fail__content">
        <h3 className="fail__title">{ERROR_TITLES[error.code] || "Analysis failed"}</h3>
        <p className="fail__message">{error.message}</p>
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
  if (meta.reviewed) notices.push("These stats were reviewed manually.");
  if (meta.model_source === "rule") {
    notices.push("A community rule triggered this verdict. The model was skipped. Check the numbers before drawing conclusions.");
  }
  if (meta.model_source === "trained") {
    notices.push("Scores come from simulated profiles. A screenshot alone cannot establish cheating.");
    if (meta.ratio_label === "K/D") notices.push("F/D checks are skipped for K/D screenshots.");
    if (result.stats.most_finishes == null || result.stats.accuracy_pct == null) {
      notices.push("Rules that need missing stats were skipped. You can add them using Edit stats.");
    }
  }
  if (result.verdict?.level !== "insufficient" && Array.isArray(meta.imputed_fields) && meta.imputed_fields.length > 0) {
    const names = meta.imputed_fields.map((field) => IMPUTED_LABELS[field] || field).join(", ");
    notices.push(`Missing stats were filled with typical values (${names}). Use Edit stats to add them.`);
  }
  return notices;
}

function ResultState({ result, onEdit, onDownload, onShare, onCheckAnother, downloading, actionError }) {
  const notices = noticesFor(result);
  const scored = result.meta.model_source === "trained";
  const hasTrend = result.kd_trend?.length === 7;

  return (
    <div key={result.analysis_id} className="analysis__result">
      <div className="edit-stats"><Button variant="link" onClick={onEdit}>Edit stats</Button></div>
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
      {scored && (
        <div className={hasTrend ? "analysis__row" : "analysis__row analysis__row--pair"}>
          <InnerPanel title="Stat overview">
            <BehaviorRadar data={result.radar} />
          </InnerPanel>
          {hasTrend && <InnerPanel title="K/D last 7 days">
            <KDTrendChart data={result.kd_trend} />
          </InnerPanel>}
          <InnerPanel title="Model comparison" className="inner--vs">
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
  if (stage === "review") return "Review your stats before continuing.";
  if (stage === "error" && error) {
    return error.message;
  }
  if (result && result.verdict) {
    const { verdict } = result;
    if (verdict.level === "insufficient") {
      return `Analysis complete. ${result.reasons?.[0]?.text || "More data is needed."}`;
    }
    if (verdict.confidence == null) return [verdict.title, verdict.message, ...result.reasons.map(r => r.text)].join(". ");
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
  onReview,
  onEdit,
  onCancelEdit,
  previewUrl,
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
  } else if (stage === "done" && result) {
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
  } else if (stage === "review" && error) {
    content = <StatsReview error={error} onReview={onReview} onRetry={onRetry}
      onCancelEdit={onCancelEdit} previewUrl={previewUrl} />;
  } else if (failed) {
    content = <ErrorState error={error} onRetry={onRetry} />;
  } else if (result) {
    content = (
      <ResultState
        onEdit={onEdit}
        result={result}
        onDownload={onDownload}
        onShare={onShare}
        onCheckAnother={onCheckAnother}
        downloading={downloading}
        actionError={actionError}
      />
    );
  } else {
    content = <EmptyState previewUrl={previewUrl} />;
  }

  const title = stage === "review" ? "Review stats" : stage === "idle" ? "Screenshot guide"
    : stage === "ready" ? "Preview" : "Stat analysis";

  return (
    <Panel title={title} headerRight={headerRight} className="analysis-panel">
      <p className="sr-only" role="status" aria-live="polite">
        {announcementFor({ stage, result, error, actionError })}
      </p>
      <div className="analysis">{content}</div>
    </Panel>
  );
}
