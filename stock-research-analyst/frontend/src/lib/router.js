import { useEffect, useState } from "react";

// Hash routing (#/technical) keeps deep links working with no extra dependency or server config.
export const ROUTES = [
  { path: "/overview", label: "Overview", icon: "grid" },
  { path: "/research", label: "Stock research", icon: "search" },
  { path: "/technical", label: "Technical analysis", icon: "trend", agent: "technical" },
  { path: "/fundamental", label: "Fundamental analysis", icon: "bank", agent: "fundamental" },
  { path: "/news", label: "News & sentiment", icon: "news", agent: "news" },
  { path: "/risk", label: "Risk analysis", icon: "shield", agent: "risk" },
  { path: "/report", label: "Research report", icon: "file" },
  { path: "/assistant", label: "AI assistant", icon: "search" },
  { path: "/compare", label: "Compare", icon: "grid" },
  { path: "/history", label: "Research history", icon: "history" },
  { path: "/watchlist", label: "Watchlist", icon: "star" },
  { path: "/evaluation", label: "Evaluation", icon: "gauge" },
];

const read = () => {
  const h = window.location.hash.replace(/^#/, "");
  return ROUTES.some((r) => r.path === h) ? h : "/overview";
};

export function useRoute() {
  const [path, setPath] = useState(read);
  useEffect(() => {
    const onChange = () => setPath(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return path;
}

export const navigate = (path) => { window.location.hash = path; };
