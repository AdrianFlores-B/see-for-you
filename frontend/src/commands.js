// Voice commands: turn what the user said into an action.
//
// The browser's speech recognition gives us free text ("oye, ¿qué es esto?").
// We do not need to understand the whole sentence: finding a key word is
// enough, and it tolerates the small mistakes speech recognition makes.

/** "¿Qué es ESTO?" -> "que es esto" (lowercase, no accents, no punctuation). */
export function normalize(text) {
  return text
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "") // remove accents
    .replace(/[^a-z0-9 ]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

// Checked from top to bottom: the first rule with a matching word wins.
// More specific commands go first ("fecha" before the generic "que es").
const RULES = [
  { action: { type: "language", language: "en" }, words: ["ingles", "english"] },
  { action: { type: "language", language: "es" }, words: ["espanol", "spanish"] },
  { action: { type: "repeat" }, words: ["repite", "repetir", "otra vez", "repeat", "again"] },
  { action: { type: "help" }, words: ["ayuda", "help", "que puedo decir", "what can i say"] },
  {
    action: { type: "command", command: "read_date" },
    words: ["fecha", "caduc", "vence", "vencimiento", "date", "expir", "best before"],
  },
  {
    action: { type: "command", command: "check_fruit" },
    words: ["fruta", "verdura", "madur", "fruit", "vegetable", "ripe", "fresh",
            "esta bueno", "esta buena", "se puede comer", "can i eat"],
  },
  {
    action: { type: "command", command: "identify" },
    words: ["que es", "que tengo", "identifica", "what is", "what s", "whats", "identify"],
  },
];

/**
 * Find the action for what the user said, or null if we did not understand.
 * `heard` may contain several guesses from the recognizer, one per item.
 */
export function matchCommand(heard) {
  const guesses = (Array.isArray(heard) ? heard : [heard]).map(normalize);
  for (const rule of RULES) {
    for (const guess of guesses) {
      // Pad with spaces so "date" does not match inside "update".
      const padded = ` ${guess} `;
      if (rule.words.some((word) => padded.includes(` ${word}`))) {
        return rule.action;
      }
    }
  }
  return null;
}
