import React,{useCallback,useEffect,useState} from "react";
import {api} from "./api";
import {useLiveEvents} from "./useLiveEvents";

const panel="rounded-xl border border-slate-800 bg-slate-900 p-5";
const btn="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800 disabled:opacity-40";
const field="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm";
const num=n=>Number.isFinite(n)?n.toLocaleString():"—";
const formatDate=v=>v?new Date(v).toLocaleString(undefined,{timeZone:"Africa/Casablanca"}):"—";
const statusStyle={RUNNING:"text-amber-300",COMPLETED:"text-emerald-300",STOPPED:"text-slate-400",FAILED:"text-rose-300"};
const decisionLabel={BENIGN_CANDIDATE:"Benign candidate",ATTACK_CANDIDATE:"Attack candidate",ABSTAIN:"Abstain"};

function Metric({label,value,color="text-slate-100"}){
  return <article className={panel}><p className="text-xs text-slate-400">{label}</p><p className={"mt-2 text-2xl font-semibold tabular-nums "+color}>{value}</p></article>;
}
export default function ReplayWorkspace({user,onLogout,onBack,onML}){
  const [state,setState]=useState(null);
  const [source,setSource]=useState("");
  const [chunk,setChunk]=useState(100);
  const [selected,setSelected]=useState(null);
  const [revision,setRevision]=useState(0);
  const [loadError,setLoadError]=useState("");
  const [actionError,setActionError]=useState("");
  const [busy,setBusy]=useState(false);
  const refresh=useCallback(()=>setRevision(v=>v+1),[]);
  const live=useLiveEvents("replay",refresh,onLogout);
  useEffect(()=>{
    let active=true,timer;
    async function load(){
      try{
        const data=await api("/data/replays/");
        if(!active)return;
        setState(data);setLoadError("");
      }catch(e){
        if(!active)return;
        if(e.status===401||e.status===403)onLogout();
        else setLoadError(e.message||"Unable to load replay state.");
      }finally{if(active)timer=setTimeout(load,live?15000:5000);}
    }
    load();
    return()=>{active=false;clearTimeout(timer);};
  },[revision,live,onLogout]);
  const sourceId=state?.sources.some(s=>s.id===source)?source:state?.sources[0]?.id||"";
  const sourceInfo=state?.sources.find(s=>s.id===sourceId);
  const jobs=state?.results||[];
  const detail=jobs.find(j=>j.id===selected)||jobs.find(j=>j.id===state?.active_id)||jobs[0];
  const progress=detail?.total?100*detail.processed/detail.total:0;
  async function run(action){
    setBusy(true);setActionError("");
    try{await action();refresh();}
    catch(e){if(e.status===401||e.status===403)onLogout();else setActionError(e.message||"Replay action failed.");refresh();}
    finally{setBusy(false);}
  }
  function start(e){
    e.preventDefault();
    if(!sourceId||state?.active_id||busy)return;
    if(!window.confirm("Replay this authorized, recorded CSV through the experimental frozen model? No packets are transmitted and no security alerts are created."))return;
    run(async()=>{
      const job=await api("/data/replays/",{method:"POST",body:JSON.stringify({source:sourceId,chunk_size:chunk})});
      setSelected(job.id);
    });
  }
  function stop(id){if(window.confirm("Stop this recorded-flow replay? Completed chunks will be retained."))run(()=>api("/data/replays/"+id+"/stop/",{method:"POST"}));}
  function remove(id){if(window.confirm("Delete this replay history? The source batch will be kept."))run(()=>api("/data/replays/"+id+"/",{method:"DELETE"}));}
  return <main className="min-h-screen bg-slate-950 text-slate-100">
    <header className="border-b border-slate-800 bg-slate-900/60"><div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
      <div className="flex items-center gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-400 font-bold text-slate-950">S</div><div><div className="font-semibold">Sentinel AI</div><div className="text-xs text-slate-400">Recorded traffic replay</div></div></div>
      <div className="flex flex-wrap items-center gap-3"><button className={btn} onClick={onBack}>Security operations</button><button className={btn} onClick={onML}>ML analysis</button><div className="text-right text-sm">{user.username}<div className="text-xs text-slate-400">{user.role}</div></div><button className={btn} onClick={onLogout}>Sign out</button></div>
    </div></header>
    <section className="mx-auto max-w-7xl px-5 py-9 sm:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3"><h1 className="text-2xl font-semibold sm:text-3xl">Traffic replay</h1><div className="flex gap-2"><span className={"rounded-lg border border-slate-700 px-3 py-2 text-sm "+(live?"text-emerald-300":"text-amber-300")}>{live?"● Live updates":"Polling fallback"}</span><button onClick={refresh} className={btn}>Refresh</button></div></div>
      <p className="mt-5 rounded-lg border border-amber-500/20 bg-amber-500/10 p-4 text-sm text-amber-200">Recorded CSV replay, not a live network capture. Experimental predictions only; the frozen model is NOT APPROVED. No packets are sent, no traffic is blocked, and no security alerts are created.</p>
      {loadError&&<p role="alert" className="mt-4 text-sm text-rose-300">{loadError}</p>}
      {actionError&&<p role="alert" className="mt-4 text-sm text-rose-300">{actionError}</p>}
      <section className={panel+" mt-6"}>
        <h2 className="font-semibold">Replay an uploaded flow file</h2>
        <p className="mt-1 text-xs text-slate-400">Select a completed ML analysis batch. Each worker tick scores the next chunk, approximately every five seconds when idle.</p>
        <form className="mt-4 flex flex-wrap items-end gap-4" onSubmit={start}>
          <label className="flex min-w-[230px] flex-1 flex-col gap-2 text-xs text-slate-400">Source CSV<select className={field} value={sourceId} onChange={e=>setSource(e.target.value)} disabled={!!state?.active_id}><option value="" disabled>Select a completed batch</option>{(state?.sources||[]).map(s=><option key={s.id} value={s.id}>{s.filename} · {num(s.rows_total)} flows</option>)}</select></label>
          <label className="flex flex-col gap-2 text-xs text-slate-400">Flows per tick<select className={field} value={chunk} disabled={!!state?.active_id} onChange={e=>setChunk(Number(e.target.value))}>{[50,100,250].map(n=><option key={n} value={n}>{n}</option>)}</select></label>
          <button className="rounded-lg bg-emerald-400 px-4 py-2.5 text-sm font-semibold text-slate-950 disabled:opacity-40" disabled={!state?.enabled||!sourceId||busy||!!state.active_id}>{state?.active_id?"Replay active":"Start replay"}</button>
        </form>
        {sourceInfo&&<p className="mt-3 text-xs text-slate-400">Pinned model: <span className="font-mono">{sourceInfo.model_run_id}</span></p>}
        {state&&!state.enabled&&<p className="mt-3 text-amber-300 text-xs">Replay is disabled by configuration.</p>}
        {state&&!state.sources.length&&<p className="mt-3 text-sm text-slate-400">Upload and score an authorized CICFlowMeter CSV in ML analysis first.</p>}
      </section>
      {detail&&<>
        <section className="mt-6">
          <div className="flex flex-wrap items-center justify-between gap-4"><div><h2 className="font-semibold break-all">{detail.filename}</h2><p className="mt-1 text-xs text-slate-400">Replay {detail.id} · {formatDate(detail.created_at)}</p></div><div className="flex items-center gap-3"><span className={"text-sm font-semibold "+statusStyle[detail.status]}>{detail.status}</span>{detail.status==="RUNNING"&&<button className={btn} disabled={busy} onClick={()=>stop(detail.id)}>Stop replay</button>}</div></div>
          <div className="mt-4 grid grid-cols-2 gap-3 lg:grid-cols-4"><Metric label="Processed flows" value={num(detail.processed)+" / "+num(detail.total)}/><Metric label="Benign candidates" value={num(detail.benign)} color="text-emerald-300"/><Metric label="Attack candidates" value={num(detail.attack)} color="text-amber-300"/><Metric label="Abstentions" value={num(detail.abstained)}/></div>
          <div className={panel+" mt-3"}><div className="flex justify-between gap-2 text-sm"><span>Replay progress</span><span className="tabular-nums">{progress.toFixed(1)}%</span></div><div className="mt-3 h-3 rounded-full bg-slate-800 overflow-hidden" role="progressbar" aria-label="Replay progress" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}><div className="h-full bg-emerald-400 transition-all" style={{width:progress+"%"}}/></div><p className="mt-3 text-xs text-slate-400">Last committed chunk: {formatDate(detail.last_tick_at)} · Aggregate batch parity: <span className={detail.parity==="MATCH"?"text-emerald-300":detail.parity==="DIFFER"?"text-amber-300":""}>{detail.parity}</span></p>{detail.error&&<p className="mt-2 text-sm text-rose-300">{detail.error}</p>}</div>
          <div className={panel+" mt-3"}><h3 className="font-semibold text-sm">Recent scoring chunks</h3><p className="mt-1 text-xs text-slate-400">Candidate distribution per committed chunk · last 24</p>
            <div className="mt-4 flex items-end gap-1 h-32" role="img" aria-label="Stacked bar chart of recent scoring chunks">{detail.history.map(h=><div key={h.processed} className="flex-1 h-full flex flex-col justify-end min-w-[2px]" title={num(h.rows)+" rows · "+num(h.attack)+" attack candidates · "+h.seconds+" s"}><div className="flex flex-col-reverse w-full overflow-hidden rounded-t-sm" style={{height:100*h.rows/detail.chunk_size+"%"}}><div className="bg-emerald-400" style={{height:100*h.benign/h.rows+"%"}}/><div className="bg-amber-400" style={{height:100*h.attack/h.rows+"%"}}/><div className="bg-slate-500" style={{height:100*h.abstained/h.rows+"%"}}/></div></div>)}</div>
            {!detail.history.length&&<p className="text-xs text-slate-400">Waiting for the first chunk.</p>}
            <div className="mt-3 flex flex-wrap gap-4 text-xs"><span className="text-emerald-300">Benign candidates</span><span className="text-amber-300">Attack candidates</span><span className="text-slate-400">Abstentions</span></div>
          </div>
          <div className={panel+" mt-3 overflow-x-auto"}><h3 className="font-semibold text-sm">Latest 20 scored flows</h3><table className="mt-3 min-w-[420px] w-full text-sm text-left"><thead className="text-xs text-slate-400"><tr><th className="py-2">CSV flow number</th><th>Prediction</th><th className="text-right">Attack score</th></tr></thead><tbody className="divide-y divide-slate-800">{[...detail.recent].reverse().map(r=><tr key={r.row}><td className="py-2 tabular-nums">{num(r.row)}</td><td className={r.decision==="ATTACK_CANDIDATE"?"text-amber-300":"text-slate-300"}>{decisionLabel[r.decision]}</td><td className="text-right tabular-nums">{Number.isFinite(r.attack_score)?r.attack_score.toFixed(4):"—"}</td></tr>)}</tbody></table><p className="mt-2 text-xs text-slate-400">Scores are not calibrated probabilities. Input identifiers and labels are ignored.</p></div>
        </section>
      </>}
      <section className={panel+" mt-6 overflow-x-auto"}><h2 className="font-semibold">Replay history</h2><table className="mt-3 w-full min-w-[680px] text-left text-sm"><thead className="text-xs text-slate-400"><tr>{["Source","Started","Flows","Status","Parity","Actions"].map(v=><th key={v} className="py-2 pr-2">{v}</th>)}</tr></thead><tbody className="divide-y divide-slate-800">{jobs.map(j=><tr key={j.id}><td className="py-3 pr-2 max-w-[170px] break-all">{j.filename}</td><td className="pr-2">{formatDate(j.created_at)}</td><td>{num(j.processed)}/{num(j.total)}</td><td className={statusStyle[j.status]}>{j.status}</td><td>{j.parity}</td><td className="space-x-2"><button className={btn} onClick={()=>setSelected(j.id)}>View</button>{j.status==="RUNNING"?<button className={btn} disabled={busy} onClick={()=>stop(j.id)}>Stop</button>:<button className={btn} disabled={busy} onClick={()=>remove(j.id)}>Delete</button>}</td></tr>)}</tbody></table>{!jobs.length&&<p className="py-6 text-center text-slate-400 text-sm">No replay sessions yet.</p>}</section>
    </section>
  </main>;
}
