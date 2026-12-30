import { useEffect } from "react";
import { useRoute } from "../lib/router.js";
import AssistantPage from "../pages/AssistantPage.jsx";
import ComparePage from "../pages/ComparePage.jsx";
import FundamentalPage from "../pages/FundamentalPage.jsx";
import HistoryPage from "../pages/HistoryPage.jsx";
import NewsPage from "../pages/NewsPage.jsx";
import OverviewPage from "../pages/OverviewPage.jsx";
import EvaluationPage from "../pages/EvaluationPage.jsx";
import ReportPage from "../pages/ReportPage.jsx";
import WatchlistPage from "../pages/WatchlistPage.jsx";
import ResearchPage from "../pages/ResearchPage.jsx";
import RiskPage from "../pages/RiskPage.jsx";
import TechnicalPage from "../pages/TechnicalPage.jsx";
import IndexStrip from "./IndexStrip.jsx";
import Header from "./Header.jsx";
import Sidebar from "./Sidebar.jsx";

const PAGES = {
  "/overview": OverviewPage, "/research": ResearchPage, "/technical": TechnicalPage, "/fundamental": FundamentalPage,
  "/news": NewsPage, "/risk": RiskPage, "/report": ReportPage, "/history": HistoryPage, "/compare": ComparePage, "/assistant": AssistantPage, "/watchlist": WatchlistPage, "/evaluation": EvaluationPage,
};

export default function Shell({ user, onLogout }) {
  const path = useRoute();
  const Page = PAGES[path];
  useEffect(() => { window.scrollTo(0, 0); }, [path]);

  return (
    <div className="app-frame min-h-screen">
      <Sidebar path={path} />
      <div className="lg:pl-52">
      <Header user={user} onLogout={onLogout} />
      <IndexStrip />
      <div>
        <main className="app-main mx-auto max-w-[1320px] px-4 py-7 sm:px-6 "><div key={path} className="page"><Page /></div></main>
      </div>
      
      </div>
    </div>
  );
}
