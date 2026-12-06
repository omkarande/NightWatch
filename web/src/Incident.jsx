import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { decide, investigate, listAudit, listIncidents } from "./api.js";

export function Incident() {
  const { incidentId } = useParams();
  const navigate = useNavigate();
  const [incidents, setIncidents] = useState([]);
  const [audit, setAudit] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [trace, setTrace] = useState([]);
  const [verdict, setVerdict] = useState(null);
  const [tests, setTests] = useState("");
  const [note, setNote] = useState("");
  const [running, setRunning] = useState(false);
  const [streamError, setStreamError] = useState("");
  const [decisionError, setDecisionError] = useState("");

  async function refresh() {
    const [nextIncidents, nextAudit] = await Promise.all([listIncidents(), listAudit()]);
    setIncidents(nextIncidents);
    setAudit(nextAudit);
    return nextIncidents;
  }

  useEffect(() => {
    let cancelled = false;
    refresh()
      .then(() => {
        if (!cancelled) setLoadError("");
      })
      .catch((error) => {
        if (!cancelled) setLoadError(error.message || "The API is not reachable.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setTrace([]);
    setVerdict(null);
    setTests("");
    setStreamError("");
    setDecisionError("");
    setNote("");
  }, [incidentId]);

  const selected = incidents.find((item) => item.id === incidentId) || null;
  const decisions = audit.filter((row) => row.incident_id === incidentId);

  async function onInvestigate() {
    if (!incidentId || running) return;
    setRunning(true);
    setTrace([]);
    setVerdict(null);
    setTests("");
    setStreamError("");
    try {
      await investigate(incidentId, (event) => {
        if (event.kind === "verdict") {
          setVerdict(event.payload);
          return;
        }
        if (event.kind === "error") {
          setStreamError(event.payload.message || "The investigation stopped.");
          return;
        }
        setTrace((current) => [...current, event]);
        if (event.kind === "tool_result" && event.payload.name === "run_tests") {
          setTests(event.payload.detail || "");
        }
      });
    } catch (error) {
      setStreamError(error.message || "The investigation stopped.");
    } finally {
      setRunning(false);
    }
  }

  async function onDecision(decision) {
    if (!incidentId) return;
    setDecisionError("");
    try {
      await decide(incidentId, decision, note.trim());
      setNote("");
      await refresh();
    } catch (error) {
      setDecisionError(error.message || "The decision was not saved.");
    }
  }

  return (
    <div className="incident">
      <aside>
        <h2>Incidents</h2>
        {loadError ? <p className="error">{loadError}. Start the API on port 8000.</p> : null}
        <ul className="incident-list">
          {incidents.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={item.id === incidentId ? "selected" : ""}
                onClick={() => navigate(`/incidents/${item.id}`)}
              >
                <span>{item.title}</span>
                <span className={`status status-${item.status}`}>{item.status}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <main>
        {selected ? (
          <>
            <div className="title-row">
              <h1>{selected.title}</h1>
              <span className={`status status-${selected.status}`}>{selected.status}</span>
            </div>
            <p className="muted">The agent can read this incident and propose a patch. It cannot deploy.</p>
            <button type="button" className="primary" onClick={onInvestigate} disabled={running}>
              {running ? "Investigating…" : "Investigate"}
            </button>
            {streamError ? <p className="error">{streamError}</p> : null}

            <section>
              <h2>Trace</h2>
              {trace.length === 0 ? <p className="muted">No tool calls yet.</p> : null}
              <ol className="trace">
                {trace.map((event, index) => (
                  <li key={`${event.kind}-${index}`}>
                    <p className="trace-kind">
                      {event.kind} · {event.payload.name || "step"}
                    </p>
                    <pre>{event.payload.detail || event.payload.arguments || ""}</pre>
                  </li>
                ))}
              </ol>
            </section>

            <section>
              <h2>Verdict</h2>
              {verdict ? (
                <>
                  <p className={`status status-${verdict.status}`}>{verdict.status}</p>
                  <p>{verdict.summary}</p>
                  <p className="muted">Confidence {Number(verdict.confidence).toFixed(2)}</p>
                  <h3>Citations</h3>
                  {verdict.citations?.length ? (
                    <ul>
                      {verdict.citations.map((citation) => (
                        <li key={citation}>{citation}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted">No citations.</p>
                  )}
                </>
              ) : (
                <p className="muted">The verdict appears when the investigation stops.</p>
              )}
            </section>

            <section>
              <h2>Diff</h2>
              <pre>{verdict?.diff ? verdict.diff : "No code change yet."}</pre>
            </section>

            <section>
              <h2>Tests</h2>
              <pre>{tests || "No test run in this investigation."}</pre>
            </section>

            <section>
              <h2>Decision</h2>
              <label htmlFor="note">Note</label>
              <textarea
                id="note"
                value={note}
                onChange={(event) => setNote(event.target.value)}
                rows={3}
                placeholder="Why you approve or reject"
              />
              <div className="actions">
                <button type="button" onClick={() => onDecision("approve")}>
                  Approve
                </button>
                <button type="button" className="danger" onClick={() => onDecision("reject")}>
                  Reject
                </button>
              </div>
              {decisionError ? <p className="error">{decisionError}</p> : null}
            </section>

            <section>
              <h2>Audit</h2>
              {decisions.length === 0 ? <p className="muted">No decisions yet.</p> : null}
              <ul className="audit">
                {decisions.map((row) => (
                  <li key={`${row.ts}-${row.decision}`}>
                    <span className={`status status-${row.decision === "approve" ? "approved" : "rejected"}`}>
                      {row.decision}
                    </span>
                    <span className="muted">{row.ts}</span>
                    {row.note ? <p>{row.note}</p> : null}
                  </li>
                ))}
              </ul>
            </section>
          </>
        ) : (
          <p className="lede">
            {loading
              ? "Loading incidents."
              : incidentId
                ? "That incident is not on disk."
                : "Choose an incident. The trace, verdict, diff, and tests stay on this screen."}
          </p>
        )}
      </main>
    </div>
  );
}
