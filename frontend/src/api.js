// Talks to the backend (API Gateway -> Lambda).

import { API_URL } from "./config.js";

/** Today's date where the user is, as "2026-12-07" (Lambda's clock is UTC). */
function localToday() {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}

/**
 * Send a photo and a command; get back the text, the MP3 and the details.
 * `image` is a data URL: "data:image/jpeg;base64,...".
 */
export async function analyze(command, language, image) {
  const response = await fetch(API_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ command, language, image, today: localToday() }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.error || `HTTP ${response.status}`);
  }
  return body;
}
