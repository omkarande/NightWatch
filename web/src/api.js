const API = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

async function readJson(response) {
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      /* the body was not JSON */
    }
    throw new Error(detail);
  }
  return response.json();
}

export function listIncidents() {
  return fetch(`${API}/incidents`).then(readJson);
}

export function listAudit() {
  return fetch(`${API}/audit`).then(readJson);
}

export function scorecard() {
  return fetch(`${API}/scorecard`).then(readJson);
}

export function decide(incidentId, decision, note) {
  return fetch(`${API}/incidents/${incidentId}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, note }),
  }).then(readJson);
}

export async function investigate(incidentId, onEvent) {
  const response = await fetch(`${API}/incidents/${incidentId}/investigate`, {
    method: "POST",
  });
  if (!response.ok || !response.body) {
    throw new Error(response.ok ? "The stream was empty." : `Investigate failed (${response.status}).`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() || "";
    for (const block of blocks) {
      const event = parseEvent(block);
      if (event) onEvent(event);
    }
    if (done) break;
  }
  const tail = parseEvent(buffer);
  if (tail) onEvent(tail);
}

function parseEvent(block) {
  let kind = "message";
  let data = "";
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) kind = line.slice(6).trim();
    else if (line.startsWith("data:")) data = line.slice(5).trim();
  }
  if (!data) return null;
  return { kind, payload: JSON.parse(data) };
}
