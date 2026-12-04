import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { get } from "./lib/api";
import CheckPage from "./pages/Check";
import CataloguePage from "./pages/Catalogue";
import ReviewPage from "./pages/Review";
import AssistantPage from "./pages/Assistant";
import RedTeamPage from "./pages/RedTeam";
import ReportsPage from "./pages/Reports";
import IntegratePage from "./pages/Integrate";

const NAV = [
  ["/", "01", "Check a listing"],
  ["/assistant", "02", "Shop assistant"],
  ["/redteam", "03", "Red-team studio"],
  ["/catalogue", "04", "Catalogue scan"],
  ["/review", "05", "Review queue"],
  ["/reports", "06", "Reports"],
  ["/integrate", "07", "Integrate"],
] as const;

export default function App() {
  const [cfg, setCfg] = useState<{ profile: string; pack: string } | null>(null);
  const [stats, setStats] = useState<Record<string, number> | null>(null);
  useEffect(() => {
    get<{ profile: string; pack: string }>("/config").then(setCfg).catch(() => setCfg(null));
    const tick = () => get<Record<string, number>>("/stats").then(setStats).catch(() => {});
    tick();
    const t = setInterval(tick, 5000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="min-h-full md:grid md:grid-cols-[250px_1fr]">
      <aside className="md:sticky md:top-0 md:h-screen border-b md:border-b-0 md:border-r border-rule bg-paper-2/60 backdrop-blur px-5 py-6 flex md:flex-col gap-6 overflow-x-auto">
        <div className="shrink-0">
          <div className="flex items-center gap-2">
            <img src="/favicon.svg" className="h-8 w-8" alt="" />
            <div className="display text-2xl leading-none">Trust<span className="italic text-signal">Lens</span></div>
          </div>
          <p className="mt-2 text-xs text-ink-2 max-w-[200px] hidden md:block">Evidence before answers. Every listing is checked before an AI is allowed to use it.</p>
        </div>
        <nav className="flex md:flex-col gap-1 shrink-0">
          {NAV.map(([to, n, label]) => (
            <NavLink key={to} to={to} end={to === "/"}
              className={({ isActive }) => `group flex items-center gap-3 rounded-lg px-3 py-2 text-sm whitespace-nowrap transition ${isActive ? "bg-ink text-paper" : "hover:bg-ink/5"}`}>
              <span className="mono text-[10px] opacity-60">{n}</span>{label}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto hidden md:block space-y-3">
          {stats && (
            <div className="panel p-3">
              <div className="eyebrow mb-2">Live catalogue</div>
              <div className="grid grid-cols-3 gap-1 text-center">
                <div><div className="display text-xl text-verified">{stats.trusted}</div><div className="mono text-[9px] text-ink-3">VERIFIED</div></div>
                <div><div className="display text-xl text-caution">{stats.suspicious}</div><div className="mono text-[9px] text-ink-3">REVIEW</div></div>
                <div><div className="display text-xl text-quarantine">{stats.quarantined}</div><div className="mono text-[9px] text-ink-3">BLOCKED</div></div>
              </div>
            </div>
          )}
          {cfg && <div className="mono text-[10px] text-ink-3">pack: {cfg.pack} · profile: {cfg.profile}</div>}
        </div>
      </aside>
      <main className="px-5 md:px-10 py-8 max-w-[1250px]">
        <Routes>
          <Route path="/" element={<CheckPage />} />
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
