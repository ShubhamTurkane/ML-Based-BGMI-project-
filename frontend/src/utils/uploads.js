import { MAX_UPLOAD_MB } from "./constants.js";
import { humanFileSize } from "./formatters.js";

// Windows may leave the MIME type empty for formats such as HEIC and TIFF.
// The server identifies the actual image from its bytes.
export const IMAGE_ACCEPT = "image/*,.heic,.heif,.avif,.tif,.tiff,.jfif,.jp2,.psd,.tga,.qoi,.ppm,.pgm,.pnm";

export function fileProblem(file) {
  const problem = (code, message) => ({ code, message, missingFields: [], status: 0 });
  if (!file || !Number.isFinite(file.size)) {
    return problem("invalid_request", "Choose a stats screenshot first.");
  }
  const type = (file.type || "").split(";")[0].trim().toLowerCase();
  if (type && type !== "application/octet-stream" && !type.startsWith("image/")) {
    return problem("invalid_file_type", "Choose an image of the stats screen.");
  }
  if (file.size <= 0) {
    return problem("invalid_image", "That file is empty. Choose another screenshot.");
  }
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
    return problem("file_too_large", `That file is ${humanFileSize(file.size)}. The limit is ${MAX_UPLOAD_MB} MB.`);
  }
  return null;
}

// Leave room for multipart headers under Vercel's default request body limit.
// Smaller files and dedicated API deployments always get the original bytes.
export async function prepareUpload(file, serverless) {
  const limit = 4 * 1024 * 1024;
  if (!serverless || file.size <= limit) return file;
  let bitmap;
  try {
    bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 2000 / Math.max(bitmap.width, bitmap.height));
    if (bitmap.width > 8000 || bitmap.height > 8000) {
      throw new Error("Image exceeds the dimension limit.");
    }
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const context = canvas.getContext("2d");
    context.fillStyle = "white";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
    if (blob && blob.size <= limit) {
      return new File([blob], file.name, { type: blob.type });
    }
  } catch {
    // Some browsers cannot decode HEIF or TIFF. Let the server try the original.
  } finally {
    bitmap?.close();
  }
  return file;
}
