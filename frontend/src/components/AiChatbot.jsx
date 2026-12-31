import React, { useState, useEffect } from "react";

export default function AiChatbot({ ticker, riskProfile, reportContext, apiBase }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [msgs, setMsgs] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => setMsgs([]), [ticker]);

  async function send(e) {
    e.preventDefault();
    const q = text.trim();
    if (!q || busy) return;
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { role: "You", content: q }]);
    const context = Object.fromEntries(Object.entries(reportContext?.agents || {}).map(
      ([k, a]) => [k, { label: a.label, summary: a.summary, insights: a.insights }]));
    let reply = "Could not reach the server.";
    try {
      const res = await fetch(`${apiBase}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${localStorage.getItem("token")}` },
        body: JSON.stringify({ ticker, message: q, risk_profile: riskProfile, report_context: context }),
      });
      if (res.ok) reply = (await res.json()).reply;
    } catch { /* keep default reply */ }
    setMsgs((m) => [...m, { role: "Analyst", content: reply }]);
    setBusy(false);
  }

  return (
    <div style={{ position: "fixed", right: 20, bottom: 20, zIndex: 50 }}>
      {open && (
        <div className="dx-card" style={{ width: 320, marginBottom: 8 }}>
          <h3>Ask about {ticker}</h3>
          <div style={{ maxHeight: 300, overflow: "auto" }}>
            {msgs.map((m, i) => <p key={i}><b>{m.role}:</b> {m.content}</p>)}
            {busy && <p className="dx-muted">Thinking...</p>}
          </div>
          <form onSubmit={send} style={{ display: "flex", gap: 6 }}>
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Your question" style={{ flex: 1, padding: 8 }} />
            <button className="dx-btn" disabled={busy}>Send</button>
          </form>
        </div>
      )}
      <button type="button" className="dx-btn" style={{ float: "right" }} onClick={() => setOpen(!open)}>
        {open ? "Close chat" : "Ask AI"}
      </button>
    </div>
  );
}
