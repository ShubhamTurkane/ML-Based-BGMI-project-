import { forwardRef, useCallback, useEffect, useId, useImperativeHandle, useRef, useState } from "react";
import { MAX_UPLOAD_MB } from "../../utils/constants.js";
import { IMAGE_ACCEPT } from "../../utils/uploads.js";
import { humanFileSize } from "../../utils/formatters.js";

function CloudUploadIcon() {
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
      <path d="M18 46h-1a11 11 0 0 1-1.6-21.9A15 15 0 0 1 45 20.5 12.5 12.5 0 0 1 46 46h-1" />
      <path d="M32 54V30" />
      <path d="M23 38l9-9 9 9" />
    </svg>
  );
}

function ImageCheckIcon() {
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
      <rect x="8" y="12" width="48" height="40" rx="5" />
      <circle cx="22" cy="26" r="4" />
      <path d="M8 44l14-12 10 9 8-6 16 13" />
    </svg>
  );
}

function hasFiles(event) {
  const types = event.dataTransfer && event.dataTransfer.types;
  return Boolean(types) && Array.from(types).includes("Files");
}

function imageFromClipboard(event) {
  const items = event.clipboardData && event.clipboardData.items;
  if (!items) {
    return null;
  }
  for (const item of Array.from(items)) {
    if (item.kind === "file" && item.type.startsWith("image/")) {
      const blob = item.getAsFile();
      if (blob) {
        return new File([blob], blob.name || "pasted-screenshot", { type: blob.type });
      }
    }
  }
  return null;
}

const DropZone = forwardRef(function DropZone(
  { onFile, file = null, error = null, compact = false, disabled = false, inline = false, prompt },
  ref
) {
  const inputRef = useRef(null);
  const onFileRef = useRef(onFile);
  const errorId = useId();
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    onFileRef.current = onFile;
  }, [onFile]);

  const deliver = useCallback((candidate) => {
    if (candidate && typeof onFileRef.current === "function") {
      onFileRef.current(candidate);
    }
  }, []);

  const openPicker = useCallback(() => {
    if (!disabled && inputRef.current) {
      inputRef.current.click();
    }
  }, [disabled]);

  useImperativeHandle(ref, () => ({ openPicker }), [openPicker]);

  useEffect(() => {
    if (disabled) {
      return undefined;
    }
    const handlePaste = (event) => {
      const image = imageFromClipboard(event);
      if (!image) {
        return;
      }
      event.preventDefault();
      deliver(image);
    };
    document.addEventListener("paste", handlePaste);
    return () => document.removeEventListener("paste", handlePaste);
  }, [disabled, deliver]);

  const handleChange = (event) => {
    const selected = event.target.files && event.target.files[0];
    event.target.value = "";
    deliver(selected);
  };

  const handleKeyDown = (event) => {
    if (event.target !== event.currentTarget) {
      return;
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openPicker();
    }
  };

  const handleDragEnter = (event) => {
    if (disabled || !hasFiles(event)) {
      return;
    }
    event.preventDefault();
    setDragging(true);
  };

  const handleDragOver = (event) => {
    if (disabled || !hasFiles(event)) {
      return;
    }
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
    setDragging(true);
  };

  const handleDragLeave = (event) => {
    if (event.currentTarget.contains(event.relatedTarget)) {
      return;
    }
    setDragging(false);
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setDragging(false);
    if (disabled) {
      return;
    }
    const dropped = event.dataTransfer.files && event.dataTransfer.files[0];
    deliver(dropped);
  };

  useEffect(() => {
    if (!inline || disabled) return;
    function hover(event) {
      if (!hasFiles(event)) return;
      event.preventDefault();
      setDragging(true);
    }
    function leave(event) {
      if (!event.relatedTarget) setDragging(false);
    }
    function drop(event) {
      setDragging(false);
      if (event.defaultPrevented || !hasFiles(event)) return;
      event.preventDefault();
      deliver(event.dataTransfer.files[0]);
    }
    window.addEventListener("dragover", hover);
    window.addEventListener("dragleave", leave);
    window.addEventListener("drop", drop);
    return () => {
      window.removeEventListener("dragover", hover);
      window.removeEventListener("dragleave", leave);
      window.removeEventListener("drop", drop);
    };
  }, [inline, disabled, deliver]);

  const message = typeof error === "string" ? error : error && error.message ? error.message : "";

  const classes = [
    "dropzone",
    inline ? "dropzone--inline" : "",
    compact ? "dropzone--compact" : "",
    dragging ? "dropzone--active" : "",
    disabled ? "dropzone--disabled" : "",
    file ? "dropzone--has-file" : "",
    message ? "dropzone--invalid" : "",
  ]
    .filter(Boolean)
    .join(" ");

  let hint = "";
  if (file) {
    hint = `${humanFileSize(file.size)} - click, drop or paste to replace`;
  } else if (compact) {
    hint = "Click to browse or paste with Ctrl+V";
  }

  const label = file
    ? `Selected screenshot ${file.name}. Activate to choose a different one.`
    : "Upload a stats screenshot. Drop an image, click to browse, or paste from the clipboard.";

  return (
    <div className="dropzone-wrap">
      <div
        className={classes}
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label={label}
        aria-disabled={disabled}
        aria-describedby={message ? errorId : undefined}
        onClick={openPicker}
        onKeyDown={handleKeyDown}
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <input
          ref={inputRef}
          className="dropzone__input"
          type="file"
          accept={IMAGE_ACCEPT}
          tabIndex={-1}
          disabled={disabled}
          aria-hidden="true"
          onChange={handleChange}
          onClick={(event) => event.stopPropagation()}
        />
        {inline ? <span>{dragging ? "Drop screenshot to select" : prompt}</span> : <>
          <span className="dropzone__icon">{file ? <ImageCheckIcon /> : <CloudUploadIcon />}</span>
          <span className="dropzone__text">
            <span className="dropzone__title">{file ? file.name : "Drop your stats screenshot here"}</span>
            {hint ? <span className="dropzone__hint">{hint}</span> : null}
          </span>
          <span className="dropzone__chips" aria-hidden="true">
            <span className="dropzone__chip">Images</span>
            <span className="dropzone__chip">Up to {MAX_UPLOAD_MB} MB</span>
          </span>
        </>}
      </div>
      {message ? (
        <p id={errorId} className="dropzone__error" role="alert">
          {message}
        </p>
      ) : null}
    </div>
  );
});

export default DropZone;
