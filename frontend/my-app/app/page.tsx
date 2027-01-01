"use client";

import { useEffect, useState } from "react";
import Conversation from "./conversation";
import { Form, getForms } from "./lib/api";

const LANGUAGES = [
  ["hi-IN", "हिन्दी"],
  ["gu-IN", "ગુજરાતી"],
  ["en-IN", "English"],
  ["mr-IN", "मराठी"],
  ["ta-IN", "தமிழ்"],
  ["te-IN", "తెలుగు"],
  ["bn-IN", "বাংলা"],
];

const INTRO: Record<string, string> = {
  "hi-IN": "बोलकर फ़ॉर्म भरिए। आपको कौन सा फ़ॉर्म भरना है?",
  "gu-IN": "બોલીને ફોર્મ ભરો. તમારે કયું ફોર્મ ભરવું છે?",
};

export default function Page() {
  const [forms, setForms] = useState<Record<string, Form>>({});
  const [language, setLanguage] = useState("hi-IN");
  const [chosen, setChosen] = useState<string | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getForms().then(setForms, (e: Error) => setError(e.message));
  }, []);

  if (chosen) {
    return (
      <Conversation formId={chosen} form={forms[chosen]} startLanguage={language} onExit={() => setChosen(null)} />
    );
  }

  const title = (f: Form) => (language === "hi-IN" ? f.title_hi : language === "gu-IN" ? f.title_gu : f.title);

  return (
    <main className="start">
      <h1>Form Saathi</h1>
      <div className="languages" role="group" aria-label="Language">
        {LANGUAGES.map(([code, name]) => (
          <button key={code} aria-pressed={language === code} onClick={() => setLanguage(code)}>
            {name}
          </button>
        ))}
      </div>
      <p className="intro">{INTRO[language] ?? "Fill in a form by talking. Which one do you need?"}</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="forms">
        {Object.entries(forms).map(([id, f]) => (
          <button key={id} onClick={() => setChosen(id)}>
            <strong>{title(f)}</strong>
            {title(f) !== f.title && <span>{f.title}</span>}
          </button>
        ))}
      </div>
      <p className="note">
        Your voice is turned into text by your browser&apos;s speech service, and the text is sent to Claude to
        understand it. Aadhaar, PAN and bank numbers are typed, not spoken, and are not sent to Claude.
      </p>
    </main>
  );
}
