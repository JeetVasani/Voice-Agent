# Form Saathi

A voice agent that helps people fill in forms by talking, in their own language.

Many people in India can answer every question on a form but can't fill it in, because it is in English and full of
office words. Form Saathi asks the questions aloud, one at a time, in Hindi, Gujarati, Indian English, Marathi, Tamil,
Telugu or Bengali. At the end they have a PDF with their details in English and a list of the documents they still need.

It covers income certificates, bank account opening and scholarship applications. The PDF is a sheet to copy from, not
an official form, and nothing is submitted anywhere.

## How it works

    microphone -> browser speech-to-text -> FastAPI -> Claude -> browser text-to-speech
                                               |
                                       validated form -> PDF

- **One Claude call per turn.** Claude returns the sentence to say and the form changes together, which keeps replies quick.
- **Code checks every value.** Dates, mobile numbers, PIN codes and amounts are validated in `backend/forms.py`. If one is
  wrong it is not saved, and Claude is told why so that it can ask again.
- **Nothing is final until the person says yes.** Any later change needs a new confirmation.
- **Private numbers stay out of the conversation.** Aadhaar, PAN and bank numbers are typed, go only into the PDF, and are
  not stored or sent to Claude. If someone says a 12-digit number aloud, it is removed before the text reaches Claude.

Speech recognition is done by the browser, which may send audio to its maker (Google or Microsoft). Names, addresses
and the other form details are sent to Claude. Conversations are held in memory for up to about two hours, not in a database.

## Run it

You need Python 3.10+, Node 20+, Chrome or Edge, and a Claude API key from https://platform.claude.com.

Backend (PowerShell):

    cd backend
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
    copy .env.example .env        # then paste your key into .env
    .venv\Scripts\python -m uvicorn main:app --port 8000

Frontend, in a second terminal:

    cd frontend\my-app
    npm install
    npm run dev

Open http://localhost:3000 and allow the microphone.

Phones only allow the microphone on `https://` pages, so to test on one, put an HTTPS tunnel in front of port 3000. Anyone with that
link can use your API key's credit, so close the tunnel afterwards.

## Add a form

Add an entry to `backend/forms.json`. The conversation, screen and PDF are all built from it.

## Tests

    cd backend
    .venv\Scripts\pip install -r requirements-dev.txt
    .venv\Scripts\python -m pytest

The tests use scripted replies, so they need no API key.
