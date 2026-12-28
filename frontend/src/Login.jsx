import React, { useState } from 'react';
import { BarChart3 } from 'lucide-react';

const API_BASE = (import.meta.env.VITE_API_URL || 'https://stock-research-backend-m197.onrender.com').replace(/\/+$/, '');

export default function Login({ onLogin }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isReset, setIsReset] = useState(false);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [busy, setBusy] = useState(false);

  const parseError = async (res, fallback) => {
    const data = await res.json().catch(() => null);
    const detail = data?.detail;
    if (Array.isArray(detail)) {
      return detail.map((d) => d.msg.replace(/^Value error, /, '')).join('. ');
    }
    return detail || `${fallback} (HTTP ${res.status})`;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setInfo('');

    const cleanEmail = email.trim().toLowerCase();
    if (password.length < 8) {
      setError('Password must be at least 8 characters (1 uppercase, 1 lowercase & 1 number)');
      return;
    }

    setBusy(true);
    try {
      if (isReset) {
        const resetRes = await fetch(`${API_BASE}/api/auth/reset-password`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: cleanEmail, password }),
        });
        if (!resetRes.ok) {
          throw new Error(await parseError(resetRes, 'Could not reset password'));
        }
        setIsReset(false);
        setInfo('Password updated! Logging you in...');
      }

      let res = await fetch(`${API_BASE}/api/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: cleanEmail, password }),
      });

      if (res.status === 401) {
        const regRes = await fetch(`${API_BASE}/api/auth/register`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: cleanEmail, password }),
        });
        if (regRes.ok) {
          res = regRes;
          setInfo('Account created successfully');
        } else if (regRes.status === 409) {
          throw new Error('This email is already registered with a different password. Click "Forgot / Reset Password?" below.');
        } else {
          // Exact register error yahan dikhega
          throw new Error(await parseError(regRes, 'Registration failed'));
        }
      }

      if (!res.ok) {
        throw new Error(await parseError(res, 'Login failed'));
      }

      const data = await res.json();
      localStorage.setItem('session', JSON.stringify(data));
      localStorage.setItem('token', data.access_token);
      localStorage.setItem('user', JSON.stringify(data.user));
      onLogin(data.user);
    } catch (err) {
      setError(err.message || 'Unable to connect to backend server');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0f172a] text-gray-100 font-sans flex items-center justify-center px-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-md bg-[#1e293b] rounded-2xl px-10 py-12 shadow-2xl"
      >
        <div className="flex flex-col items-center text-center mb-10">
          <BarChart3 className="w-14 h-14 text-blue-500 mb-6" strokeWidth={2.5} />
          <h1 className="text-3xl font-semibold text-white mb-2">Stock Research Analyst</h1>
          <p className="text-slate-400 text-sm">
            {isReset ? 'Reset Account Password' : 'Multi-Agent Research & Workspace'}
          </p>
        </div>

        <label className="block text-center text-sm text-slate-300 mb-2">Email Address</label>
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
          className="w-full mb-6 bg-[#e8eefc] text-black rounded-lg px-4 py-3.5 focus:outline-none focus:ring-2 focus:ring-white"
        />

        <label className="block text-center text-sm text-slate-300 mb-2">
          {isReset ? 'New Password' : 'Password'}
        </label>
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          className="w-full mb-6 bg-[#e8eefc] text-black rounded-lg px-4 py-3.5 focus:outline-none focus:ring-2 focus:ring-white"
        />

        {error && <p className="text-rose-400 text-sm text-center mb-4">{error}</p>}
        {info && <p className="text-emerald-400 text-sm text-center mb-4">{info}</p>}

        <button
          type="submit"
          disabled={busy}
          className="w-full bg-blue-500 hover:bg-blue-600 disabled:opacity-50 text-white font-bold py-3.5 rounded-lg transition-colors"
        >
          {busy ? 'Please wait...' : isReset ? 'Update Password & Login' : 'Login / Register'}
        </button>

        <button
          type="button"
          onClick={() => {
            setIsReset((r) => !r);
            setError('');
            setInfo('');
          }}
          className="w-full mt-4 text-sm text-blue-400 hover:text-blue-300 underline"
        >
          {isReset ? 'Back to Login' : 'Forgot / Reset Password?'}
        </button>
      </form>
    </div>
  );
}