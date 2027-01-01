"""Runs without an API key: Claude's replies are scripted."""
import json
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

import agent
from forms import FORMS, clean, redact
from main import app
from pdf import indian_commas

client = TestClient(app)
GOOD = {
    "full_name": "Sunita Patel", "father_husband_name": "Ramesh Patel", "date_of_birth": "05/03/1978",
    "mobile": "9876543210", "address": "12 Station Road", "taluka": "Anand", "district": "Anand",
    "state": "Gujarat", "pincode": "388001", "occupation": "Tailor", "annual_income": "150000",
    "family_members": "4", "purpose": "Daughter's scholarship",
}


def reply(say="ok", updates=None, documents=None, confirmed=False, language="hi-IN"):
    return {"say": say, "language": language, "confirmed": confirmed,
            "updates": [{"field": k, "value": v} for k, v in (updates or {}).items()],
            "documents": [{"document": k, "status": v} for k, v in (documents or {}).items()]}


@pytest.fixture
def script(monkeypatch):
    replies, sent = [], []

    def fake(form, messages):
        sent.append([dict(m) for m in messages])
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return [{"type": "text", "text": json.dumps(r)}], r

    monkeypatch.setattr(agent, "ask_claude", fake)
    return replies, sent


def start(replies):
    replies.append(reply("Namaste"))
    r = client.post("/api/sessions", json={"form_id": "income_certificate", "language": "hi-IN"})
    assert r.status_code == 200
    return "/api/sessions/" + r.json()["session_id"]


@pytest.mark.parametrize("kind,raw,want", [
    ("mobile", "+91 98765 43210", "9876543210"), ("mobile", "९८७६५४३२१०", "9876543210"),
    ("pincode", "૩૮૮૦૦૧", "388001"), ("money", "1,50,000", "150000"),
    ("date", "5-3-1978", "05/03/1978"), ("pan", "abcde1234f", "ABCDE1234F"), ("text", "  ", ""),
])
def test_clean_accepts(kind, raw, want):
    assert clean({"type": kind}, raw) == want


@pytest.mark.parametrize("kind,raw", [
    ("mobile", "12345"), ("date", "31/02/1990"), ("date", "01/01/2999"), ("name", "सुनीता"),
    ("aadhaar", "1234"), ("pincode", "012345"), ("name", "R2D2"),
])
def test_clean_rejects(kind, raw):
    with pytest.raises(ValueError):
        clean({"type": kind}, raw)


def test_redacts_aadhaar_but_keeps_mobile():
    assert "1234" not in redact("mera aadhaar 2345 6789 1234 hai")
    assert "9876543210" in redact("number 9876543210")


def test_full_conversation_produces_pdf(script):
    replies, _ = script
    url = start(replies)
    assert client.post(url + "/pdf", json={}).status_code == 422
    replies.append(reply(updates=GOOD, documents={"photo": "missing", "identity": "have"}))
    body = client.post(url + "/turn", json={"text": "..."}).json()
    assert body["missing"] == [] and not body["confirmed"]
    replies.append(reply(confirmed=True))
    assert client.post(url + "/turn", json={"text": "haan sahi hai"}).json()["confirmed"]
    r = client.post(url + "/pdf", json={"private": {"aadhaar": "2345 6789 1234"}})
    text = PdfReader(BytesIO(r.content)).pages[0].extract_text()
    for expected in ("Sunita Patel", "Rs 1,50,000", "234567891234", "STILL NEEDED"):
        assert expected in text
    # Changing anything afterwards needs a fresh confirmation
    assert not client.patch(url, json={"field": "district", "value": "Kheda"}).json()["confirmed"]


def test_bad_value_is_not_saved_and_claude_is_asked_again(script):
    replies, sent = script
    url = start(replies)
    replies += [reply("Saved!", {"mobile": "98765"}), reply("Number phir se boliye?")]
    body = client.post(url + "/turn", json={"text": "98765"}).json()
    assert body["say"] == "Number phir se boliye?" and "mobile" in body["missing"]
    assert "10-digit" in sent[-1][-1]["content"]


def test_cannot_confirm_incomplete_form(script):
    replies, _ = script
    url = start(replies)
    replies += [reply(confirmed=True), reply("Abhi naam baaki hai")]
    assert not client.post(url + "/turn", json={"text": "ho gaya"}).json()["confirmed"]


def test_failed_turn_leaves_history_intact_and_history_only_grows(script):
    replies, sent = script
    url = start(replies)
    replies.append(agent.AgentError("offline"))
    assert client.post(url + "/turn", json={"text": "one"}).status_code == 502
    replies.append(reply())
    client.post(url + "/turn", json={"text": "two"})
    assert len(sent[-1]) == 3 and sent[-1][0] == sent[0][0]


def test_aadhaar_never_reaches_claude(script):
    replies, sent = script
    url = start(replies)
    replies.append(reply())
    client.post(url + "/turn", json={"text": "aadhaar 234567891234"})
    assert "234567891234" not in json.dumps(sent)


def test_every_form_builds_a_valid_schema():
    for form in FORMS.values():
        assert agent.reply_schema(form)["additionalProperties"] is False
        assert "aadhaar\"" not in agent.system_prompt(form)


@pytest.mark.parametrize("raw,want", [("0", "0"), ("999", "999"), ("45000", "45,000"), ("12345678", "1,23,45,678")])
def test_indian_commas(raw, want):
    assert indian_commas(raw) == want
