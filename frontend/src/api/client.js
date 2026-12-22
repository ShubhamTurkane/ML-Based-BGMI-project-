import axios from "axios";
import { reviewFields, validAnalysis } from "./analysis.js";
import { prepareUpload } from "../utils/uploads.js";

const REQUEST_TIMEOUT_MS = 60000;

const STATUS_CODES = {
  400: "invalid_image",
  413: "file_too_large",
  415: "invalid_file_type",
  422: "invalid_request",
  429: "rate_limited",
};

const STATUS_MESSAGES = {
  400: "That image could not be processed. Try another screenshot.",
  413: "That file is too large. Try a smaller screenshot.",
  404: "The analysis API is missing from this deployment. Check the backend configuration.",
  415: "Choose a readable image of the stats screen.",
  422: "We could not read enough stats from that screenshot.",
  429: "Too many requests. Please wait a minute and try again.",
  502: "The analysis server is unavailable. Please retry in a moment.",
  503: "The analysis server is starting. Please retry in a moment.",
  504: "The analysis server took too long. Retry with a smaller image.",
};

const FALLBACK_MESSAGE = "Something went wrong on our side. Please try again.";
const TIMEOUT_MESSAGE = "The server took too long to respond. Please try again.";
const NETWORK_MESSAGE = "Cannot reach the analysis API. Check the server connection and retry.";

const http = axios.create({
  baseURL: __API_ORIGIN__,
  timeout: REQUEST_TIMEOUT_MS,
});

function buildError(code, message, missingFields, status) {
  return { code, message, missingFields, status };
}

async function readErrorBody(data) {
  if (typeof Blob !== "undefined" && data instanceof Blob) {
    try {
      return JSON.parse(await data.text());
    } catch {
      return null;
    }
  }
  if (typeof data === "string") {
    try {
      return JSON.parse(data);
    } catch {
      return null;
    }
  }
  return data && typeof data === "object" ? data : null;
}

async function normalizeError(error) {
  if (axios.isCancel(error)) {
    return buildError("cancelled", "The request was cancelled.", [], 0);
  }

  if (error && error.response) {
    const status = error.response.status;
    const body = await readErrorBody(error.response.data);
    const detail = body ? body.detail : null;
    if (detail && typeof detail === "object" && !Array.isArray(detail) && typeof detail.code === "string") {
      const missing = Array.isArray(detail.missing_fields) ? detail.missing_fields.map(String) : [];
      const message =
        typeof detail.message === "string" && detail.message
          ? detail.message
          : STATUS_MESSAGES[status] || FALLBACK_MESSAGE;
      return {
        ...buildError(detail.code, message, missing, status),
        ...(detail.code === "insufficient_stats" ? reviewFields(detail) : {}),
      };
    }
    return buildError(
      STATUS_CODES[status] || "internal_error",
      STATUS_MESSAGES[status] || FALLBACK_MESSAGE,
      [],
      status
    );
  }

  if (error && (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT")) {
    return buildError("timeout", TIMEOUT_MESSAGE, [], 0);
  }

  return buildError("network_error", NETWORK_MESSAGE, [], 0);
}

http.interceptors.response.use(
  (response) => response,
  async (error) => {
    const normalized = await normalizeError(error);
    return Promise.reject(normalized);
  }
);

let lastVerdictMessage = "";

export async function analyzeImage(file, options = {}, request = {}) {
  const { gameMode, region, perspective } = options;
  const { signal, onUploadProgress, review } = request;
  const fields = { game_mode: gameMode, region, perspective, previous_message: lastVerdictMessage };
  let response;
  if (review) {
    response = await http.post("/api/review", {
      ...fields, ...review, filename: file.name,
    }, { signal });
  } else {
    const body = new FormData();
    const upload = await prepareUpload(file, !__API_ORIGIN__ && import.meta.env.PROD);
    body.append("file", upload, upload.name);
    for (const [name, value] of Object.entries(fields)) {
      if (value) body.append(name, value);
    }
    response = await http.post("/api/analyze", body, { signal, onUploadProgress });
  }
  if (!validAnalysis(response.data)) {
    const message = response.data?.analysis_id
      ? "The server returned an incomplete analysis. Retry the scan."
      : STATUS_MESSAGES[404];
    throw buildError("internal_error", message, [], response.status);
  }
  lastVerdictMessage = response.data.verdict.message;
  return response.data;
}

export async function downloadReport(analysis) {
  const response = await http.post("/api/report", analysis, {
    responseType: "blob",
    headers: { "Content-Type": "application/json" },
  });
  if (!response.data?.type?.startsWith("application/pdf")) {
    throw buildError("internal_error", STATUS_MESSAGES[404], [], response.status);
  }
  return response.data;
}
