import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const services = [
  ["api", "Django API"],
  ["database", "MySQL"],
  ["redis", "Redis"],
];

function App() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);
  const [checkedAt, setCheckedAt] = useState(null);
  const [busy, setBusy] = useState(false);

  async function refresh() {
    setBusy(true);
    setError(false);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 7000);
    try {
      const response = await fetch("/api/health/", {
        cache: "no-store", signal: controller.signal,
      });
      if (![200, 503].includes(response.status)) throw new Error("Unexpected response");
      setData(await response.json());
      setCheckedAt(new Date());
    } catch {
      setError(true);
      setData(null);
    } finally {
      clearTimeout(timer);
      setBusy(false);
    }
  }

  useEffect(() => { refresh(); }, []);
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/60">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
          <div className="flex items-center gap-3">
            <div className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-400 font-bold text-slate-950">S</div>
            <div><p className="font-semibold">Sentinel AI</p><p className="text-xs text-slate-400">Network intrusion detection</p></div>
          </div>
          <span className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300">Local development</span>
        </div>
      </header>
      <section className="mx-auto max-w-6xl px-6 py-12">
        <p className="text-sm font-medium text-emerald-400">System health</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">Infrastructure dashboard</h1>
        <div className="mt-7 flex flex-wrap items-center justify-between gap-3">
          <p role="status" className="text-sm text-slate-300">
            {busy ? "Checking services…" : error ? "API unavailable" : data?.status === "healthy" ? "All checked services operational" : "One or more dependencies unavailable"}
          </p>
          <button onClick={refresh} disabled={busy}
            className="rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium hover:bg-slate-800 disabled:opacity-50">
            Refresh status
          </button>
        </div>
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          {services.map(([key, name]) => {
            const value = data?.checks?.[key];
            const status = typeof value === "boolean" ? (value ? "Operational" : "Unavailable") : "Unknown";
            return (
              <article key={key} className="rounded-xl border border-slate-800 bg-slate-900 p-5">
                <h2 className="text-sm text-slate-400">{name}</h2>
                <div className="mt-4 flex items-center gap-2">
                  <span className={"h-2.5 w-2.5 rounded-full " + (value === true ? "bg-emerald-400" : value === false ? "bg-rose-400" : "bg-slate-500")} />
                  <p className="font-semibold">{status}</p>
                </div>
              </article>
            );
          })}
        </div>
        <p className="mt-4 text-xs text-slate-500">
          {checkedAt ? "Last response: " + checkedAt.toLocaleTimeString() : "Waiting for a successful API response"}
        </p>
        <div className="mt-10 rounded-xl border border-slate-800 bg-slate-900/50 p-6">
          <h2 className="text-lg font-semibold">Detection pipeline</h2>
          <p className="mt-2 text-sm text-slate-400">No model or network alerts are connected yet. This first milestone validates the underlying services.</p>
          <div className="mt-5 grid gap-3 text-sm sm:grid-cols-4">
            {["Ingest flows", "Train model", "Score traffic", "Investigate alerts"].map((label) => (
              <div key={label} className="rounded-lg border border-dashed border-slate-700 px-4 py-3 text-slate-400">{label}</div>
            ))}
          </div>
        </div>
      </section>
    </main>
  );
}
createRoot(document.getElementById("root")).render(<App />);
