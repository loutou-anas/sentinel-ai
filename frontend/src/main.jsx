import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, clearSession, signIn } from "./api";
import "./styles.css";
import MLWorkspace from "./MLWorkspace";
import MLOpsWorkspace from "./MLOpsWorkspace";
import ReplayWorkspace from "./ReplayWorkspace";
import { useLiveEvents } from "./useLiveEvents";

const severities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
const states = ["NEW", "ACKNOWLEDGED", "RESOLVED"];
const severityStyle = {
  LOW: "bg-sky-400/10 text-sky-300 border-sky-500/20",
  MEDIUM: "bg-amber-400/10 text-amber-300 border-amber-500/20",
  HIGH: "bg-orange-400/10 text-orange-300 border-orange-500/20",
  CRITICAL: "bg-rose-400/10 text-rose-300 border-rose-500/20",
};
const statusStyle = {
  NEW: "text-sky-300",
  ACKNOWLEDGED: "text-amber-300",
  RESOLVED: "text-emerald-300",
};
const labels = { NEW: "New", ACKNOWLEDGED: "Acknowledged", RESOLVED: "Resolved" };
const fieldClass = "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2.5 text-sm text-slate-100 placeholder:text-slate-500";

function Brand() {
  return (
    <div className="flex items-center gap-3">
      <div className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-400 font-bold text-slate-950">S</div>
      <div><div className="font-semibold">Sentinel AI</div><div className="text-xs text-slate-400">Security operations</div></div>
    </div>
  );
}

