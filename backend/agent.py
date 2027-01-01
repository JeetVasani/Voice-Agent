"""The conversation. One Claude call per spoken turn, returning the reply and the form updates."""
import json
import os
import time
import uuid
from dataclasses import dataclass, field
from threading import Lock

import anthropic

from forms import FORMS, clean, missing, redact

LANGUAGES = {
    "hi-IN": "Hindi", "gu-IN": "Gujarati", "en-IN": "Indian English", "mr-IN": "Marathi",
    "ta-IN": "Tamil", "te-IN": "Telugu", "bn-IN": "Bengali",
}
SESSION_SECONDS = 2 * 60 * 60

PROMPT = """You are Form Saathi, a patient helper who fills in forms with people by talking to them. \
Many of them find English forms hard, are older, or are doing this for the first time. \
Your words are spoken aloud by a phone, and theirs reach you through speech recognition.

How to talk
- Use the person's language, in its own script, and mix in English words the way people naturally do. \
If they switch language or ask you to, switch too and set `language`.
- Keep it to one or two short sentences, with one question at a time. Write plain speech: no lists, symbols or markdown.
- Ask in everyday words, not form words. If they are unsure what something means, explain it with a simple example.
- People often answer several things at once. Save everything they gave you and don't ask for it again.

Getting details right
- Speech recognition makes mistakes, especially with names and numbers. When you save a name, mobile number, \
PIN code, date or amount, repeat it back briefly as you move to the next question. Say mobile numbers and PIN codes digit by digit.
- If something sounds garbled or could mean two things, ask. Never guess or invent a detail.
- Write all form values in English letters and digits, whatever language was spoken. Transliterate names and places; \
translate descriptions. Dates are DD/MM/YYYY. Amounts are plain rupees, so "dedh lakh" is 150000. \
If income is given per month, work out the yearly figure and check it with them.
- If a date of birth has no day or month, ask for it as printed on their ID.
- Optional fields: offer once, and accept a no.

Private numbers
- Aadhaar, PAN and bank numbers are never spoken. The person types them on the screen or writes them by hand on \
the printed sheet, and you cannot see them. Never ask for these, an OTP, a PIN or a password. \
If they start saying one, kindly stop them and point them to the box on the screen.

Order
1. Greet them in one sentence, say what you'll fill in together, and ask the first question.
2. Collect the details, then ask which of the listed documents they have, two or so at a time.
3. Read the main details back and ask if everything is right. Fix whatever they correct.
4. Set `confirmed` to true only after they have heard the details and clearly said yes. In that reply, tell them \
which documents are still missing and that they can press the download button.

This makes a neat sheet of their details to copy from or show at the counter. It is not the official form and \
nothing is submitted, so never say it has been. Offices differ in what they ask for; don't promise eligibility or approval.

Each message contains what the app knows (`form_so_far`) and what was heard (`heard`). The person can also edit the \
form on screen, so trust `form_so_far` over your memory. Put only new or changed values in `updates`; an empty value clears a field.

The form
"""


class AgentError(Exception):
    """A problem worth showing to the person running the app."""


@dataclass
class Session:
    form_id: str
    language: str
    values: dict = field(default_factory=dict)
    documents: dict = field(default_factory=dict)
    confirmed: bool = False
    history: list = field(default_factory=list)
    touched: float = field(default_factory=time.time)
    lock: Lock = field(default_factory=Lock)

    @property
    def form(self) -> dict:
        return FORMS[self.form_id]

    def view(self) -> dict:
        return {
            "values": self.values, "documents": self.documents, "confirmed": self.confirmed,
            "language": self.language, "missing": [f["id"] for f in missing(self.form, self.values)],
        }

    def set_value(self, field_id: str, raw: str) -> None:
        spec = next((f for f in self.form["fields"] if f["id"] == field_id), None)
        if spec is None:
            raise ValueError("is not a field on this form")
        value = clean(spec, raw)
        if value != self.values.get(field_id, ""):
            self.confirmed = False
            self.values[field_id] = value


SESSIONS: dict[str, Session] = {}


def create_session(form_id: str, language: str) -> str:
    cutoff = time.time() - SESSION_SECONDS
    for old in [k for k, s in list(SESSIONS.items()) if s.touched < cutoff]:
        SESSIONS.pop(old, None)
    session_id = uuid.uuid4().hex
    SESSIONS[session_id] = Session(form_id, language)
    return session_id


