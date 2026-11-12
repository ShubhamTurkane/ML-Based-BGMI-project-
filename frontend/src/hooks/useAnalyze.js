import { useCallback, useEffect, useRef, useState } from "react";
import { analyzeImage, downloadReport } from "../api/client.js";
import {
  ACCEPTED_TYPES,
  DEFAULT_GAME_MODE,
  DEFAULT_PERSPECTIVE,
  DEFAULT_REGION,
  MAX_UPLOAD_MB,
} from "../utils/constants.js";
import { buildShareText, humanFileSize } from "../utils/formatters.js";

const BYTES_PER_MB = 1024 * 1024;
const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * BYTES_PER_MB;
const TIMER_INTERVAL_MS = 100;
const URL_REVOKE_DELAY_MS = 10000;
const EXTENSION_TYPES = { png: "image/png", jpg: "image/jpeg", jpeg: "image/jpeg" };
const SHARE_TITLE = "CheatCheck - BGMI result";

const NO_FILE_ERROR = {
  code: "invalid_request",
  message: "Choose a stats screenshot first.",
  missingFields: [],
  status: 0,
};

const NO_RESULT_ERROR = {
  code: "invalid_request",
  message: "There is no result to use yet.",
  missingFields: [],
  status: 0,
};

function typeFromName(name) {
  const extension = String(name || "").split(".").pop().toLowerCase();
  return EXTENSION_TYPES[extension] || "";
}

function clientError(code, message) {
  return { code, message, missingFields: [], status: 0 };
}

function fileProblem(file) {
  if (!file || typeof file.size !== "number") {
    return NO_FILE_ERROR;
  }
  const type = file.type || typeFromName(file.name);
  if (!ACCEPTED_TYPES.includes(type)) {
    return clientError("invalid_file_type", "Only PNG or JPG screenshots are supported.");
  }
  if (file.size === 0) {
    return clientError("invalid_image", "That file is empty. Choose another screenshot.");
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return clientError(
      "file_too_large",
      `That file is ${humanFileSize(file.size)}. The limit is ${MAX_UPLOAD_MB} MB.`
    );
  }
  return null;
}

function toAppError(error) {
  if (error && typeof error === "object" && typeof error.message === "string" && "code" in error) {
    return {
      code: String(error.code),
      message: error.message,
      missingFields: Array.isArray(error.missingFields) ? error.missingFields : [],
      status: typeof error.status === "number" ? error.status : 0,
    };
  }
  return clientError("internal_error", "Something went wrong. Please try again.");
}

function elapsedSince(start) {
  return Number(((performance.now() - start) / 1000).toFixed(1));
}

function safeId(value) {
  const cleaned = String(value || "").replace(/[^A-Za-z0-9]/g, "").slice(0, 32);
  return cleaned || "report";
}

function saveBlob(data, filename) {
  const blob = new Blob([data], { type: "application/pdf" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), URL_REVOKE_DELAY_MS);
}

function legacyCopy(text) {
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  let copied = false;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  area.remove();
  return copied;
}

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {
      return legacyCopy(text);
    }
  }
  return legacyCopy(text);
}

