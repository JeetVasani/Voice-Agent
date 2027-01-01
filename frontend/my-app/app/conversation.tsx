"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { editField, endSession, Form, getPdf, Reply, sendTurn, startSession, View } from "./lib/api";
import { canListen, hasVoice, listen, speak } from "./lib/speech";

type Phase = "thinking" | "speaking" | "listening" | "idle";

const STATUS: Record<string, Record<Phase, string>> = {
  "hi-IN": { thinking: "सोच रहा हूँ…", speaking: "रोकने के लिए दबाएँ", listening: "बोलिए, मैं सुन रहा हूँ", idle: "बोलने के लिए दबाएँ" },
  "gu-IN": { thinking: "વિચારી રહ્યો છું…", speaking: "રોકવા માટે દબાવો", listening: "બોલો, હું સાંભળું છું", idle: "બોલવા માટે દબાવો" },
  "en-IN": { thinking: "Thinking…", speaking: "Tap to interrupt", listening: "Listening. Please speak", idle: "Tap to speak" },
};

const MIC_ERRORS: Record<string, string> = {
  "not-allowed": "The microphone is blocked. Allow it in the browser's address bar, or type below.",
  "service-not-allowed": "The microphone is blocked. Allow it in the browser's address bar, or type below.",
  "audio-capture": "No microphone was found. You can type below.",
  network: "The speech service can't be reached. Check the internet, or type below.",
  "language-not-supported": "This browser can't listen in this language. Try Chrome or Edge, or type below.",
  unsupported: "This browser can't listen. Open this page in Chrome or Edge, or type below.",
};

type Props = { formId: string; form: Form; startLanguage: string; onExit: () => void };

