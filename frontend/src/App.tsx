import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import OverviewPage from "./pages/Overview";
import CheckPage from "./pages/Check";
import CataloguePage from "./pages/Catalogue";
import ReviewPage from "./pages/Review";
import AssistantPage from "./pages/Assistant";
import RedTeamPage from "./pages/RedTeam";
import ReportsPage from "./pages/Reports";
import IntegratePage from "./pages/Integrate";
import { useDomain } from "./lib/domain";
import { Wordmark } from "./components/ui";

const NAV = [
  ["/", "Overview"],
  ["/inspect", "Inspect"],
  ["/assistant", "Assistant"],
  ["/redteam", "Red team"],
  ["/catalogue", "Catalogue"],
  ["/review", "Review"],
  ["/reports", "Reports"],
  ["/integrate", "Integrate"],
] as const;

function Announcement() {
  const { stats, noun, nouns } = useDomain();
  const msgs = [
    `Every ${noun} checked before an AI reads it`,
    ...(stats ? [`${stats.total} ${nouns} screened`, `${stats.quarantined} caught`, `${stats.suspicious} in review`] : []),
  ];
  const run = msgs.map((m, i) => <span key={i} className="px-10">{m}<span className="ml-20 opacity-40">✦</span></span>);
  return (
    <div className="h-8 overflow-hidden bg-ink text-paper">
      <div className="marquee h-8 items-center text-[10.5px] font-medium uppercase tracking-[0.16em] whitespace-nowrap">{run}{run}{run}</div>
    </div>
  );
}

function Header() {
  const { stats } = useDomain();
  return (
    <header className="sticky top-0 z-40 border-b border-rule bg-paper/95 backdrop-blur-sm">
      <div className="mx-auto grid h-14 max-w-[1440px] grid-cols-[1fr_auto] items-center px-4 md:grid-cols-[1fr_auto_1fr] md:px-8">
        <span className="hidden md:block" />
        <NavLink to="/" className="justify-self-start md:justify-self-center" aria-label="Caught in 4K, home"><Wordmark /></NavLink>
        <div className="flex justify-end">
          <NavLink to="/review" className="link">Review ({stats?.suspicious ?? 0})</NavLink>
        </div>
      </div>
      <nav className="mx-auto flex h-10 max-w-[1440px] items-center gap-7 overflow-x-auto px-4 md:justify-center md:gap-10 md:px-8">
        {NAV.map(([to, label]) => (
          <NavLink key={to} to={to} end={to === "/"}
            className={({ isActive }) => `group shrink-0 text-[11px] font-medium uppercase tracking-[0.14em] ${isActive ? "text-ink" : "text-ink-2 hover:text-ink"}`}>
            {({ isActive }) => <span className={`underline-grow pb-1 ${isActive ? "on" : ""}`}>{label}</span>}
          </NavLink>
        ))}
      </nav>
    </header>
  );
}

export default function App() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return (
    <div className="flex min-h-screen flex-col lg:h-dvh lg:min-h-0 lg:overflow-hidden">
      <Announcement />
      <Header />
      <main className="mx-auto w-full min-w-0 max-w-[1440px] flex-1 px-4 py-8 md:px-8 lg:min-h-0 lg:overflow-hidden lg:py-6">
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/inspect" element={<CheckPage />} />
          <Route path="/assistant" element={<AssistantPage />} />
          <Route path="/redteam" element={<RedTeamPage />} />
          <Route path="/catalogue" element={<CataloguePage />} />
          <Route path="/review" element={<ReviewPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/integrate" element={<IntegratePage />} />
        </Routes>
      </main>
    </div>
  );
}
