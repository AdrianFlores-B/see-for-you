// The whole screen.
//
// How one question travels through the app:
//   voice or button -> runCommand() -> photo from the camera -> analyze() (AWS)
//   -> the answer is shown and spoken (Polly's MP3).
//
// `status` says what the app is doing right now:
//   idle -> listening -> capturing -> thinking -> speaking -> idle

import { useEffect, useRef, useState } from "react";
import Answer from "./Answer.jsx";
import { analyze } from "./api.js";
import { fileToJpeg, useCamera } from "./camera.js";
import { matchCommand } from "./commands.js";
import { PHOTO_SIZE } from "./config.js";
import { TEXT } from "./i18n.js";
import { useInstall } from "./install.js";
import { beep, canListen, listen, playMp3, speak, stopSound, unlockSound } from "./speech.js";

const COMMANDS = [
  { id: "identify", key: "1", icon: "🔍" },
  { id: "read_date", key: "2", icon: "📅" },
  { id: "check_fruit", key: "3", icon: "🍎" },
];

const isPhone = window.matchMedia("(pointer: coarse)").matches;
const firstLanguage = navigator.language?.startsWith("en") ? "en" : "es";

export default function App() {
  // ----- state: what the screen shows -----
  const [language, setLanguage] = useState(firstLanguage);
  const [started, setStarted] = useState(false);
  const [status, setStatus] = useState("idle");
  // Hands-free = always listening. Phones beep every time they start
  // listening, so there it starts turned off (tap the camera to speak).
  const [handsFree, setHandsFree] = useState(canListen && !isPhone);
  const [heard, setHeard] = useState("");     // what the recognizer understood
  const [message, setMessage] = useState(""); // help or error text
  const [answer, setAnswer] = useState(null); // last answer from the backend
  const [picked, setPicked] = useState(null); // a photo chosen from the files

  const camera = useCamera();
  const { canInstall, install } = useInstall();
  const t = TEXT[language];

  // ----- refs: values that must not redraw the screen -----
  const statusNow = useRef("idle"); // same as `status`, readable at any moment
  const turn = useRef(0);           // number of the action in progress
  const listener = useRef(null);    // the recognizer, while it is listening
  const quickFails = useRef(0);     // listening attempts that ended at once
  const fileInput = useRef(null);
  const latest = useRef({});        // the newest version of the functions below

  function changeStatus(next) {
    statusNow.current = next;
    setStatus(next);
  }

  /** While the photo is being taken or analyzed, other actions must wait. */
  const working = () => ["capturing", "thinking"].includes(statusNow.current);

  /**
   * Every action (a command, help, listening...) takes a new turn number.
   * Starting one silences and cancels the previous action; when the old
   * action wakes up after an `await`, it sees that the number changed and stops.
   */
  function newTurn() {
    stopSound();
    listener.current?.stop();
    listener.current = null;
    turn.current += 1;
    return turn.current;
  }

  // ------------------------------------------------------------ speaking

  /** Say one of the app's own messages (help, errors) and show it. */
  async function say(text, inLanguage = language) {
    const mine = newTurn();
    setMessage(text);
    changeStatus("speaking");
    await speak(text, TEXT[inLanguage].speechLang);
    if (mine === turn.current) changeStatus("idle");
  }

  /** Play Polly's MP3; if that fails, the browser's voice reads the text. */
  async function playAnswer(result) {
    try {
      await playMp3(result.audio.base64);
    } catch {
      await speak(result.text, TEXT[result.language].speechLang);
    }
  }

  // ------------------------------------------------------------ commands

  async function takePhoto(size) {
    try {
      if (picked) return await fileToJpeg(picked.file, size);
      if (camera.state === "on") return camera.capture(size);
    } catch {
      // fall through: no photo
    }
    return null;
  }

  /** The heart of the app: photo -> AWS -> answer. */
  async function runCommand(command) {
    if (working()) return;
    const mine = newTurn();
    changeStatus("capturing");
    setMessage("");

    const photo = await takePhoto(PHOTO_SIZE[command]);
    if (!photo) {
      beep.error();
      return say(t.errorCamera);
    }
    beep.photo();
    navigator.vibrate?.(60);

    changeStatus("thinking");
    const ticking = setInterval(beep.thinking, 1000);
    let result;
    try {
      result = await analyze(command, language, photo);
    } catch (error) {
      console.error(error);
      beep.error();
      // fetch() throws TypeError when it cannot reach the server at all.
      return say(error instanceof TypeError ? t.errorNetwork : t.errorServer);
    } finally {
      clearInterval(ticking);
    }

    const full = { ...result, photo };
    setAnswer(full);
    changeStatus("speaking");
    await playAnswer(full);
    if (mine === turn.current) changeStatus("idle");
  }

  async function repeat() {
    if (working()) return;
    if (!answer) return say(t.nothingToRepeat);
    const mine = newTurn();
    setMessage("");
    changeStatus("speaking");
    await playAnswer(answer);
    if (mine === turn.current) changeStatus("idle");
  }

  function help() {
    if (!working()) say(t.help);
  }

  function changeLanguage(next) {
    if (working()) return;
    setLanguage(next);
    say(TEXT[next].switchedLanguage, next);
  }

  /** Do what the voice command asked. */
  function act(action) {
    if (action.type === "command") runCommand(action.command);
    if (action.type === "repeat") repeat();
    if (action.type === "help") help();
    if (action.type === "language") changeLanguage(action.language);
  }

  // ------------------------------------------------------------ listening

  /**
   * Listen for one sentence and act on it.
   * `quiet` is the hands-free mode: no beep, and no complaint when the
   * words are not a command (people also talk to each other).
   */
  async function hear(quiet) {
    const mine = newTurn();
    changeStatus("listening");
    if (!quiet) beep.listening();
    const startedAt = Date.now();

    let guesses;
    try {
      listener.current = listen(t.speechLang);
      guesses = await listener.current.promise;
    } catch {
      if (mine !== turn.current) return;
      setHandsFree(false);
      return say(t.errorMic);
    }
    if (mine !== turn.current) return; // another action took over
    listener.current = null;
    changeStatus("idle");

    if (guesses.length === 0) {
      // Recognition that ends at once, again and again, is not working
      // (no internet, or the browser has no speech service): stop trying.
      quickFails.current = Date.now() - startedAt < 800 ? quickFails.current + 1 : 0;
      if (quickFails.current >= 3) {
        quickFails.current = 0;
        setHandsFree(false);
        return say(t.talkOff);
      }
      return;
    }
    quickFails.current = 0;
    setHeard(guesses[0]);

    const action = matchCommand(guesses);
    if (action) latest.current.act(action);
    else if (!quiet) say(t.notUnderstood);
  }

  /** The big camera button: tap to speak, or tap to silence the app. */
  function talk() {
    if (working()) return;
    if (statusNow.current === "speaking") {
      newTurn();
      changeStatus("idle");
      return;
    }
    if (!canListen) return say(t.talkOff);
    hear(false);
  }

  // ------------------------------------------------------------ start

  /** The first tap: browsers only allow sound, camera and microphone after it. */
  function begin() {
    unlockSound();
    setStarted(true);
    camera.start();
    say(t.welcome);
  }

  function choosePhoto(event) {
    const file = event.target.files[0];
    event.target.value = ""; // so the same photo can be chosen again
    if (file) setPicked({ file, url: URL.createObjectURL(file) });
  }

  // ------------------------------------------------------------ effects

  // Effects and timers run later, so they call the functions through this
  // box, which always holds their newest version.
  latest.current = { act, hear, talk, runCommand, repeat, help, changeLanguage, language };

  // Tell the browser (and screen readers) which language the page is in.
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  // Free the memory of a chosen photo when it is replaced.
  useEffect(() => () => picked && URL.revokeObjectURL(picked.url), [picked]);

  // Hands-free: whenever the app becomes idle, start listening again.
  useEffect(() => {
    if (!started || !handsFree || !canListen || status !== "idle") return;
    const timer = setTimeout(() => latest.current.hear(true), 500);
    return () => clearTimeout(timer);
  }, [started, handsFree, status, language]);

  // Turning hands-free off stops the listening that is in progress.
  useEffect(() => {
    if (!handsFree && statusNow.current === "listening") {
      newTurn();
      changeStatus("idle");
    }
  }, [handsFree]);

  // Keyboard shortcuts.
  useEffect(() => {
    if (!started) return;
    function onKey(event) {
      if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
      const now = latest.current;
      const key = event.key.toLowerCase();
      const command = COMMANDS.find((item) => item.key === key);
      if (command) now.runCommand(command.id);
      else if (key === "r") now.repeat();
      else if (key === "h") now.help();
      else if (key === "l") now.changeLanguage(now.language === "es" ? "en" : "es");
      else if (key === " " && !event.target.closest("button, summary, input")) {
        event.preventDefault(); // do not scroll the page
        now.talk();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [started]);

  // ------------------------------------------------------------ screen

  const otherLanguage = language === "es" ? "en" : "es";
  const showVideo = camera.state === "on" && !picked;

  return (
    <>
      {!started && (
        <div className="start">
          <button className="chip-button start-language" lang={otherLanguage}
                  onClick={() => setLanguage(otherLanguage)}>
            {t.switchLanguage}
          </button>
          <button className="start-button" onClick={begin} autoFocus>
            <Logo />
            <span className="start-name">VeoPorTi</span>
            <span className="start-tagline">{t.appTagline}</span>
            <span className="start-action">{t.start}</span>
            <span className="start-hint">{t.startHint}</span>
          </button>
        </div>
      )}

      <div className="app" inert={!started}>
        <header className="top">
          <div className="brand">
            <Logo />
            <div>
              <h1>VeoPorTi</h1>
              <p>{t.appTagline}</p>
            </div>
          </div>
          <div className="top-actions">
            {canInstall && <button className="chip-button" onClick={install}>{t.install}</button>}
            <button className="chip-button" onClick={help}>{t.helpButton}</button>
            <button className="chip-button" lang={otherLanguage}
                    onClick={() => changeLanguage(otherLanguage)}>
              {t.switchLanguage}
            </button>
          </div>
        </header>

        <main className="layout">
          <section className="stage">
            <button className={`viewfinder is-${status}`} onClick={talk}
                    aria-label={canListen ? t.talk : t.talkOff}>
              <video ref={camera.videoRef} hidden={!showVideo} playsInline muted aria-hidden="true" />
              {picked && <img src={picked.url} alt={t.pickedAlt} />}
              {!showVideo && !picked && <span className="no-camera">📷<br />{t.cameraOff}</span>}
              <span className="scan" aria-hidden="true" />
              <span className="mic" aria-hidden="true">
                🎤 {canListen ? t.talk : t.talkOff}
              </span>
            </button>

            <div className="status-box">
              <p className={`status is-${status}`} role="status">
                <span className="dot" aria-hidden="true" />
                {t.status[status]}
              </p>
              {heard && <p className="heard">{t.heard}: “{heard}”</p>}
              {message && <p className="message">{message}</p>}
            </div>

            <div className="tools">
              {canListen && (
                <button className="chip-button" aria-pressed={handsFree}
                        onClick={() => setHandsFree(!handsFree)}>
                  🎧 {t.handsFree}
                </button>
              )}
              <button className="chip-button" onClick={() => fileInput.current.click()}>
                🖼️ {t.choosePhoto}
              </button>
              {picked && camera.state === "on" && (
                <button className="chip-button" onClick={() => setPicked(null)}>
                  📷 {t.backToCamera}
                </button>
              )}
              <input ref={fileInput} type="file" accept="image/*" hidden onChange={choosePhoto} />
            </div>
          </section>

          <section className="side">
            <div className="commands">
              {COMMANDS.map((command) => (
                <button key={command.id} className={`command command-${command.id}`}
                        disabled={status === "capturing" || status === "thinking"}
                        onClick={() => runCommand(command.id)}>
                  <span className="command-icon" aria-hidden="true">{command.icon}</span>
                  <span className="command-text">
                    <strong>{t.commands[command.id].label}</strong>
                    <small>{t.commands[command.id].hint}</small>
                  </span>
                  <kbd aria-hidden="true">{command.key}</kbd>
                </button>
              ))}
            </div>

            <Answer answer={answer} t={t} onRepeat={repeat} />
          </section>
        </main>

        <footer className="shortcuts">{t.shortcuts}</footer>
      </div>
    </>
  );
}

function Logo() {
  return (
    <svg className="logo" viewBox="0 0 64 64" aria-hidden="true">
      <path d="M4 32C12 18 22 12 32 12s20 6 28 20C52 46 42 52 32 52S12 46 4 32Z"
            fill="none" stroke="currentColor" strokeWidth="5" strokeLinejoin="round" />
      <circle cx="32" cy="32" r="10" fill="currentColor" />
    </svg>
  );
}
