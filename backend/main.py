from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

load_dotenv(Path(__file__).parent / ".env")

from agent import LANGUAGES, SESSIONS, AgentError, Session, create_session, take_turn  # noqa: E402
from forms import FORMS, clean, missing  # noqa: E402
from pdf import build_pdf  # noqa: E402

app = FastAPI(title="Form Saathi")


class Start(BaseModel):
    form_id: Literal[tuple(FORMS)]
    language: Literal[tuple(LANGUAGES)]


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class Edit(BaseModel):
    field: str
    value: str = Field(max_length=500)


class Private(BaseModel):
    private: dict[str, str] = {}


def get_session(session_id: str) -> Session:
    if session_id not in SESSIONS:
        raise HTTPException(404, "This conversation has ended. Please start again.")
    return SESSIONS[session_id]


def speak(session: Session, heard: str | None) -> dict:
    with session.lock:
        try:
            say = take_turn(session, heard)
        except AgentError as e:
            raise HTTPException(502, str(e)) from e
        return {"say": say, **session.view()}


@app.get("/api/forms")
def list_forms():
    return FORMS


@app.post("/api/sessions")
def start(body: Start):
    session_id = create_session(body.form_id, body.language)
    try:
        return {"session_id": session_id, **speak(SESSIONS[session_id], None)}
    except HTTPException:
        SESSIONS.pop(session_id, None)
        raise


@app.post("/api/sessions/{session_id}/turn")
def turn(session_id: str, body: Turn):
    return speak(get_session(session_id), body.text)


@app.patch("/api/sessions/{session_id}")
def edit(session_id: str, body: Edit):
    session = get_session(session_id)
    with session.lock:
        try:
            session.set_value(body.field, body.value)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        return session.view()


@app.post("/api/sessions/{session_id}/pdf")
def pdf(session_id: str, body: Private):
    """Private numbers arrive only here, go straight into the PDF, and are never stored."""
    session = get_session(session_id)
    gaps = missing(session.form, session.values)
    if gaps:
        raise HTTPException(422, "Still missing: " + ", ".join(f["label"] for f in gaps))
    private = {}
    for spec in session.form["private_fields"]:
        try:
            private[spec["id"]] = clean(spec, body.private.get(spec["id"], ""))
        except ValueError as e:
            raise HTTPException(422, f"{spec['label']} {e}") from e
    data = build_pdf(session.form, session.values, private, session.documents)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{session.form_id}.pdf"'})


@app.delete("/api/sessions/{session_id}", status_code=204)
def end(session_id: str):
    SESSIONS.pop(session_id, None)
