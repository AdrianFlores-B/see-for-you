import { describe, expect, it } from "vitest";
import { matchCommand, normalize } from "./commands.js";

describe("normalize", () => {
  it("removes accents, punctuation and capitals", () => {
    expect(normalize("¿Qué es ESTO?")).toBe("que es esto");
  });
});

describe("matchCommand", () => {
  it.each([
    ["¿Qué es esto?", "identify"],
    ["oye, dime qué es", "identify"],
    ["what is this", "identify"],
    ["what's this", "identify"],
    ["lee la fecha", "read_date"],
    ["¿cuándo caduca?", "read_date"],
    ["read the expiration date", "read_date"],
    ["¿esta fruta está buena?", "check_fruit"],
    ["is this fruit good", "check_fruit"],
    ["¿se puede comer?", "check_fruit"],
  ])("%s -> %s", (said, command) => {
    expect(matchCommand(said)).toEqual({ type: "command", command });
  });

  it("prefers the specific command when two could match", () => {
    // "qué fecha es" contains "que ... es" but the user wants the date.
    expect(matchCommand("qué fecha tiene esto")).toEqual({ type: "command", command: "read_date" });
  });

  it("understands repeat, help and language changes", () => {
    expect(matchCommand("repite por favor")).toEqual({ type: "repeat" });
    expect(matchCommand("ayuda")).toEqual({ type: "help" });
    expect(matchCommand("cambia a inglés")).toEqual({ type: "language", language: "en" });
    expect(matchCommand("switch to Spanish")).toEqual({ type: "language", language: "es" });
  });

  it("tries every guess from the recognizer", () => {
    expect(matchCommand(["k s esto", "qué es esto"])).toEqual({ type: "command", command: "identify" });
  });

  it("returns null when it does not understand", () => {
    expect(matchCommand("hola buenos días")).toBeNull();
    expect(matchCommand("update my profile")).toBeNull(); // "date" inside "update"
  });
});