export default function Conversation({ formId, form, startLanguage, onExit }: Props) {
  const [phase, setPhase] = useState<Phase>("thinking");
  const [view, setView] = useState<View>({ values: {}, documents: {}, confirmed: false, language: startLanguage, missing: [] });
  const [lastSaid, setLastSaid] = useState("");
  const [heard, setHeard] = useState("");
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [voiceMissing, setVoiceMissing] = useState(false);
  const [typed, setTyped] = useState("");
  const [secret, setSecret] = useState<Record<string, string>>({});
  const [failedStart, setFailedStart] = useState(false);

  const sessionId = useRef("");
  const language = useRef(startLanguage);
  const stopAudio = useRef<() => void>(() => {});
  const silentTurns = useRef(0);
  const alive = useRef(true);
  const sendRef = useRef<(text: string) => void>(() => {});

  const startListening = useCallback(() => {
    stopAudio.current();
    setHeard("");
    setPhase("listening");
    stopAudio.current = listen(language.current, setHeard, (text, problem) => {
      if (text) {
        silentTurns.current = 0;
        sendRef.current(text);
      } else if (problem && problem !== "no-speech" && problem !== "aborted") {
        setError(MIC_ERRORS[problem] ?? "The microphone stopped. Tap to try again.");
        setPhase("idle");
      } else if (++silentTurns.current < 3) {
        startListening();
      } else {
        setPhase("idle"); // Nobody is talking: stop listening until tapped.
      }
    });
  }, []);

  const handleReply = useCallback(
    (reply: Reply) => {
      language.current = reply.language;
      setView(reply);
      setLastSaid(reply.say);
      setPhase("speaking");
      hasVoice(reply.language).then((ok) => alive.current && setVoiceMissing(!ok));
      stopAudio.current = speak(reply.say, reply.language, () => {
        if (reply.confirmed || !canListen()) setPhase("idle");
        else startListening();
      });
    },
    [startListening],
  );

  const run = useCallback(
    async (work: Promise<Reply>) => {
      stopAudio.current();
      setError("");
      setPhase("thinking");
      try {
        const reply = await work;
        if (alive.current) handleReply(reply);
      } catch (e) {
        if (!alive.current) return;
        setError((e as Error).message);
        setFailedStart(!sessionId.current);
        setPhase("idle");
      }
    },
    [handleReply],
  );

  const begin = useCallback(() => {
    setFailedStart(false);
    run(
      startSession(formId, startLanguage).then((reply) => {
        if (alive.current) sessionId.current = reply.session_id;
        else endSession(reply.session_id);
        return reply;
      }),
    );
  }, [formId, startLanguage, run]);

  useEffect(() => {
    sendRef.current = (text) => {
      setHeard(text);
      run(sendTurn(sessionId.current, text));
    };
  }, [run]);

  useEffect(() => {
    alive.current = true;
    // Deferred so that React's development double-mount doesn't start two conversations.
    const timer = setTimeout(begin, 0);
    return () => {
      clearTimeout(timer);
      alive.current = false;
      stopAudio.current();
      if (sessionId.current) endSession(sessionId.current);
      sessionId.current = "";
    };
  }, [begin]);

  function tapMic() {
    if (phase === "thinking") return;
    setError("");
    if (failedStart) return begin();
    if (phase === "listening") {
      stopAudio.current();
      setPhase("idle");
      return;
    }
    silentTurns.current = 0;
    startListening();
  }

  function submitTyped(e: React.FormEvent) {
    e.preventDefault();
    const text = typed.trim();
    if (!text || phase === "thinking" || !sessionId.current) return;
    setTyped("");
    sendRef.current(text);
  }

  async function saveField(id: string, value: string) {
    if (value === (view.values[id] ?? "") || !sessionId.current) return;
    try {
      const updated = await editField(sessionId.current, id, value);
      setView(updated);
      setFieldErrors((prev) => ({ ...prev, [id]: "" }));
    } catch (e) {
      setFieldErrors((prev) => ({ ...prev, [id]: (e as Error).message }));
    }
  }

  async function download() {
    setError("");
    try {
      const url = URL.createObjectURL(await getPdf(sessionId.current, secret));
      const a = document.createElement("a");
      a.href = url;
      a.download = `${formId}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const status = (STATUS[view.language] ?? STATUS["en-IN"])[phase];
  const required = form.fields.filter((f) => f.required).length;
  const left = sessionId.current || lastSaid ? view.missing.length : required;

  return (
    <div className="talk">
      <section className="voice" aria-label="Conversation">
        <button className="back" onClick={onExit}>← Start again</button>
        <p className="said" aria-live="polite" lang={view.language}>{lastSaid}</p>
        <button className={`mic ${phase}`} onClick={tapMic} disabled={phase === "thinking"} aria-label={status}>
          <svg viewBox="0 0 24 24" width="56" height="56" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
            {phase === "speaking" ? (
              <rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" />
            ) : (
              <>
                <rect x="9" y="3" width="6" height="11" rx="3" />
                <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
              </>
            )}
          </svg>
        </button>
        <p className="status" lang={view.language}>{status}</p>
        <p className="heard" lang={view.language}>{heard}</p>
        {view.confirmed && <button className="download ready" onClick={download}>Download PDF</button>}
        {error && <p className="error" role="alert">{error}</p>}
        {voiceMissing && (
          <p className="warning">This browser has no voice for this language, so replies may be silent. Microsoft Edge or an Android phone usually has one.</p>
        )}
        <form className="type" onSubmit={submitTyped}>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="Or type here" aria-label="Type your answer" />
          <button disabled={!typed.trim() || phase === "thinking"}>Send</button>
        </form>
      </section>

      <section className="sheet" aria-label="Form">
        <h2>{form.title}</h2>
        <p className="progress">{left === 0 ? "All required details are filled in. Please check them." : `${required - left} of ${required} required details filled in`}</p>
        {form.fields.map((f) => (
          <label key={f.id} className={view.values[f.id] ? "filled" : ""}>
            <span>{f.label}{!f.required && " (optional)"}</span>
            {f.options ? (
              <select value={view.values[f.id] ?? ""} onChange={(e) => saveField(f.id, e.target.value)}>
                <option value=""></option>
                {f.options.map((o) => <option key={o}>{o}</option>)}
              </select>
            ) : (
              <input key={view.values[f.id] ?? ""} defaultValue={view.values[f.id] ?? ""} onBlur={(e) => saveField(f.id, e.target.value.trim())} />
            )}
            {fieldErrors[f.id] && <em role="alert">This {fieldErrors[f.id]}</em>}
          </label>
        ))}

        <h3>Private numbers</h3>
        <p className="progress">Type these yourself, or leave them blank and write them on the printed sheet. They are not sent to Claude.</p>
        {form.private_fields.map((f) => (
          <label key={f.id} className={secret[f.id] ? "filled" : ""}>
            <span>{f.label}</span>
            <input autoComplete="off" value={secret[f.id] ?? ""} onChange={(e) => setSecret({ ...secret, [f.id]: e.target.value })} />
          </label>
        ))}

        <h3>Documents</h3>
        <ul>
          {form.documents.map((d) => {
            const state = view.documents[d.id];
            return (
              <li key={d.id}>
                <span>{d.label}</span>
                <b className={state ?? "unknown"}>{state === "have" ? "Ready" : state === "missing" ? "Needed" : "Not asked yet"}</b>
              </li>
            );
          })}
        </ul>
        <button className={`download ${view.confirmed ? "ready" : ""}`} onClick={download} disabled={left > 0}>
          Download PDF
        </button>
      </section>
    </div>
  );
}
