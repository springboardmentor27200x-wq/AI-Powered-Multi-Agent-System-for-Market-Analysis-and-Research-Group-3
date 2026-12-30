import { useState } from "react";
import { login, register, setToken } from "../api.js";
import Icon from "./Icon.jsx";
import "./auth.css";
import { Brand } from "./Sidebar.jsx";

const FEATURES = [
  ["grid", "Multi-Agent Stock Research"], ["trend", "AI-Powered Market Intelligence"],
  ["file", "Evidence-Based Analysis"], ["shield", "Unified Risk Insights"],
];

export default function AuthPage({ onAuth }) {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const isLogin = mode === "login";

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (!email.trim() || !password) return setError("Enter your email and password.");
    if (!isLogin && password.length < 8) return setError("Use at least 8 characters for your password.");
    setBusy(true);
    try {
      const res = await (isLogin ? login : register)(email.trim(), password);
      setToken(res.access_token);
      onAuth(res.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function switchMode() {
    setMode(isLogin ? "register" : "login");
    setError("");
    setShow(false);
  }

  return (
    <div className="auth">
      <aside className="auth-brand">
        <Brand />
        <div className="my-auto py-8">
          <h1>See Beyond the Market Noise.</h1>
          <p className="mt-4 max-w-md text-muted">Four specialised agents study technicals, fundamentals, news and risk, then bring the evidence together in one report.</p>
          <svg className="auth-chart" viewBox="0 0 600 220" aria-hidden="true">
            <defs>
              <linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#00d6a0" stopOpacity=".25" /><stop offset="1" stopColor="#00d6a0" stopOpacity="0" /></linearGradient>
            </defs>
            <path d="M0 40H600M0 100H600M0 160H600M100 0V220M250 0V220M400 0V220M550 0V220" stroke="#23334a" fill="none" />
            <path d="M0 180L60 150L110 166L170 112L230 130L300 82L360 104L430 58L500 76L590 24V220H0Z" fill="url(#fill)" />
            <path className="line" d="M0 180L60 150L110 166L170 112L230 130L300 82L360 104L430 58L500 76L590 24" pathLength="1" />
            <path d="M0 196C90 190 130 150 220 156S340 128 420 112S520 110 600 84" stroke="#16b8d4" strokeDasharray="3 6" fill="none" />
            {[[170, 112], [300, 82], [430, 58], [590, 24]].map(([x, y]) => <circle key={x} className="dot" cx={x} cy={y} r="4.5" />)}
          </svg>
          <ul className="auth-features">
            {FEATURES.map(([icon, text]) => <li key={text}><Icon name={icon} size={16} className="shrink-0 text-gain" />{text}</li>)}
          </ul>
        </div>
        
      </aside>

      <main className="auth-main">
        <div key={mode} className="auth-card">
          <div className="mb-7 lg:hidden"><Brand /></div>
          <h2 className="text-2xl font-semibold tracking-tight">{isLogin ? "Welcome Back" : "Create your account"}</h2>
          <p className="mt-1.5 text-sm text-muted">{isLogin ? "Sign in to continue your research." : "Start researching listed companies with MarketPulse."}</p>

          <form onSubmit={submit} className="mt-7 space-y-4" noValidate aria-busy={busy}>
            <div>
              <label htmlFor="email" className="text-sm font-medium">Email</label>
              <div className="auth-field">
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 7 9-7" /></svg>
                <input id="email" type="email" required autoComplete="email" placeholder="you@example.com" value={email} onChange={(e) => setEmail(e.target.value)} />
              </div>
            </div>
            <div>
              <label htmlFor="password" className="text-sm font-medium">Password</label>
              <div className="auth-field">
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
                <input id="password" type={show ? "text" : "password"} required autoComplete={isLogin ? "current-password" : "new-password"}
                       aria-describedby={isLogin ? undefined : "hint"} value={password} onChange={(e) => setPassword(e.target.value)} />
                <button type="button" onClick={() => setShow((v) => !v)} aria-pressed={show} aria-label="Show password" className="text-xs font-medium text-muted hover:text-ink">{show ? "Hide" : "Show"}</button>
              </div>
              {!isLogin && <p id="hint" className="mt-1.5 text-xs text-muted">At least 8 characters.</p>}
            </div>
            {error && <p role="alert" className="rounded-lg border border-loss/40 bg-loss-soft px-3 py-2 text-sm text-loss">{error}</p>}
            <button type="submit" disabled={busy} className="auth-submit">
              {busy && <Icon name="refresh" size={16} className="animate-spin" />}
              {isLogin ? (busy ? "Signing in" : "Sign In") : busy ? "Creating account" : "Create account"}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-muted">
            {isLogin ? "New to MarketPulse?" : "Already have an account?"}{" "}
            <button type="button" onClick={switchMode} disabled={busy} className="font-medium text-accent hover:underline">{isLogin ? "Create an account" : "Sign in"}</button>
          </p>
        </div>
      </main>
    </div>
  );
}
