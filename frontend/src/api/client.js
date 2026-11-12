import axios from "axios";
import { API_BASE_URL } from "../utils/constants.js";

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
  415: "Only PNG or JPG screenshots are supported.",
  422: "We could not read enough stats from that screenshot.",
  429: "Too many requests. Please wait a minute and try again.",
};

const FALLBACK_MESSAGE = "Something went wrong on our side. Please try again.";
const TIMEOUT_MESSAGE = "The server took too long to respond. Please try again.";
const NETWORK_MESSAGE = "Cannot reach the server. Check your connection and try again.";

const http = axios.create({
  baseURL: API_BASE_URL,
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
      return buildError(detail.code, message, missing, status);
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

export async function analyzeImage(file, options = {}, request = {}) {
  const { gameMode, region, perspective } = options;
  const { signal, onUploadProgress } = request;
  const body = new FormData();
  body.append("file", file, file.name);
  if (gameMode) {
    body.append("game_mode", gameMode);
  }
  if (region) {
    body.append("region", region);
  }
  if (perspective) {
    body.append("perspective", perspective);
  }
  const response = await http.post("/api/analyze", body, { signal, onUploadProgress });
  return response.data;
}

export async function downloadReport(analysis) {
  const response = await http.post("/api/report", analysis, {
    responseType: "blob",
    headers: { "Content-Type": "application/json" },
  });
  return response.data;
}