export default function useAnalyze() {
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [perspective, setPerspective] = useState(DEFAULT_PERSPECTIVE);
  const [gameMode, setGameMode] = useState(DEFAULT_GAME_MODE);
  const [region, setRegion] = useState(DEFAULT_REGION);
  const [stage, setStage] = useState("idle");
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [elapsed, setElapsed] = useState(0);
  const [isDownloading, setIsDownloading] = useState(false);

  const controllerRef = useRef(null);
  const requestIdRef = useRef(0);
  const timerRef = useRef(null);
  const startedRef = useRef(0);

  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return undefined;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  const stopTimer = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const startTimer = useCallback(() => {
    stopTimer();
    startedRef.current = performance.now();
    setElapsed(0);
    timerRef.current = window.setInterval(() => {
      setElapsed(elapsedSince(startedRef.current));
    }, TIMER_INTERVAL_MS);
  }, [stopTimer]);

  const finishTimer = useCallback(() => {
    stopTimer();
    setElapsed(elapsedSince(startedRef.current));
  }, [stopTimer]);

  const cancelInFlight = useCallback(() => {
    requestIdRef.current += 1;
    if (controllerRef.current) {
      controllerRef.current.abort();
      controllerRef.current = null;
    }
    stopTimer();
  }, [stopTimer]);

  useEffect(() => {
    return () => {
      requestIdRef.current += 1;
      if (controllerRef.current) {
        controllerRef.current.abort();
      }
      if (timerRef.current !== null) {
        window.clearInterval(timerRef.current);
      }
    };
  }, []);

  const selectFile = useCallback(
    (candidate) => {
      const problem = fileProblem(candidate);
      if (problem) {
        setError(problem);
        return false;
      }
      cancelInFlight();
      setFile(candidate);
      setResult(null);
      setError(null);
      setProgress(0);
      setElapsed(0);
      setStage("ready");
      return true;
    },
    [cancelInFlight]
  );

  const analyze = useCallback(
    async (fileOverride) => {
      const override = typeof File !== "undefined" && fileOverride instanceof File ? fileOverride : null;
      const target = override || file;
      const problem = target ? fileProblem(target) : NO_FILE_ERROR;
      if (problem) {
        setError(problem);
        return null;
      }
      if (override && override !== file) {
        setFile(override);
      }

      cancelInFlight();
      const controller = new AbortController();
      controllerRef.current = controller;
      const requestId = requestIdRef.current;

      setError(null);
      setResult(null);
      setProgress(0);
      setStage("uploading");
      startTimer();

      try {
        const data = await analyzeImage(
          target,
          { gameMode, region, perspective },
          {
            signal: controller.signal,
            onUploadProgress: (event) => {
              if (requestIdRef.current !== requestId) {
                return;
              }
              const total = event.total || target.size;
              const ratio = total ? Math.min(event.loaded / total, 1) : 0;
              setProgress(Math.round(ratio * 100));
              if (ratio >= 1) {
                setStage((current) => (current === "uploading" ? "analyzing" : current));
              }
            },
          }
        );
        if (requestIdRef.current !== requestId) {
          return null;
        }
        controllerRef.current = null;
        finishTimer();
        setResult(data);
        setProgress(100);
        setStage("done");
        return data;
      } catch (caught) {
        if (requestIdRef.current !== requestId) {
          return null;
        }
        controllerRef.current = null;
        finishTimer();
        const normalized = toAppError(caught);
        if (normalized.code === "cancelled") {
          setStage("ready");
          return null;
        }
        setError(normalized);
        setStage("error");
        return null;
      }
    },
    [file, gameMode, region, perspective, cancelInFlight, startTimer, finishTimer]
  );

  const reset = useCallback(() => {
    cancelInFlight();
    setFile(null);
    setResult(null);
    setError(null);
    setProgress(0);
    setElapsed(0);
    setStage("idle");
  }, [cancelInFlight]);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const download = useCallback(async () => {
    if (!result) {
      return { ok: false, error: NO_RESULT_ERROR };
    }
    setIsDownloading(true);
    try {
      const data = await downloadReport(result);
      saveBlob(data, `cheatcheck-report-${safeId(result.analysis_id)}.pdf`);
      return { ok: true, error: null };
    } catch (caught) {
      return { ok: false, error: toAppError(caught) };
    } finally {
      setIsDownloading(false);
    }
  }, [result]);

  const share = useCallback(async () => {
    const text = buildShareText(result);
    if (!text) {
      return "failed";
    }
    const payload = { title: SHARE_TITLE, text };
    const canShare =
      typeof navigator.share === "function" &&
      (typeof navigator.canShare !== "function" || navigator.canShare(payload));
    if (canShare) {
      try {
        await navigator.share(payload);
        return "shared";
      } catch (caught) {
        if (caught && caught.name === "AbortError") {
          return "cancelled";
        }
      }
    }
    const copied = await copyText(text);
    return copied ? "copied" : "failed";
  }, [result]);

  let currentStep = 1;
  if (stage === "done") {
    currentStep = 4;
  } else if (stage === "analyzing") {
    currentStep = 3;
  } else if (file) {
    currentStep = 2;
  }

  return {
    file,
    previewUrl,
    perspective,
    gameMode,
    region,
    stage,
    progress,
    result,
    error,
    elapsed,
    currentStep,
    isBusy: stage === "uploading" || stage === "analyzing",
    isDownloading,
    setPerspective,
    setGameMode,
    setRegion,
    selectFile,
    analyze,
    reset,
    clearError,
    download,
    share,
  };
}