function Login({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      onLogin(await signIn(username.trim(), password));
    } catch (err) {
      clearSession();
      setError(err.status === 401 || err.status === 403 ? "Invalid credentials or operator role." :
        err.status === 429 ? "Too many attempts. Try again in a minute." : "Could not connect to the API.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="grid min-h-screen place-items-center bg-slate-950 px-5 py-12 text-slate-100">
      <section className="w-full max-w-md rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-2xl">
        <Brand/>
        <h1 className="mt-9 text-2xl font-semibold">Sign in</h1>
        <p className="mt-2 text-sm text-slate-400">Access the security operations dashboard.</p>
        <form className="mt-7 space-y-4" onSubmit={submit}>
          <label className="block text-sm text-slate-300">Username
            <input className={fieldClass + " mt-2 w-full"} autoComplete="username" required value={username} onChange={e => setUsername(e.target.value)}/>
          </label>
          <label className="block text-sm text-slate-300">Password
            <input className={fieldClass + " mt-2 w-full"} type="password" autoComplete="current-password" required value={password} onChange={e => setPassword(e.target.value)}/>
          </label>
          {error && <p role="alert" className="rounded-lg bg-rose-500/10 p-3 text-sm text-rose-300">{error}</p>}
          <button disabled={busy} className="w-full rounded-lg bg-emerald-400 px-4 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-60">
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}

function Metric({ label, value, color = "text-slate-100" }) {
  return <article className="rounded-xl border border-slate-800 bg-slate-900 p-5">
    <h2 className="text-xs font-medium text-slate-400">{label}</h2>
    <div className={"mt-3 text-3xl font-semibold tabular-nums " + color}>{value ?? "—"}</div>
  </article>;
}

function Dashboard({ user, onLogout, onOpenML, onOpenOps, onOpenReplay }) {
  const [filters, setFilters] = useState({ severity: "", status: "", search: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [summary, setSummary] = useState(null);
  const [health, setHealth] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState(null);
  const [generating, setGenerating] = useState(false);
  const [updated, setUpdated] = useState(null);
  const onLiveChange = React.useCallback(() => setRefreshKey(v => v + 1), []);
  const live = useLiveEvents("alerts", onLiveChange, onLogout);

  useEffect(() => {
    let active = true;
    let timer;
    async function load() {
      try {
        const params = new URLSearchParams({ page: String(page), page_size: "15" });
        for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
        const [result, totals, healthResult] = await Promise.all([
          api("/alerts/?" + params.toString()), api("/alerts/summary/"),
          api("/health/").catch(() => null),
        ]);
        if (!active) return;
        setData(result);
        setSummary(totals);
        setHealth(healthResult);
        setUpdated(new Date());
        setError("");
      } catch (err) {
        if (!active) return;
        if (err.status === 401) { onLogout(); return; }
        if (err.status === 404 && page > 1) { setPage(1); return; }
        setError("Could not refresh alerts. Check that the backend is running.");
      } finally {
        if (active) timer = setTimeout(load, live ? 60000 : 10000);
      }
    }
    load();
    return () => { active = false; clearTimeout(timer); };
  }, [page, filters, refreshKey, onLogout, live]);

  function updateFilter(key, value) {
    setPage(1);
    setFilters(previous => ({ ...previous, [key]: value }));
  }

  async function changeStatus(alert, status) {
    setPending(alert.id);
    setNotice("");
    try {
      await api("/alerts/" + alert.id + "/", {
        method: "PATCH", body: JSON.stringify({ status }),
      });
      setNotice("Alert status updated.");
      setRefreshKey(v => v + 1);
    } catch (err) {
      if (err.status === 401) onLogout();
      else setNotice("Could not update this alert.");
    } finally {
      setPending(null);
    }
  }

  async function generate() {
    setGenerating(true);
    setNotice("");
    try {
      await api("/alerts/generate/", { method: "POST" });
      setNotice("Demo alert queued. The dashboard updates when the worker saves it.");
      setRefreshKey(v => v + 1);
    } catch (err) {
      if (err.status === 401) onLogout();
      else setNotice("Could not queue the demo alert.");
    } finally {
      setGenerating(false);
    }
  }

  const pages = Math.max(1, Math.ceil((data?.count ?? 0) / 15));
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/60">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
          <Brand/>
          <div className="flex flex-wrap items-center gap-3">
            {user.role === "ADMIN" && <button onClick={onOpenReplay} className="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800">Traffic replay</button>}
            {user.role === "ADMIN" && <button onClick={onOpenOps} className="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800">Model operations</button>}
            <button onClick={onOpenML} className="rounded-lg border border-emerald-500/40 px-3 py-2 text-sm text-emerald-300 hover:bg-emerald-400/10">ML analysis</button>
            <div className="text-right">
              <div className="text-sm font-medium">{user.username}</div>
              <div className="text-xs text-slate-400">{user.role}</div>
            </div>
            <button onClick={onLogout} className="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800">Sign out</button>
          </div>
        </div>
      </header>
      <section className="mx-auto max-w-7xl px-5 py-10 sm:px-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm text-slate-400">
              <span className={"h-2 w-2 rounded-full " + (health?.status === "healthy" ? "bg-emerald-400" : "bg-amber-400")}/>
              {health?.status === "healthy" ? "Systems operational" : "System status unavailable"}
            </div>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">Security operations</h1>
          </div>
          <div className="flex flex-wrap gap-2">
            <span role="status" className={"inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm " + (live ? "text-emerald-300" : "text-amber-300")}><span className={"h-2 w-2 rounded-full " + (live ? "bg-emerald-400" : "bg-amber-400")}/>{live ? "Live" : "Polling fallback"}</span>
            <button onClick={() => setRefreshKey(v => v + 1)} className="rounded-lg border border-slate-700 px-4 py-2 text-sm hover:bg-slate-800">Refresh</button>
            {user.role === "ADMIN" && <button onClick={generate} disabled={generating} className="rounded-lg bg-emerald-400 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-50">Generate demo alert</button>}
          </div>
        </div>
        <div className="mt-6 rounded-lg border border-amber-500/20 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          Simulation mode: all alerts are synthetic, not detected attacks or ML predictions.
        </div>
        <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Metric label="Total alerts" value={summary?.total}/>
          <Metric label="New alerts" value={summary?.new} color="text-sky-300"/>
          <Metric label="Open critical" value={summary?.critical} color="text-rose-300"/>
          <Metric label="Resolved" value={summary?.resolved} color="text-emerald-300"/>
        </div>
        <section className="mt-8 overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-5 py-4">
            <div><h2 className="font-semibold">Alert queue</h2><p className="mt-1 text-xs text-slate-400">{data?.count ?? 0} matching alerts · {live ? "Live updates · 60s safety refresh" : "Connecting · 10s polling fallback"}</p></div>
            <div className="flex flex-wrap gap-2">
              <input aria-label="Search alerts" className={fieldClass} placeholder="Search IP or attack" value={filters.search} maxLength={100} onChange={e => updateFilter("search", e.target.value)}/>
              <select aria-label="Filter severity" className={fieldClass} value={filters.severity} onChange={e => updateFilter("severity", e.target.value)}>
                <option value="">All severities</option>
                {severities.map(s => <option key={s}>{s}</option>)}
              </select>
              <select aria-label="Filter status" className={fieldClass} value={filters.status} onChange={e => updateFilter("status", e.target.value)}>
                <option value="">All statuses</option>
                {states.map(s => <option key={s} value={s}>{labels[s]}</option>)}
              </select>
            </div>
          </div>
          {error && <p role="alert" className="px-5 py-3 text-sm text-rose-300">{error}</p>}
          {notice && <p role="status" className="px-5 py-3 text-sm text-slate-300">{notice}</p>}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="bg-slate-950/50 text-xs text-slate-400">
                <tr>{["Time", "Attack", "Severity", "Source IP", "Destination IP", "Status", "Action"].map(h => <th scope="col" className="px-4 py-3 font-medium" key={h}>{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {(data?.results ?? []).map(alert => <tr key={alert.id} className="hover:bg-slate-800/40">
                  <td className="whitespace-nowrap px-4 py-3 text-slate-400">{new Date(alert.created_at).toLocaleString(undefined, {dateStyle:"short",timeStyle:"medium",timeZone:"Africa/Casablanca"})}</td>
                  <td className="px-4 py-3"><div className="font-medium">{alert.attack_type}</div><div className="mt-1 text-xs text-slate-400">{alert.protocol} · {alert.source}</div></td>
                  <td className="px-4 py-3"><span className={"rounded-full border px-2 py-1 text-xs font-medium " + severityStyle[alert.severity]}>{alert.severity}</span></td>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs">{alert.source_ip}</td>
                  <td className="whitespace-nowrap px-4 py-3 font-mono text-xs">{alert.destination_ip}</td>
                  <td className={"px-4 py-3 text-sm " + statusStyle[alert.status]}>{labels[alert.status]}</td>
                  <td className="px-4 py-3">
                    {alert.status === "RESOLVED" ? <span className="text-xs text-slate-500">Closed</span> :
                      <button disabled={pending !== null} onClick={() => changeStatus(alert, alert.status === "NEW" ? "ACKNOWLEDGED" : "RESOLVED")}
                        className="whitespace-nowrap rounded-md border border-slate-700 px-3 py-1.5 text-xs hover:bg-slate-800 disabled:opacity-50">
                        {pending === alert.id ? "Saving…" : alert.status === "NEW" ? "Acknowledge" : "Resolve"}
                      </button>}
                  </td>
                </tr>)}
                {(!data || data.results.length === 0) && <tr><td colSpan="7" className="px-5 py-14 text-center text-slate-400">{!data && !error ? "Loading alerts…" : "No alerts match your filters."}</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 px-5 py-4 text-xs text-slate-400">
            <span>{updated ? "Last updated " + updated.toLocaleTimeString(undefined, {timeZone:"Africa/Casablanca"}) : "Waiting for data"}</span>
            <div className="flex items-center gap-3">
              <button disabled={page === 1} onClick={() => setPage(p => p - 1)} className="rounded-md border border-slate-700 px-3 py-1.5 disabled:opacity-40">Previous</button>
              <span>Page {page} of {pages}</span>
              <button disabled={!data?.next} onClick={() => setPage(p => p + 1)} className="rounded-md border border-slate-700 px-3 py-1.5 disabled:opacity-40">Next</button>
            </div>
          </div>
        </section>
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState(null);
  const [view, setView] = useState("alerts");
  const logout = React.useCallback(() => { clearSession(); setUser(null); setView("alerts"); }, []);
  if (!user) return <Login onLogin={setUser}/>;
  if (view === "replay" && user.role === "ADMIN") return <ReplayWorkspace user={user} onLogout={logout} onBack={()=>setView("alerts")} onML={()=>setView("ml")}/>;
  if (view === "ops" && user.role === "ADMIN") return <MLOpsWorkspace user={user} onLogout={logout} onBack={() => setView("alerts")} onML={() => setView("ml")}/>;
  if (view === "ml") return <MLWorkspace user={user} onLogout={logout} onBack={() => setView("alerts")} onOpenOps={() => setView("ops")}/>;
  return <Dashboard user={user} onLogout={logout} onOpenML={() => setView("ml")} onOpenOps={() => setView("ops")} onOpenReplay={() => setView("replay")}/>;
}

createRoot(document.getElementById("root")).render(<App />);
