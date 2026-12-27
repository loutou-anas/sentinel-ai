import React, { useCallback, useEffect, useState } from "react";
import { useLiveEvents } from "./useLiveEvents";
import { api } from "./api";

const button = "rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed";
const colors = { QUEUED: "text-sky-300", RUNNING: "text-amber-300", COMPLETED: "text-emerald-300", FAILED: "text-rose-300" };
const format = (value) => Number.isFinite(value) ? (value * 100).toFixed(2) + "%" : "—";
const number = (value) => Number.isFinite(value) ? value.toLocaleString() : "—";
const statusLabel = (value) => ({ATTACK_CANDIDATE:"Attack candidate",BENIGN_CANDIDATE:"Benign candidate",ABSTAIN:"Abstain"}[value] || value);

function MetricTable({ meta }) {
  const sections = [
    ["Grouped development", meta.development_metrics],
    ["Unseen capture day", meta.full_holdout_metrics],
    ["Novel unique flows", meta.novel_holdout_metrics],
  ];
  return <div className="overflow-x-auto">
    <table className="w-full min-w-[590px] text-left text-sm">
      <thead className="text-xs text-slate-400"><tr>
        <th className="py-3 font-medium">Evaluation</th>
        {["Accuracy", "Precision", "Recall", "F1", "FPR"].map(x => <th key={x} className="px-3 py-3 font-medium">{x}</th>)}
      </tr></thead>
      <tbody className="divide-y divide-slate-800">{sections.map(([name,m]) =>
        <tr key={name}><td className="py-3 text-slate-300">{name}</td>
          {["accuracy","precision_attack","recall_attack","f1_attack","false_positive_rate"].map(k =>
            <td key={k} className={"px-3 py-3 tabular-nums " + (name==="Novel unique flows" && k==="recall_attack" ? "text-rose-300" : "")}>{format(m?.[k])}</td>)}
        </tr>)}</tbody>
    </table>
  </div>;
}

