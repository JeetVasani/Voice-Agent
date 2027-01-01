// Listening and speaking, using what is built into Chrome and Edge.

type RecognitionEvent = { results: ArrayLike<ArrayLike<{ transcript: string }>> };
type Recognition = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};
type RecognitionWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const recognitionClass = () => {
  const w = window as RecognitionWindow;
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};

export const canListen = () => Boolean(recognitionClass());

// People pause while remembering a number or spelling a name, so wait before ending their turn.
const SILENCE_MS = 1800;

/** Listen for one turn. Returns a function that cancels without calling onDone. */
export function listen(
  lang: string,
  onPartial: (text: string) => void,
  onDone: (text: string, error?: string) => void,
): () => void {
  const Class = recognitionClass();
  if (!Class) {
    onDone("", "unsupported");
    return () => {};
  }
  const rec = new Class();
  rec.lang = lang;
  rec.interimResults = true;
  // Android Chrome repeats words in continuous mode.
  rec.continuous = !/Android/i.test(navigator.userAgent);

  let text = "";
  let error: string | undefined;
  let finished = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  rec.onresult = (e) => {
    text = Array.from(e.results, (r) => r[0].transcript.trim()).join(" ").trim();
    onPartial(text);
    clearTimeout(timer);
    timer = setTimeout(() => rec.stop(), SILENCE_MS);
  };
  rec.onerror = (e) => {
    error = e.error;
  };
  rec.onend = () => {
    clearTimeout(timer);
    if (finished) return;
    finished = true;
    onDone(text, error);
  };
  rec.start();
  return () => {
    finished = true;
    clearTimeout(timer);
    rec.abort();
  };
}

const sameLanguage = (a: string, b: string) =>
  a.replace("_", "-").split("-")[0].toLowerCase() === b.split("-")[0].toLowerCase();

function findVoice(lang: string) {
  const voices = speechSynthesis.getVoices().filter((v) => sameLanguage(v.lang, lang));
  return voices.find((v) => /natural/i.test(v.name)) ?? voices.find((v) => /google/i.test(v.name)) ?? voices[0];
}

/** Voices load in the background, so give them a moment before deciding there isn't one. */
export async function hasVoice(lang: string): Promise<boolean> {
  for (let i = 0; i < 10 && speechSynthesis.getVoices().length === 0; i++) {
    await new Promise((r) => setTimeout(r, 200));
  }
  return Boolean(findVoice(lang));
}

/** Speak, then call onDone. Returns a function that stops without calling onDone. */
export function speak(text: string, lang: string, onDone: () => void): () => void {
  speechSynthesis.cancel();
  // Chrome cuts off long utterances, so speak one sentence at a time.
  const parts = text.match(/[^.?!।]+[.?!।]*/g) ?? [text];
  let stopped = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  const next = (i: number) => {
    clearTimeout(timer);
    if (stopped) return;
    if (i >= parts.length) return onDone();
    const u = new SpeechSynthesisUtterance(parts[i]);
    let moved = false;
    const advance = () => {
      if (moved) return;
      moved = true;
      next(i + 1);
    };
    const voice = findVoice(lang);
    if (voice) u.voice = voice;
    u.lang = lang;
    u.rate = 0.95;
    u.onend = advance;
    u.onerror = advance;
    speechSynthesis.speak(u);
    // Some browsers never report the end of an utterance.
    timer = setTimeout(() => {
      if (stopped || moved) return;
      speechSynthesis.cancel();
      advance();
    }, 4000 + parts[i].length * 160);
  };
  next(0);
  return () => {
    stopped = true;
    clearTimeout(timer);
    speechSynthesis.cancel();
  };
}
