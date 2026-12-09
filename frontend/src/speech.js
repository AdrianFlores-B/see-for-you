// Voice in and voice out, using what the browser already includes.
//
//   listen()   speech -> text   (Web Speech API: SpeechRecognition)
//   speak()    text -> speech   (Web Speech API: speechSynthesis), used only
//              for the app's own short messages (help, errors). The answers
//              about the photo are spoken by Amazon Polly.
//   playMp3()  play the MP3 that Polly made (Web Audio API)
//   beep       short sounds that tell a blind user what the app is doing

const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

/** Chrome, Edge and Safari can recognize speech; Firefox cannot. */
export const canListen = Boolean(Recognition);

/**
 * Listen for one sentence.
 * Returns { promise, stop }. The promise gives a list of guesses
 * (["que es esto", "k es esto"]), or [] if nothing was heard.
 * It is rejected only when the microphone is not allowed.
 */
export function listen(speechLang) {
  const recognition = new Recognition();
  recognition.lang = speechLang;
  recognition.interimResults = false;
  recognition.maxAlternatives = 3;

  const promise = new Promise((resolve, reject) => {
    let guesses = [];
    recognition.onresult = (event) => {
      guesses = Array.from(event.results[0]).map((guess) => guess.transcript);
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") {
        reject(new Error("microphone not allowed"));
      }
      // Other errors ("no-speech", "aborted") just mean nothing was heard.
    };
    recognition.onend = () => resolve(guesses);
    recognition.start();
  });

  return { promise, stop: () => recognition.abort() };
}

/** Say a short message with the browser's own voice. Resolves when it ends. */
export function speak(text, speechLang) {
  return new Promise((resolve) => {
    if (!window.speechSynthesis) return resolve();
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = speechLang;
    utterance.onend = resolve;
    utterance.onerror = resolve;
    // Some browsers never report the end: do not wait forever.
    setTimeout(resolve, 4000 + text.length * 90);
    window.speechSynthesis.speak(utterance);
  });
}

// ---------------------------------------------------------------- sound

let audioContext = null;
let playing = null; // the answer that is sounding now
let playCount = 0;  // goes up on every play/stop, to cancel an older play

/** Browsers only allow sound after a tap or key press: call this on "start". */
export function unlockSound() {
  audioContext ??= new (window.AudioContext || window.webkitAudioContext)();
  audioContext.resume();
}

/** Play the MP3 that Polly made (it arrives as base64 text). Resolves when it ends. */
export async function playMp3(base64) {
  stopSound();
  unlockSound();
  const mine = ++playCount;
  const bytes = Uint8Array.from(atob(base64), (character) => character.charCodeAt(0));
  const sound = await audioContext.decodeAudioData(bytes.buffer);
  if (mine !== playCount) return; // stopped while it was being decoded
  await new Promise((resolve) => {
    const source = audioContext.createBufferSource();
    source.buffer = sound;
    source.connect(audioContext.destination);
    source.onended = resolve;
    playing = source;
    source.start();
  });
}

/** Silence: stop Polly's answer and the browser's voice. */
export function stopSound() {
  playCount += 1;
  window.speechSynthesis?.cancel();
  try {
    playing?.stop();
  } catch {
    // it had already ended
  }
  playing = null;
}

function tone(frequency, start, duration, volume = 0.12) {
  if (!audioContext) return;
  const oscillator = audioContext.createOscillator();
  const gain = audioContext.createGain();
  oscillator.frequency.value = frequency;
  const begin = audioContext.currentTime + start;
  gain.gain.setValueAtTime(volume, begin);
  gain.gain.exponentialRampToValueAtTime(0.001, begin + duration);
  oscillator.connect(gain).connect(audioContext.destination);
  oscillator.start(begin);
  oscillator.stop(begin + duration);
}

export const beep = {
  listening: () => { tone(660, 0, 0.12); tone(880, 0.12, 0.14); },   // rising: "I am listening"
  photo: () => tone(1200, 0, 0.08),                                   // click: "photo taken"
  thinking: () => tone(440, 0, 0.06, 0.05),                           // soft tick: "still working"
  error: () => { tone(330, 0, 0.15); tone(220, 0.15, 0.25); },        // falling: "something failed"
};
