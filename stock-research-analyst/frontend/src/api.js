const BASE = import.meta.env.VITE_API_URL ?? "";
const TOKEN_KEY = "sra_token";

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn; };

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;

  let res;
  try {
    res = await fetch(`${BASE}${path}`, { ...options, headers });
  } catch {
    throw new Error("Cannot reach the backend. Check that it is running on port 8000.");
  }

  if (res.status === 401 && token && !path.startsWith("/api/auth/")) {
    clearToken();
    onUnauthorized();
    throw new Error("Your session expired. Sign in again.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg.replace(/^Value error, /, "")).join(" ");
    } catch {
      /* keep statusText */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

const qs = (params) => new URLSearchParams(params).toString();
const json = (method, body) => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

// auth
export const register = (email, password) => request("/api/auth/register", json("POST", { email, password }));
export const login = (email, password) => request("/api/auth/login", json("POST", { email, password }));
export const getMe = () => request("/api/auth/me");

// market data
export const searchStocks = (q, market) => request(`/api/stocks/search?${qs({ q, market })}`);
export const getHistory = (ticker, market, period, interval) =>
  request(`/api/stocks/${encodeURIComponent(ticker)}/history?${qs({ market, period, interval })}`);
export const getProfile = (ticker, market) =>
  request(`/api/stocks/${encodeURIComponent(ticker)}/profile?${qs({ market })}`);

// research tasks
export const createTask = (ticker, market, period) => request("/api/tasks", json("POST", { ticker, market, period }));
export const listTasks = () => request("/api/tasks");

// research agents (Milestone 2)
// Milestone 3: the supervisor plans, runs, validates and retries the agents, then writes the report.
// Starting is asynchronous: poll getProgress until the workflow state is final.
export const startResearch = (taskId, { question = "", peers = "" } = {}) =>
  request(`/api/tasks/${encodeURIComponent(taskId)}/research`, json("POST", { question, peers }));
export const getProgress = (taskId) => request(`/api/tasks/${encodeURIComponent(taskId)}/progress`);
export const getReport = (taskId) => request(`/api/tasks/${encodeURIComponent(taskId)}/report`);
export const getCapabilities = () => request("/api/research/capabilities");
export const getAgentResults = (taskId) => request(`/api/tasks/${encodeURIComponent(taskId)}/agents`);

/** Download the Markdown report (an authenticated file, so it cannot be a plain link). */
export async function downloadReport(taskId, filename) {
  const token = getToken();
  const res = await fetch(`${BASE}/api/tasks/${encodeURIComponent(taskId)}/report?format=markdown`,
    { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!res.ok) throw new Error("The report could not be downloaded.");
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// watchlist (saved stocks)
export const listSaved = () => request("/api/saved");
export const addSaved = (ticker, market, name) => request("/api/saved", json("POST", { ticker, market, name }));
export const removeSaved = (ticker) => request(`/api/saved/${encodeURIComponent(ticker)}`, { method: "DELETE" });

// Milestone 4: evaluation (calculation accuracy, citation quality, workflow reliability)
export const getCalculationsCheck = () => request("/api/evaluation/calculations");
export const getEvaluationSummary = (limit) => request(`/api/evaluation/summary${limit ? `?${qs({ limit })}` : ""}`);

export const getAssistantReports = () => request("/api/assistant/reports");
export const getAssistantHistory = (taskId) => request(`/api/assistant/history?task_id=${encodeURIComponent(taskId)}`);
export const askAssistant = (taskId, question) =>
  request("/api/assistant/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task_id: taskId, question }) });
export const compareReports = (taskIds) =>
  request("/api/comparison", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task_ids: taskIds }) });
const send = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
export const getAlerts = () => request("/api/alerts");
export const getAlertEvents = () => request("/api/alerts/events");
export const createAlert = (rule) => request("/api/alerts", send("POST", rule));
export const checkAlerts = () => request("/api/alerts/check", { method: "POST" });
export const setAlertActive = (id, active) => request(`/api/alerts/${id}`, send("PUT", { active }));
export const deleteAlert = (id) => request(`/api/alerts/${id}`, { method: "DELETE" });
