import { forwardRef, useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import DropZone from "../common/DropZone.jsx";

function ImageIcon() {
  return (
    <svg
      viewBox="0 0 64 64"
      fill="none"
      stroke="currentColor"
      strokeWidth="3.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="8" y="12" width="48" height="40" rx="5" />
      <circle cx="22" cy="26" r="4" />
      <path d="M8 44l14-12 10 9 8-6 16 13" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M5.5 12.8l4.2 4.2L18.5 7.5" />
    </svg>
  );
}

function AlertIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="3"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M12 6v8" />
      <path d="M12 18.2v.01" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="20"
      height="20"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.6"
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

function statusOf(status) {
  if (status === "uploading" || status === "analyzing") {
    return { tone: "busy", label: "Analyzing screenshot" };
  }
  if (status === "review") return { tone: "review", label: "Stats ready for review" };
  if (status === "error") {
    return { tone: "error", label: "Analysis failed" };
  }
  return { tone: "ok", label: "Screenshot is valid" };
}

function Lightbox({ url, name, onClose }) {
  const closeRef = useRef(null);

  useEffect(() => {
    if (closeRef.current) {
      closeRef.current.focus();
    }
    const handleKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.key === "Tab") {
        event.preventDefault();
        if (closeRef.current) {
          closeRef.current.focus();
        }
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("keydown", handleKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [onClose]);

  return createPortal(
    <div className="lightbox" role="dialog" aria-modal="true" aria-label={`Preview of ${name}`} onClick={onClose}>
      <div className="lightbox__frame" onClick={(event) => event.stopPropagation()}>
        <button ref={closeRef} type="button" className="lightbox__close" onClick={onClose} aria-label="Close preview">
          <CloseIcon />
        </button>
        <img className="lightbox__image" src={url} alt={`Screenshot ${name}`} />
      </div>
    </div>,
    document.body
  );
}

const ScreenshotPreview = forwardRef(function ScreenshotPreview(
  { file = null, previewUrl = null, onReplace, status = "idle", error = null },
  ref
) {
  const [open, setOpen] = useState(false);
  const [failedUrl, setFailedUrl] = useState(null);
  const canPreview = previewUrl && failedUrl !== previewUrl;
  const thumbRef = useRef(null);
  const wasOpenRef = useRef(false);

  const busy = status === "uploading" || status === "analyzing";
  const message = typeof error === "string" ? error : error && error.message ? error.message : "";
  const state = statusOf(status);

  const closeLightbox = useCallback(() => {
    setOpen(false);
  }, []);

  useEffect(() => {
    if (wasOpenRef.current && !open && thumbRef.current) {
      thumbRef.current.focus();
    }
    wasOpenRef.current = open;
  }, [open]);

  useEffect(() => {
    if (!file || !previewUrl) {
      setOpen(false);
    }
  }, [file, previewUrl]);

  return (
    <div className="shot">
      {file ? (
        <div className="shot__row">
          <button
            ref={thumbRef}
            type="button"
            className="shot__thumb"
            onClick={() => setOpen(true)}
            disabled={!canPreview}
            aria-haspopup="dialog"
            aria-label={canPreview ? `Open preview of ${file.name}` : "Preview unavailable in this browser"}
          >
            {canPreview ? (
              <img className="shot__image" src={previewUrl} alt="" onError={() => setFailedUrl(previewUrl)} />
            ) : <ImageIcon />}
          </button>
          <span className="shot__name" title={file.name}>
            {file.name}
          </span>
          <span className={`shot__status shot__status--${state.tone}`} role="img" aria-label={state.label}>
            {state.tone === "ok" ? <CheckIcon /> : null}
            {state.tone === "review" ? <span>Review</span> : null}
            {state.tone === "error" ? <AlertIcon /> : null}
          </span>
        </div>
      ) : null}
      {file && message ? (
        <p className="shot__error" role="alert">
          {message}
        </p>
      ) : null}
      <div hidden={Boolean(file)}>
        <DropZone ref={ref} onFile={onReplace} error={file ? null : message} disabled={busy} />
      </div>
      {open && canPreview && file ? <Lightbox url={previewUrl} name={file.name} onClose={closeLightbox} /> : null}
    </div>
  );
});

export default ScreenshotPreview;
