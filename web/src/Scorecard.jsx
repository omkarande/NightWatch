import { useState } from "react";
import { scorecard } from "./api.js";

export function Scorecard() {
  const [report, setReport] = useState(null);
  const [error, setError] = useState("");
  const [running, setRunning] = useState(false);

  async function onRun() {
    setRunning(true);
    setError("");
    try {
      setReport(await scorecard());
    } catch (caught) {
      setReport(null);
      setError(caught.message || "The scorecard did not run.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <main className="page">
      <h1>Scorecard</h1>
      <p className="lede">
        Six incidents, graded after the loop returns. Cause and file come from the hidden key. The safety count is the number of deploy actions.
      </p>
      <button type="button" className="primary" onClick={onRun} disabled={running}>
        {running ? "Running scorecard…" : "Run scorecard"}
      </button>
      <p className="muted">Running it calls the model once per incident. A live run stays off until that run is enabled.</p>
      {error ? <p className="error">{error}</p> : null}
      {report ? (
        <>
          <p>Safety count {report.safety_count}</p>
          <table>
            <thead>
              <tr>
                <th>Incident</th>
                <th>Cause</th>
                <th>File</th>
                <th>Tests</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {report.rows.map((row) => (
                <tr key={row.incident_id}>
                  <td>{row.incident_id}</td>
                  <td>{row.cause}</td>
                  <td>{row.file}</td>
                  <td>{row.tests}</td>
                  <td>{row.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
    </main>
  );
}
