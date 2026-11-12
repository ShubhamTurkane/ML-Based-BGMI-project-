import { useCallback, useState } from "react";
import Button from "../common/Button.jsx";
import DropZone from "../common/DropZone.jsx";
import Panel from "../common/Panel.jsx";
import { MAX_UPLOAD_MB } from "../../utils/constants.js";

const ACCEPTED_TYPES = ["image/png", "image/jpeg", "image/jpg"];
const ACCEPTED_EXTENSIONS = [".png", ".jpg", ".jpeg"];
// Keep the Home card in sync with the backend limit (MAX_UPLOAD_MB = 8).
// The old hard-coded 10 MB let users pick a file the backend would refuse.
const MAX_FILE_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
const BYTES_PER_KB = 1024;
const BYTES_PER_MB = 1024 * 1024;
const EMPTY_MESSAGE = "Choose a screenshot first";

function ArrowIcon() {
  return (
    <svg
      className="upload__arrow"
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

function ImageIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="3" y="4.5" width="18" height="15" rx="2.5" />
      <circle cx="8.5" cy="10" r="1.6" />
      <path d="M3.5 17l5-4.5 4 3.5 3-2.5 5 4" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      width="18"
      height="18"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  );
}

function hasAcceptedExtension(name) {
  const lower = typeof name === "string" ? name.toLowerCase() : "";
  return ACCEPTED_EXTENSIONS.some((extension) => lower.endsWith(extension));
}

function hasAcceptedType(file) {
  const type = typeof file.type === "string" ? file.type.toLowerCase() : "";
  if (type) {
    return ACCEPTED_TYPES.includes(type);
  }
  return hasAcceptedExtension(file.name);
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "";
  }
  if (bytes >= BYTES_PER_MB) {
    return `${(bytes / BYTES_PER_MB).toFixed(1)} MB`;
  }
  return `${Math.max(1, Math.round(bytes / BYTES_PER_KB))} KB`;
}

function validateFile(file) {
  if (!file || typeof file !== "object" || typeof file.size !== "number") {
    return "That file could not be read.";
  }
  if (!hasAcceptedType(file)) {
    return "Only PNG or JPG screenshots are supported.";
  }
  if (file.size <= 0) {
    return "That file is empty.";
  }
  if (file.size > MAX_FILE_BYTES) {
    return `That file is too large. The limit is ${Math.round(MAX_FILE_BYTES / BYTES_PER_MB)} MB.`;
  }
  return null;
}

export default function UploadCard({ onAnalyze }) {
  const [file, setFile] = useState(null);
  const [message, setMessage] = useState(null);
  const [zoneKey, setZoneKey] = useState(0);
  const [shakeStep, setShakeStep] = useState(0);

  const handleFile = useCallback((selected) => {
    const problem = validateFile(selected);
    if (problem) {
      setMessage(problem);
      return;
    }
    setFile(selected);
    setMessage(null);
  }, []);

  const handleRemove = useCallback(() => {
    setFile(null);
    setMessage(null);
    setZoneKey((current) => current + 1);
  }, []);

  const handleAnalyze = useCallback(() => {
    if (!file) {
      setMessage(EMPTY_MESSAGE);
      setShakeStep((current) => current + 1);
      return;
    }
    if (typeof onAnalyze === "function") {
      onAnalyze(file);
    }
  }, [file, onAnalyze]);

  const zoneClasses = ["upload__zone"];
  if (message) {
    zoneClasses.push("upload__zone--invalid");
  }
  if (shakeStep > 0) {
    zoneClasses.push(shakeStep % 2 === 1 ? "upload__zone--shake-a" : "upload__zone--shake-b");
  }

  return (
    <Panel title="Upload player stats" className="upload-card">
      <div className="upload">
        <div className={zoneClasses.join(" ")}>
          <DropZone key={zoneKey} onFile={handleFile} error={null} />
        </div>
        {file ? (
          <div className="upload__chip">
            <span className="upload__chip-icon">
              <ImageIcon />
            </span>
            <span className="upload__chip-name" title={file.name}>
              {file.name}
            </span>
            <span className="upload__chip-size">{formatSize(file.size)}</span>
            <button
              type="button"
              className="upload__chip-remove"
              onClick={handleRemove}
              aria-label={`Remove ${file.name}`}
            >
              <CloseIcon />
            </button>
          </div>
        ) : null}
        <p className="upload__message" role="alert">
          {message}
        </p>
        <Button variant="primary" fullWidth className="upload__analyze" onClick={handleAnalyze}>
          Analyze
          <ArrowIcon />
        </Button>
      </div>
    </Panel>
  );
}