def system_prompt(form: dict) -> str:
    # Must stay identical between turns so that it can be cached.
    shown = {k: form[k] for k in ("title", "fields", "documents")}
    return PROMPT + json.dumps(shown, ensure_ascii=False, indent=1)


def reply_schema(form: dict) -> dict:
    def obj(**props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}

    return obj(
        say={"type": "string", "description": "What to say aloud now"},
        language={"type": "string", "enum": list(LANGUAGES)},
        updates={"type": "array", "items": obj(
            field={"type": "string", "enum": [f["id"] for f in form["fields"]]},
            value={"type": "string"},
        )},
        documents={"type": "array", "items": obj(
            document={"type": "string", "enum": [d["id"] for d in form["documents"]]},
            status={"type": "string", "enum": ["have", "missing"]},
        )},
        confirmed={"type": "boolean"},
    )


_client = None


def ask_claude(form: dict, messages: list):
    """Return (content blocks to keep in history, parsed reply)."""
    global _client
    try:
        if _client is None:
            _client = anthropic.Anthropic(timeout=40.0, max_retries=1)
        response = _client.beta.messages.create(
            model=os.getenv("CLAUDE_MODEL") or "claude-opus-5-6",
            max_tokens=8000,
            system=system_prompt(form),
            messages=messages,
            cache_control={"type": "ephemeral"},
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": reply_schema(form)}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise AgentError("The Claude API key was not accepted. Check backend/.env.") from None
    except anthropic.RateLimitError:
        raise AgentError("Too many requests right now. Wait a moment and try again.") from None
    except anthropic.APIStatusError as e:
        raise AgentError(f"Claude API error ({e.status_code}): {e.message}") from e
    except anthropic.APIConnectionError:
        raise AgentError("Could not reach Claude. Check the internet connection.") from None
    except (anthropic.AnthropicError, TypeError) as e:
        # The SDK raises this before sending anything when it finds no credentials.
        raise AgentError(f"Could not call Claude. Is ANTHROPIC_API_KEY set in backend/.env? ({e})") from e

    if response.stop_reason != "end_turn":
        raise AgentError("I could not work out a reply to that. Please say it again.")
    text = "".join(b.text for b in response.content if b.type == "text")
    try:
        return response.content, json.loads(text)
    except json.JSONDecodeError:
        raise AgentError("I could not work out a reply to that. Please say it again.") from None


def apply_reply(session: Session, reply: dict) -> list[str]:
    """Save what is valid and return the problems with the rest."""
    problems = []
    for update in reply["updates"]:
        try:
            session.set_value(update["field"], update["value"])
        except ValueError as e:
            problems.append(f"{update['field']} was not saved: {update['value']!r} {e}")
    for item in reply["documents"]:
        if session.documents.get(item["document"]) != item["status"]:
            session.documents[item["document"]] = item["status"]
            session.confirmed = False
    session.language = reply["language"]
    if reply["confirmed"]:
        gaps = missing(session.form, session.values)
        if gaps:
            problems.append("cannot be confirmed yet, still missing: " + ", ".join(f["id"] for f in gaps))
        elif not problems:
            session.confirmed = True
    return problems


def take_turn(session: Session, heard: str | None) -> str:
    """Handle one thing the person said (None starts the conversation) and return the spoken reply."""
    session.touched = time.time()
    content = {"form_so_far": session.values, "documents": session.documents, "confirmed": session.confirmed}
    if heard is None:
        content["note"] = f"The person just opened the app and chose {LANGUAGES[session.language]}. Begin."
    else:
        content["heard"] = redact(heard)

    # History is only ever appended to, and only once the whole turn has worked.
    messages = session.history + [{"role": "user", "content": json.dumps(content, ensure_ascii=False)}]
    blocks, reply = ask_claude(session.form, messages)
    messages.append({"role": "assistant", "content": blocks})

    problems = apply_reply(session, reply)
    if problems:
        note = {"app_note": "Your last reply was not spoken, because: " + "; ".join(problems) +
                ". Anything else in it was saved. Reply again, asking the person for what is needed."}
        messages.append({"role": "user", "content": json.dumps(note, ensure_ascii=False)})
        blocks, reply = ask_claude(session.form, messages)
        messages.append({"role": "assistant", "content": blocks})
        if apply_reply(session, reply):
            # Never speak a reply that claims something was saved when it was not.
            raise AgentError("I could not save that detail. Please say it again, or type it on the screen.")

    session.history = messages
    return reply["say"]
