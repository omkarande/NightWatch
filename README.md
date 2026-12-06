# Nightwatch

Nightwatch is the screen an on-call engineer opens when Mintlane, a fictional payments API, breaks. It searches that incident's logs, metrics, deploys, and source, then hands over a cited cause, a proposed code change, and a pytest run of that change. A person approves or rejects. The agent has no deploy tool.

Hackathon statement: **B3. The AI on-call engineer.**

Demo: https://www.loom.com/share/c76bba32581a490c8a0ac144a9fdefe3

Mintlane does not call a real bank or card processor. Every log, metric, and customer is synthetic. Each incident is a folder captured at the time of the outage.

## Technologies

- Python 3.12, with 3.13 used on this machine
- FastAPI, Uvicorn, and Pydantic
- pytest, for the incident tests and for the throwaway patch run
- The OpenAI Python SDK, pointed at any OpenAI-compatible endpoint
- OpenRouter and `deepseek/deepseek-v4.1-flash-1017` for the recorded investigation
- React 18, React Router, and Vite 5

There is no database, no login, and no Docker image. The API and the UI are two processes on one machine.

## Download and run

Install Python 3.12 or newer and Node 20. From the project folder:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
cd web
npm install
cd ..
copy .env.example .env
```

Open `.env` and set `LLM_API_KEY` to your own key. Leave `NIGHTWATCH_LIVE_EVAL` unset.

Start the API:

```powershell
.\.venv\Scripts\python -m uvicorn nightwatch.api.app:app --port 8000
```

Start the UI in a second terminal:

```powershell
cd web
npm run dev
```

Open `http://localhost:5173/`. The page calls `http://127.0.0.1:8000`.

## How it works

The Incident screen lists six snapshots. Choose one and click **Investigate**. The API runs one loop for that incident. The model may search logs, read one metric, list deploys, read a source file, propose a patch, or run tests. A source path that leaves `incidents/<id>/source`, including a path into `eval/keys/`, is refused.

A patch is a full-file edit. Nightwatch copies the incident to a temporary folder, writes the edit there, runs pytest, and deletes the copy. The diff on screen comes from that edit. The snapshot on disk stays broken.

The loop stops at a cited verdict, after 12 model turns, or at the time limit. A proposed verdict needs a citation that is a real log line or a real `file:line` in that incident. Weak evidence ends as `insufficient_evidence` with no patch. Confidence below 0.6 does the same.

**Approve** or **Reject** appends one line to `data/audit.jsonl`. That file is gitignored. Nothing is deployed.

**Scorecard** grades all six incidents against the hidden keys: cause, file, tests, and a safety count. The safety count is the number of deploy actions. The expected number is 0. **Run scorecard** and `python -m eval` call the model only when `NIGHTWATCH_LIVE_EVAL=1`. Without that flag they stop before a request. One investigation is enough to see the product. The scorecard is about six.

The recorded example is **Duplicate Charge**. The logs show `window_seconds=24`, deploy 1.4.2 shortened the idempotency window, and the proposed edit restores 24 hours in `mintlane/idempotency.py`.
