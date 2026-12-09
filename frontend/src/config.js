// Address of the backend (the "ApiUrl" printed by `sam deploy`).
// It is not a secret: every visitor's browser has to know it.
// To use another backend, create a file frontend/.env.local with:
//   VITE_API_URL=https://....amazonaws.com/analyze
export const API_URL =
  import.meta.env.VITE_API_URL ||
  "https://x5x9ixqv1l.execute-api.us-east-1.amazonaws.com/analyze";

// Longest side of the photo we send, in pixels. Small text needs more
// detail, so the date command sends a bigger photo.
export const PHOTO_SIZE = { identify: 1024, read_date: 1600, check_fruit: 1024 };
