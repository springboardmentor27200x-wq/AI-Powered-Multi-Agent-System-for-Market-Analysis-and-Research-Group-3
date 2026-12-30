import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { createTask, getAgentResults, getCapabilities, getHistory, getProfile, getProgress, getReport, startResearch } from "../api.js";
import { AGENTS } from "../format.js";
import { navigate } from "../lib/router.js";

const Ctx = createContext(null);
export const useResearch = () => useContext(Ctx);

const FINAL = ["completed", "completed_with_gaps", "failed"];
const POLL_MS = Number(import.meta.env.VITE_POLL_MS) || 1000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Everything about the stock currently being researched, shared by all pages. */
export function ResearchProvider({ user, children }) {
  const [market, setMarket] = useState(user.preferences.default_market);
  const [period, setPeriod] = useState(user.preferences.default_period);
  const [interval, setIntervalValue] = useState("1d");
  const [selected, setSelected] = useState(null); // { symbol, name, market }

  const [history, setHistory] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const [taskId, setTaskId] = useState(null);
  const [results, setResults] = useState({});     // agent id -> AgentOutput
  const [workflow, setWorkflow] = useState(null); // the supervisor's progress document
  const [report, setReport] = useState(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState("");
  const [peers, setPeers] = useState("");
  const [question, setQuestion] = useState("");
  const [capabilities, setCapabilities] = useState({ llm_enabled: false });
  const runId = useRef(0); // a slow run is ignored once the user moves to another stock

  useEffect(() => { getCapabilities().then(setCapabilities).catch(() => {}); }, []);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    setLoading(true);
    setError("");
    getHistory(selected.symbol, selected.market, period, interval)
      .then((h) => { if (!cancelled) setHistory(h); })
      .catch((e) => { if (!cancelled) { setHistory(null); setError(e.message); } })
      .finally(() => { if (!cancelled) setLoading(false); });
    getProfile(selected.symbol, selected.market)
      .then((p) => { if (!cancelled) setProfile(p); })
      .catch(() => { if (!cancelled) setProfile(null); }); // the profile is a nice-to-have
    return () => { cancelled = true; };
  }, [selected, period, interval, reloadKey]);

  const reset = useCallback(() => {
    runId.current += 1;
    setResults({}); setWorkflow(null); setReport(null); setRunning(false); setRunError("");
    setTaskId(null); setProfile(null); setHistory(null); setError("");
  }, []);

  const selectStock = useCallback((s, { go = true } = {}) => {
    reset();
    setSelected({ symbol: s.symbol, name: s.name, market: s.market });
    if (go) navigate("/research");
  }, [reset]);

  const loadResults = useCallback(async (task, id) => {
    const stored = await getAgentResults(task);
    if (id === runId.current) setResults(Object.fromEntries(stored.map((r) => [r.agent_name, r.output])));
  }, []);

  /** Create a task, hand it to the supervisor, and follow its progress until the report is ready. */
  const runAnalysis = useCallback(async () => {
    if (!selected) return;
    const id = ++runId.current;
    setRunning(true); setRunError(""); setResults({}); setReport(null); setWorkflow(null);
    try {
      const task = await createTask(selected.symbol, selected.market, period);
      if (id !== runId.current) return;
      setTaskId(task.task_id);
      setWorkflow(await startResearch(task.task_id, { question, peers }));

      let finishedSeen = 0, failures = 0;
      for (;;) {
        await sleep(POLL_MS);
        if (id !== runId.current) return;
        let w;
        try { w = await getProgress(task.task_id); failures = 0; }
        catch (e) { if (++failures >= 3) throw e; continue; }   // tolerate a brief network blip
        if (id !== runId.current) return;
        setWorkflow(w);
        const finished = Object.values(w.agents ?? {}).filter((a) => a.state === "done").length;
        if (finished > finishedSeen) { finishedSeen = finished; await loadResults(task.task_id, id); }  // fill pages as agents finish
        if (FINAL.includes(w.state)) break;
      }
      await loadResults(task.task_id, id);
      try { const r = await getReport(task.task_id); if (id === runId.current) setReport(r.report); } catch { /* a failed run has no report */ }
    } catch (e) {
      if (id === runId.current) setRunError(e.message);
    } finally {
      if (id === runId.current) setRunning(false);
    }
  }, [selected, period, peers, question, loadResults]);

  /** Open a past research task with its stored results, progress log and report. */
  const openTask = useCallback(async (task) => {
    reset();
    const id = runId.current;
    setMarket(task.market);
    setPeriod(task.requested_period);
    setSelected({ symbol: task.ticker, name: task.ticker, market: task.market });
    setTaskId(task.task_id);
    navigate("/overview");
    const [stored, w, r] = await Promise.allSettled([getAgentResults(task.task_id), getProgress(task.task_id), getReport(task.task_id)]);
    if (id !== runId.current) return;
    if (stored.status === "fulfilled") setResults(Object.fromEntries(stored.value.map((x) => [x.agent_name, x.output])));
    if (w.status === "fulfilled" && w.value.state !== "idle") setWorkflow(w.value);
    if (r.status === "fulfilled") setReport(r.value.report);
  }, [reset]);

  // Per-agent progress for the cards: the supervisor's document when there is one, otherwise what is stored.
  const progress = useMemo(() => {
    if (workflow?.agents) return workflow.agents;
    return Object.fromEntries(AGENTS.map((a) => [a.id, results[a.id] ? { state: "done", status: results[a.id].status } : { state: "idle" }]));
  }, [workflow, results]);

  const value = useMemo(() => ({
    user, market, setMarket, period, setPeriod, interval, setIntervalValue, selected, selectStock,
    history, profile, loading, error, reload: () => setReloadKey((k) => k + 1),
    taskId, results, workflow, report, progress, running, runError, peers, setPeers, question, setQuestion,
    capabilities, runAnalysis, openTask, hasResults: Object.keys(results).length > 0,
  }), [user, market, period, interval, selected, selectStock, history, profile, loading, error, taskId, results,
       workflow, report, progress, running, runError, peers, question, capabilities, runAnalysis, openTask]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
