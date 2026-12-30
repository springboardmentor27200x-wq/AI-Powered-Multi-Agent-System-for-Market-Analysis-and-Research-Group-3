import { useEffect, useState } from "react";
import { askAssistant, getAssistantHistory, getAssistantReports } from "../api.js";
import { formatDateTime } from "../format.js";
import { Card } from "../components/ui.jsx";

const SUGGESTIONS = ["Explain the technical findings.", "What are the major risks identified?", "Explain the fundamental analysis.",
  "Summarise the news sentiment.", "What are the limitations of this report?"];
const MODES = { llm: "AI-written from the cited passages", extract: "Quoted from the report", refused: "Not answered", not_found: "Not in this report" };

export default function AssistantPage() {
  const [reports, setReports] = useState(null);
  const [taskId, setTaskId] = useState("");
  const [turns, setTurns] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    getAssistantReports().then((r) => { setReports(r); setTaskId(r[0]?.task_id ?? ""); }).catch((e) => { setReports([]); setError(e.message); });
  }, []);
  useEffect(() => {
    let live = true;
    setTurns([]);
    if (taskId) getAssistantHistory(taskId).then((t) => live && setTurns(t)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [taskId]);

  async function ask(text) {
    if (busy || text.trim().length < 3) return;
    setBusy(true);
    setError("");
    try {
      const turn = await askAssistant(taskId, text.trim());
      setTurns((t) => [...t, turn]);
      setQuestion("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Research assistant</h1>
        <p className="text-sm text-muted">Answers come only from the report you select. This is not investment advice.</p>
      </div>
      {reports === null ? <p className="text-sm text-muted">Loading reports…</p> : reports.length === 0 ? (
        <Card className="p-6 text-sm">{error || <>No reports yet. <a href="#/research" className="text-accent">Run research</a> first.</>}</Card>
      ) : (
        <>
          <label className="block text-sm font-medium">Report
            <select value={taskId} disabled={busy} onChange={(e) => { setError(""); setTaskId(e.target.value); }} className="ml-3 rounded-lg border border-line bg-white px-3 py-2">
              {reports.map((r) => <option key={r.task_id} value={r.task_id}>{r.ticker} ({r.market}), {formatDateTime(r.created_at)}</option>)}
            </select>
          </label>
          <Card className="p-5">
            <div aria-live="polite" className="space-y-5">
              {turns.length === 0 && <p className="text-sm text-muted">Ask a question or pick one below.</p>}
              {turns.map((t, i) => (
                <div key={i} className="text-sm">
                  <p className="ml-auto w-fit max-w-[85%] rounded-xl bg-accent-soft px-4 py-2">{t.question}</p>
                  <p className="mt-3 whitespace-pre-wrap">{t.answer}</p>
                  {t.note && <p className="mt-1 text-xs text-warn">{t.note}</p>}
                  {t.evidence.length > 0 && (
                    <ul className="mt-2 space-y-1 border-l-2 border-line pl-3 text-muted">
                      {t.evidence.map((e) => <li key={e.id}><b className="text-accent">[{e.id}]</b> {e.text} <span className="text-xs">({e.section})</span></li>)}
                    </ul>
                  )}
                  <p className="mt-1 text-xs text-faint">{MODES[t.mode]}{t.stale && " · The report has changed since this answer"}</p>
                </div>
              ))}
              {busy && <p className="text-sm text-muted">Reading the report…</p>}
            </div>
            {error && <p role="alert" className="mt-3 text-sm text-loss">{error}</p>}
            <div className="mt-5 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => <button key={s} type="button" disabled={busy} onClick={() => ask(s)} className="rounded-full border border-line px-3 py-1 text-xs hover:border-accent">{s}</button>)}
            </div>
            <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
              <input aria-label="Your question" value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask about this report"
                     className="min-w-0 flex-1 rounded-lg border border-line bg-canvas px-3 py-2 text-sm" />
              <button type="submit" disabled={busy || question.trim().length < 3} className="rounded-lg bg-navy px-5 py-2 text-sm font-semibold disabled:opacity-50">Ask</button>
            </form>
          </Card>
        </>
      )}
    </div>
  );
}
