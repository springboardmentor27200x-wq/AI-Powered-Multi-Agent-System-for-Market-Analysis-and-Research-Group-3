import { useEffect, useState } from "react";
import { clearToken, getMe, getToken, setUnauthorizedHandler } from "./api.js";
import AuthPage from "./components/AuthPage.jsx";
import Shell from "./components/Shell.jsx";
import { ResearchProvider } from "./state/ResearchContext.jsx";

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(!!getToken());

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    if (!getToken()) return;
    getMe().then(setUser).catch(() => clearToken()).finally(() => setBooting(false));
  }, []);

  function logout() {
    clearToken();
    setUser(null);
  }

  if (booting) return <p className="p-8 text-muted" role="status">Loading…</p>;
  if (!user) return <AuthPage onAuth={setUser} />;
  // key resets all research state when a different account signs in
  return (
    <ResearchProvider key={user.user_id} user={user}>
      <Shell user={user} onLogout={logout} />
    </ResearchProvider>
  );
}
