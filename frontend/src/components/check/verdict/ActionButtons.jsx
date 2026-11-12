import { useCallback, useEffect, useRef, useState } from "react";
import Button from "../../common/Button.jsx";

const NOTICE_MS = 2200;

function DownloadIcon() {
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
      <path d="M12 3.5v11" />
      <path d="M7.5 10.5l4.5 4.5 4.5-4.5" />
      <path d="M4 15.5V20h16v-4.5" />
    </svg>
  );
}

function ShareIcon() {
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
      <circle cx="18" cy="5" r="2.8" />
      <circle cx="6" cy="12" r="2.8" />
      <circle cx="18" cy="19" r="2.8" />
      <path d="M8.5 10.6l7-4.2M8.5 13.4l7 4.2" />
    </svg>
  );
}

function RefreshIcon() {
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
      <path d="M20 12a8 8 0 1 1-2.7-6" />
      <path d="M20 3.5V9h-5.5" />
    </svg>
  );
}

function InfoIcon() {
  return (
    <svg
      className="actions__note-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5.5" />
      <path d="M12 7.6v.01" strokeWidth="2.4" />
    </svg>
  );
}

export default function ActionButtons({
  onDownload,
  onShare,
  onCheckAnother,
  downloading = false,
  disabled = false,
}) {
  const [notice, setNotice] = useState(null);
  const timerRef = useRef(null);
  const mountedRef = useRef(true);
  const counterRef = useRef(0);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      window.clearTimeout(timerRef.current);
    };
  }, []);

  const showNotice = useCallback((text, tone) => {
    window.clearTimeout(timerRef.current);
    counterRef.current += 1;
    setNotice({ id: counterRef.current, text, tone });
    timerRef.current = window.setTimeout(() => setNotice(null), NOTICE_MS);
  }, []);

  const handleDownload = useCallback(() => {
    if (typeof onDownload === "function") {
      onDownload();
    }
  }, [onDownload]);

  const handleCheckAnother = useCallback(() => {
    if (typeof onCheckAnother === "function") {
      onCheckAnother();
    }
  }, [onCheckAnother]);

  const handleShare = useCallback(async () => {
    if (typeof onShare !== "function") {
      return;
    }
    let outcome;
    try {
      outcome = await onShare();
    } catch {
      outcome = "failed";
    }
    if (!mountedRef.current) {
      return;
    }
    if (outcome === "copied") {
      showNotice("Copied", "ok");
    } else if (outcome === "failed") {
      showNotice("Could not share", "error");
    }
  }, [onShare, showNotice]);

  return (
    <div className="actions">
      <div className="actions__row">
        <Button
          variant="primary"
          icon={<DownloadIcon />}
          loading={downloading}
          disabled={disabled}
          fullWidth
          onClick={handleDownload}
          className="actions__button"
        >
          Download report
        </Button>
        <div className="actions__share">
          <Button
            variant="secondary"
            icon={<ShareIcon />}
            disabled={disabled}
            fullWidth
            onClick={handleShare}
            className="actions__button"
          >
            Share result
          </Button>
          <span className="actions__toast-region" role="status" aria-live="polite">
            {notice ? (
              <span key={notice.id} className={`actions__toast actions__toast--${notice.tone}`}>
                {notice.text}
              </span>
            ) : null}
          </span>
        </div>
        <Button
          variant="secondary"
          icon={<RefreshIcon />}
          disabled={disabled}
          fullWidth
          onClick={handleCheckAnother}
          className="actions__button"
        >
          Check another player
        </Button>
      </div>
      <p className="actions__note">
        <InfoIcon />
        <span>Indicative result based on stats patterns, not proof.</span>
      </p>
    </div>
  );
}