export default function MLWorkspace({ user, onLogout, onBack, onOpenOps }) {
  const [meta,setMeta] = useState(null);
  const [metaError,setMetaError] = useState("");
  const [batches,setBatches] = useState([]);
  const [selected,setSelected] = useState(null);
  const [file,setFile] = useState(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const [pollError,setPollError] = useState("");
  const [notice,setNotice] = useState("");
  const [refresh,setRefresh] = useState(0);
  const [pendingId,setPendingId] = useState(null);
  const [liveRevision,setLiveRevision] = useState(0);
  const onLiveChange = useCallback(() => setLiveRevision(v => v + 1), []);
  const live = useLiveEvents("batches", onLiveChange, onLogout);

  useEffect(() => {
    let active = true;
    api("/ml/models/current/").then(result => {
      if(active){setMeta(result);setMetaError("");}
    }).catch(err => {
      if(!active)return;
      if(err.status===401) onLogout();
      else {setMeta(null);setMetaError(err.message || "Experimental model is unavailable.");}
    });
    return () => { active=false; };
  }, [onLogout,refresh]);

  useEffect(() => {
    let active=true,timer;
    async function poll(){
      try {
        const response=await api("/data/uploads/?page_size=25");
        if(!active)return;
        setBatches(response.results || []);
        setPollError("");
      } catch(err){
        if(!active)return;
        if(err.status===401)onLogout();
        else setPollError(err.message || "Could not retrieve batch jobs.");
      } finally{
        if(active)timer=setTimeout(poll,live ? 60000 : 5000);
      }
    }
    poll();
    return ()=>{active=false;clearTimeout(timer);};
  },[refresh,liveRevision,onLogout,live]);

  const detail=batches.find(batch=>batch.id===selected);
  async function submit(event){
    event.preventDefault();
    const form=event.currentTarget;
    if(!file || !meta || busy)return;
    setBusy(true);setError("");setNotice("");
    try{
      const body=new FormData();
      body.append("file",file);
      const batch=await api("/data/uploads/",{method:"POST",body});
      setSelected(batch.id);
      setFile(null);form.reset();
      setNotice("CSV accepted. Scoring status will refresh automatically.");
      setRefresh(v=>v+1);
    }catch(err){
      if(err.status===401)onLogout();
      else setError(err.message || "Upload failed.");
    }finally{setBusy(false);}
  }
  async function download(id){
    setPendingId(id);setError("");
    try{
      const blob=await api("/data/uploads/"+id+"/result/",{responseType:"blob"});
      const url=URL.createObjectURL(blob);
      const a=document.createElement("a");a.href=url;a.download="sentinel-"+id+".csv";
      document.body.appendChild(a);a.click();a.remove();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(err){
      if(err.status===401)onLogout();else setError(err.message || "Download failed.");
    }finally{setPendingId(null);}
  }
  async function remove(batch){
    if(!window.confirm("Delete this finished batch and its stored CSV files?"))return;
    setPendingId(batch.id);setError("");
    try{
      await api("/data/uploads/"+batch.id+"/",{method:"DELETE"});
      if(selected===batch.id)setSelected(null);
      setRefresh(v=>v+1);
    }catch(err){
      if(err.status===401)onLogout();else setError(err.message || "Delete failed.");
    }finally{setPendingId(null);}
  }
  return <main className="min-h-screen bg-slate-950 text-slate-100">
    <header className="border-b border-slate-800 bg-slate-900/60">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
        <div className="flex items-center gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-400 font-bold text-slate-950">S</div><div><div className="font-semibold">Sentinel AI</div><div className="text-xs text-slate-400">ML analysis</div></div></div>
        <div className="flex flex-wrap items-center gap-3">
          <button onClick={onBack} className={button}>Security operations</button>
          {user.role==="ADMIN"&&<button onClick={onOpenOps} className={button}>Model operations</button>}
          <div className="text-right"><div className="text-sm font-medium">{user.username}</div><div className="text-xs text-slate-400">{user.role}</div></div>
          <button onClick={onLogout} className={button}>Sign out</button>
        </div>
      </div>
    </header>
    <section className="mx-auto max-w-7xl px-5 py-9 sm:px-8">
      <div className="flex items-center justify-between gap-4"><h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">ML analysis</h1>
        <div className="flex flex-wrap items-center gap-2"><span role="status" className={"inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm " + (live ? "text-emerald-300" : "text-amber-300")}><span className={"h-2 w-2 rounded-full " + (live ? "bg-emerald-400" : "bg-amber-400")}/>{live ? "Live" : "Polling fallback"}</span><button className={button} onClick={()=>setRefresh(v=>v+1)}>Refresh</button></div></div>
      <div role="note" className="mt-5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-amber-200">
        Experimental batch analysis only. The candidate did not meet unseen-traffic research targets and is not approved for deployment. Predictions are not verified incidents and do not create alerts or block traffic.
      </div>
      <section className="mt-6 rounded-xl border border-slate-800 bg-slate-900 p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div><h2 className="font-semibold">Frozen model</h2>
            {meta && <><div className="mt-2 text-lg font-semibold">{meta.model === "random_forest" ? "Random Forest" : meta.model}</div>
              <p className="mt-1 font-mono text-xs text-slate-400">{meta.run_id}</p>
              <p className="mt-2 text-sm text-slate-300">{meta.features.length} features · Threshold {meta.threshold.toFixed(4)}</p></>}
          </div>
          <span className="rounded-full bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-300">NOT APPROVED</span>
        </div>
        {metaError && <p role="alert" className="mt-4 text-sm text-rose-300">{metaError}</p>}
        {!meta&&!metaError&&<p className="mt-4 text-sm text-slate-400">Loading model metadata…</p>}
        {meta&&<><div className="mt-5 border-t border-slate-800"><MetricTable meta={meta}/></div>
          <details className="mt-3 text-sm"><summary className="cursor-pointer text-slate-300">Required CSV feature columns ({meta.features.length})</summary>
            <div className="mt-3 flex flex-wrap gap-2">{meta.features.map(c=><span key={c} className="rounded border border-slate-700 px-2 py-1 text-xs text-slate-300">{c}</span>)}</div>
          </details></>}
      </section>
      <section className="mt-6 rounded-xl border border-slate-800 bg-slate-900 p-5">
        <h2 className="font-semibold">Analyse CSV flows</h2>
        <p className="mt-2 text-sm text-slate-400">UTF-8 CICFlowMeter CSV · 10 MiB maximum · 10,000 flows maximum. Labels and network identifiers are ignored by the model.</p>
        <form onSubmit={submit} className="mt-4 flex flex-wrap items-center gap-3">
          <input aria-label="CSV dataset" className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 p-2 text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-100" type="file" accept=".csv,text/csv" required onChange={e=>setFile(e.target.files?.[0]||null)}/>
          <button disabled={!meta||!file||busy} className="rounded-lg bg-emerald-400 px-4 py-3 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-40">{busy?"Uploading…":"Run batch analysis"}</button>
        </form>
        {error&&<p role="alert" className="mt-3 rounded bg-rose-500/10 p-3 text-sm text-rose-300">{error}</p>}
        {notice&&<p role="status" className="mt-3 text-sm text-slate-300">{notice}</p>}
      </section>
      <section className="mt-6 overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
        <div className="border-b border-slate-800 p-5"><h2 className="font-semibold">Batch jobs</h2><p className="mt-1 text-xs text-slate-400">{live ? "Live updates · 60s safety refresh" : "5s polling fallback"} · {user.role==="ADMIN"?"All operator jobs":"Your jobs"}</p></div>
        {pollError&&<p role="alert" className="px-5 py-3 text-sm text-rose-300">{pollError}</p>}
        <div className="overflow-x-auto"><table className="w-full min-w-[750px] text-left text-sm">
          <thead className="bg-slate-950/50 text-xs text-slate-400"><tr>{["File","Status","Flows","Attack candidates","Abstained","Actions"].map(h=><th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-800">
            {batches.map(b=><tr key={b.id} className={selected===b.id?"bg-slate-800/60":""}>
              <td className="max-w-[280px] px-4 py-3"><button onClick={()=>setSelected(b.id)} className="block max-w-full truncate text-left font-medium text-emerald-300 hover:underline">{b.filename}</button><div className="mt-1 text-xs text-slate-400">{b.owner} · {new Date(b.created_at).toLocaleString(undefined,{timeZone:"Africa/Casablanca"})}</div></td>
              <td className={"px-4 py-3 "+(colors[b.status]||"")}>{b.status}</td><td className="px-4 py-3 tabular-nums">{number(b.rows_total)}</td><td className="px-4 py-3 tabular-nums">{number(b.predicted_attack)}</td><td className="px-4 py-3 tabular-nums">{number(b.abstained)}</td>
              <td className="px-4 py-3"><div className="flex gap-2">
                <button className={button} onClick={()=>setSelected(b.id)}>View</button>
                {b.result_available&&<button disabled={pendingId!==null} className={button} onClick={()=>download(b.id)}>CSV</button>}
                {["COMPLETED","FAILED"].includes(b.status)&&<button disabled={pendingId!==null} className={button} onClick={()=>remove(b)}>Delete</button>}
              </div></td>
            </tr>)}
            {batches.length===0&&<tr><td colSpan={6} className="px-5 py-12 text-center text-slate-400">No batch jobs yet. Select a CSV to begin.</td></tr>}
          </tbody>
        </table></div>
      </section>
      {detail&&<section className="mt-6 rounded-xl border border-slate-800 bg-slate-900 p-5">
        <h2 className="font-semibold">Batch results — {detail.filename}</h2>
        <p className="mt-2 text-sm text-slate-400">{detail.status} · {detail.model_run_id}</p>
        {detail.error&&<p className="mt-3 text-sm text-rose-300">{detail.error}</p>}
        {detail.status==="COMPLETED"&&<>
          <div className="mt-5 grid grid-cols-2 gap-3 lg:grid-cols-4">{[["Total",detail.rows_total],["Benign candidates",detail.predicted_benign],["Attack candidates",detail.predicted_attack],["Abstained",detail.abstained]].map(([label,value])=><div className="rounded-lg border border-slate-800 bg-slate-950 p-4" key={label}><p className="text-xs text-slate-400">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums">{number(value)}</p></div>)}</div>
          <div className="mt-6 flex items-center justify-between gap-3"><h3 className="font-medium">First {detail.preview.length} predictions</h3><button className={button} disabled={pendingId!==null} onClick={()=>download(detail.id)}>Download all predictions</button></div>
          <p className="mt-2 text-xs text-slate-400">Attack scores are model outputs, not calibrated probabilities of compromise.</p>
          <div className="mt-3 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="text-slate-400"><tr><th className="py-2">Row</th><th className="py-2">Prediction</th><th className="py-2 text-right">Attack score</th></tr></thead><tbody className="divide-y divide-slate-800">{detail.preview.map(p=><tr key={p.row}><td className="py-2">{p.row}</td><td className={"py-2 "+(p.decision==="ATTACK_CANDIDATE"?"text-rose-300":p.decision==="ABSTAIN"?"text-amber-300":"text-slate-300")}>{statusLabel(p.decision)}</td><td className="py-2 text-right tabular-nums">{p.attack_score==null?"—":p.attack_score.toFixed(4)}</td></tr>)}</tbody></table></div>
        </>}
      </section>}
    </section>
  </main>;
}
