import React, {useCallback,useEffect,useState} from "react";
import {api} from "./api";
import {useLiveEvents} from "./useLiveEvents";

const button="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40";
const panel="rounded-xl border border-slate-800 bg-slate-900 p-5";
const number=v=>Number.isFinite(v)?v.toLocaleString():"—";
const pct=v=>Number.isFinite(v)?(v*100).toFixed(2)+"%":"—";
const date=v=>v?new Date(v).toLocaleString(undefined,{timeZone:"Africa/Casablanca"}):"—";
const modelName=v=>({random_forest:"Random Forest",xgboost:"XGBoost"}[v]||v||"—");
const stateColor={COMPLETED:"text-emerald-300",RUNNING:"text-amber-300",QUEUED:"text-sky-300",FAILED:"text-rose-300"};
const researchLabel={FAIL_RESEARCH_TARGETS:"Failed research targets",PASS_RESEARCH_TARGETS:"Passed research targets",NOT_INDEPENDENTLY_EVALUATED:"Development only",UNAVAILABLE:"Unavailable"};

function Metric({label,value,sub}) {
  return <article className={panel}><p className="text-xs text-slate-400">{label}</p><p className="mt-2 text-2xl font-semibold tabular-nums">{value}</p>{sub&&<p className="mt-1 text-xs text-slate-400">{sub}</p>}</article>;
}
function MetricRows({entry}) {
  const rows=[["Grouped development",entry.development_metrics],["Prior unseen-day evaluation",entry.full_holdout_metrics],["Novel unique flows",entry.novel_holdout_metrics]];
  return <div className="mt-3 overflow-x-auto"><table className="min-w-[640px] w-full text-left text-sm"><thead className="text-xs text-slate-400"><tr><th className="py-2">Evaluation</th>{["Accuracy","Recall","F1","ROC-AUC","FPR"].map(x=><th key={x} className="px-2 py-2">{x}</th>)}</tr></thead><tbody className="divide-y divide-slate-800">
    {rows.map(([label,m])=><tr key={label}><td className="py-3">{label}</td>{["accuracy","recall_attack","f1_attack","roc_auc","false_positive_rate"].map(key=><td key={key} className="px-2 py-3 tabular-nums">{pct(m?.[key])}</td>)}</tr>)}
  </tbody></table></div>;
}
export default function MLOpsWorkspace({user,onLogout,onBack,onML}) {
  const [registry,setRegistry]=useState(null);
  const [training,setTraining]=useState(null);
  const [monitor,setMonitor]=useState(null);
  const [error,setError]=useState("");
  const [actionError,setActionError]=useState("");
  const [notice,setNotice]=useState("");
  const [busy,setBusy]=useState(false);
  const [downloadId,setDownloadId]=useState(null);
  const [rows,setRows]=useState(100000);
  const [selected,setSelected]=useState(null);
  const [revision,setRevision]=useState(0);
  const onChange=useCallback(()=>setRevision(v=>v+1),[]);
  const live=useLiveEvents("mlops",onChange,onLogout);
  useEffect(()=>{
    let active=true,timer;
    async function load(){
      try {
        const [a,b,c]=await Promise.all([api("/ml/models/"),api("/ml/train/"),api("/ml/monitoring/")]);
        if(!active)return;
        setRegistry(a);setTraining(b);setMonitor(c);setError("");
      } catch(e) {
        if(!active)return;
        if(e.status===401||e.status===403)onLogout();
        else setError(e.message||"Could not load model operations.");
      } finally {
        if(active)timer=setTimeout(load,live?60000:5000);
      }
    }
    load();
    return ()=>{active=false;clearTimeout(timer);};
  },[revision,live,onLogout]);

  function handleError(e){
    if(e.status===401||e.status===403)onLogout();
    else setActionError(e.message||"Request failed.");
  }
  async function start(event){
    event.preventDefault();
    if(!training?.training_enabled||training?.active_job||busy)return;
    if(!window.confirm("Train a new development candidate on the existing four capture days? The current inference model will not change."))return;
    setBusy(true);setActionError("");setNotice("");
    try {
      await api("/ml/train/",{method:"POST",body:JSON.stringify({rows_per_file:rows})});
      setNotice("Training job accepted. Monitor its status below.");
      onChange();
    } catch(e) {handleError(e);onChange();}
    finally {setBusy(false);}
  }
  async function download(runId){
    setDownloadId(runId);setActionError("");
    try {
      const blob=await api("/ml/models/"+runId+"/report/",{responseType:"blob"});
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");link.href=url;link.download="sentinel-report-"+runId+".json";
      document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    } catch(e){handleError(e);} finally{setDownloadId(null);}
  }
  const entries=registry?.results||[];
  const detail=entries.find(entry=>entry.run_id===selected)||entries.find(entry=>entry.configured_for_batch)||entries[0];
  const counts=monitor?.status_counts||{};
  const totals=monitor?.completed_totals;
  const activeJob=training?.results.find(j=>j.id===training?.active_job);
  return <main className="min-h-screen bg-slate-950 text-slate-100">
    <header className="border-b border-slate-800 bg-slate-900/60">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-5 py-4 sm:px-8">
        <div className="flex items-center gap-3"><div className="grid h-10 w-10 place-items-center rounded-xl bg-emerald-400 font-bold text-slate-950">S</div><div><div className="font-semibold">Sentinel AI</div><div className="text-xs text-slate-400">Model operations</div></div></div>
        <div className="flex flex-wrap items-center gap-3"><button onClick={onBack} className={button}>Security operations</button><button onClick={onML} className={button}>ML analysis</button><div className="text-right"><div className="text-sm font-medium">{user.username}</div><div className="text-xs text-slate-400">{user.role}</div></div><button onClick={onLogout} className={button}>Sign out</button></div>
      </div>
    </header>
    <section className="mx-auto max-w-7xl px-5 py-9 sm:px-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">Model operations</h1>
        <div className="flex gap-2"><span role="status" className={"inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm "+(live?"text-emerald-300":"text-amber-300")}><span className={"h-2 w-2 rounded-full "+(live?"bg-emerald-400":"bg-amber-400")}/>{live?"Live":"Polling fallback"}</span><button onClick={onChange} className={button}>Refresh</button></div>
      </div>
      <p className="mt-5 rounded-lg border border-amber-500/20 bg-amber-500/10 p-4 text-sm text-amber-200">Development experiments only. All candidates remain NOT APPROVED for production. Retraining cannot replace the frozen inference model.</p>
      {error&&<div role="alert" className="mt-4 rounded-lg bg-rose-500/10 p-4 text-sm text-rose-300">{error}</div>}
      {actionError&&<p role="alert" className="mt-3 rounded-lg bg-rose-500/10 p-3 text-sm text-rose-300">{actionError}</p>}
      <section className="mt-7">
        <div className="flex items-center justify-between gap-2"><h2 className="font-semibold">Inference monitoring</h2><span className="text-xs text-slate-400">Retained jobs · last 7 days</span></div>
        <div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Metric label="Completed batches" value={monitor?number(counts.COMPLETED||0):"—"} sub={monitor?number(counts.FAILED||0)+" failed":null}/>
          <Metric label="Processed flows" value={number(totals?.flows)} sub={totals?number(totals.abstained)+" abstained":null}/>
          <Metric label="Attack candidate rate" value={pct(monitor?.attack_candidate_rate)} sub={totals?number(totals.attack)+" candidate flows":null}/>
          <Metric label="Mean processing time" value={Number.isFinite(monitor?.mean_processing_seconds)?monitor.mean_processing_seconds.toFixed(2)+" s":"—"} sub={monitor?"Last "+monitor.duration_sample_count+" completed durations":null}/>
        </div>
        {totals&&totals.flows>0&&<div className={panel+" mt-3"}>
          <h3 className="text-sm font-medium">Prediction distribution</h3>
          <div className="mt-4 flex h-3 overflow-hidden rounded-full bg-slate-800" aria-label="Distribution of prediction candidates">
            <div className="bg-emerald-400" style={{width:100*totals.benign/totals.flows+"%"}}/>
            <div className="bg-amber-400" style={{width:100*totals.attack/totals.flows+"%"}}/>
            <div className="bg-slate-500" style={{width:100*totals.abstained/totals.flows+"%"}}/>
          </div>
          <div className="mt-3 flex flex-wrap gap-4 text-xs"><span className="text-emerald-300">{number(totals.benign)} benign candidates</span><span className="text-amber-300">{number(totals.attack)} attack candidates</span><span className="text-slate-300">{number(totals.abstained)} abstentions</span></div>
        </div>}
        <p className="mt-2 text-xs text-slate-400">These statistics measure model output and processing, not accuracy or validated drift. Uploaded labels are not used.</p>
        {!!monitor?.by_model?.length&&<div className={panel+" mt-3 overflow-x-auto"}>
          <h3 className="text-sm font-semibold">Batch history by model version</h3>
          <table className="mt-3 min-w-[620px] w-full text-left text-sm"><thead className="text-xs text-slate-400"><tr>{["Model run","Batches","Flows","Attack candidates","Abstentions"].map(h=><th className="py-2 pr-3" key={h}>{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-800">{monitor.by_model.map(m=><tr key={m.model_run_id+m.model_sha256}><td className="py-3 pr-3 font-mono text-xs" title={m.model_sha256}>{m.model_run_id}<span className="block text-slate-400">{m.model_sha256.slice(0,12)}</span></td><td>{number(m.batches)}</td><td>{number(m.flows)}</td><td>{number(m.attack)}</td><td>{number(m.abstained)}</td></tr>)}</tbody></table>
        </div>}
      </section>
      <section className="mt-8 overflow-hidden rounded-xl border border-slate-800 bg-slate-900">
        <div className="border-b border-slate-800 p-5"><h2 className="font-semibold">Model registry</h2><p className="mt-1 text-xs text-slate-400">{registry?registry.total_versions+" development versions · configured inference: "+registry.configured_run_id:"Loading model versions…"}</p></div>
        <div className="overflow-x-auto"><table className="w-full min-w-[800px] text-left text-sm"><thead className="bg-slate-950/50 text-xs text-slate-400"><tr>{["Version","Classifier","Development F1","Novel recall","Review status","Report"].map(h=><th key={h} className="px-4 py-3 font-medium">{h}</th>)}</tr></thead>
          <tbody className="divide-y divide-slate-800">{entries.map(e=><tr key={e.run_id} className={detail?.run_id===e.run_id?"bg-slate-800/50":""}>
            <td className="px-4 py-3"><button className="font-mono text-xs text-emerald-300 hover:underline" onClick={()=>setSelected(e.run_id)}>{e.run_id}</button><div className="mt-1 text-xs text-slate-400">{e.configured_for_batch?"Frozen inference candidate":e.source==="RETRAINING"?"Retraining candidate":"Development history"}</div></td>
            <td className="px-4 py-3">{modelName(e.model)}</td><td className="px-4 py-3 tabular-nums">{pct(e.development_metrics?.f1_attack)}</td><td className="px-4 py-3 tabular-nums">{pct(e.novel_holdout_metrics?.recall_attack)}</td>
            <td className="px-4 py-3"><span className={e.research_status==="FAIL_RESEARCH_TARGETS"?"text-rose-300":"text-amber-300"}>{researchLabel[e.research_status]||"Not approved"}</span><div className="mt-1 text-xs text-slate-400">{e.integrity==="INVALID"?"Invalid artifact":"Not approved"}</div></td>
            <td className="px-4 py-3"><button className={button} disabled={e.integrity==="INVALID"||downloadId!==null} onClick={()=>download(e.run_id)}>{downloadId===e.run_id?"Checking…":"JSON"}</button></td>
          </tr>)}
          {!entries.length&&<tr><td colSpan={6} className="px-5 py-9 text-center text-sm text-slate-400">{registry?"No model versions found.":"Loading…"}</td></tr>}</tbody></table></div>
        {detail&&detail.integrity!=="INVALID"&&<div className="border-t border-slate-800 p-5"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">{modelName(detail.model)} · {detail.run_id}</h3><span className="text-xs text-slate-400">{detail.feature_count} features · Threshold {detail.threshold.toFixed(4)} · {number(detail.rows_per_file)} rows/file</span></div><MetricRows entry={detail}/>
          {!!Object.keys(detail.validation_models||{}).length&&<div className="mt-5 overflow-x-auto"><h4 className="text-sm font-medium">Validation comparison (threshold selected on validation)</h4><table className="mt-2 min-w-[520px] w-full text-left text-sm"><thead className="text-xs text-slate-400"><tr>{["Classifier","F1","Recall","FPR"].map(h=><th key={h} className="py-2 pr-3">{h}</th>)}</tr></thead><tbody className="divide-y divide-slate-800">{Object.entries(detail.validation_models).map(([name,m])=><tr key={name}><td className="py-3 pr-3">{modelName(name)}{name===detail.model?" · selected":""}</td><td>{pct(m.f1_attack)}</td><td>{pct(m.recall_attack)}</td><td>{pct(m.false_positive_rate)}</td></tr>)}</tbody></table></div>}
          <p className="mt-2 text-xs text-slate-400">Report checksum verified. Download verifies the model checksum too. Missing independent evaluation is shown as —.</p></div>}
      </section>
      <section className={panel+" mt-8"}>
        <div className="flex flex-wrap items-start justify-between gap-2"><div><h2 className="font-semibold">Development retraining</h2><p className="mt-1 text-xs text-slate-400">Dedicated CPU worker · one experiment at a time · seed 42</p></div><span className="text-xs text-slate-400">{training?.scheduled_training?"Weekly schedule enabled":"Weekly schedule off"}</span></div>
        <form onSubmit={start} className="mt-4 flex flex-wrap items-center gap-3">
          <label className="text-sm text-slate-300" htmlFor="sample-size">Rows per capture day</label>
          <select id="sample-size" value={rows} onChange={e=>setRows(Number(e.target.value))} className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm"><option value={100000}>100,000 · reproduce baseline</option><option value={30000}>30,000 · smaller experiment</option></select>
          <button disabled={!training?.training_enabled||!!training.active_job||busy} className="rounded-lg bg-emerald-400 px-4 py-2.5 text-sm font-semibold text-slate-950 hover:bg-emerald-300 disabled:opacity-40">{busy?"Queuing…":activeJob?"Experiment active":"Start experiment"}</button>
        </form>
        {training&&!training.training_enabled&&<p className="mt-3 text-sm text-amber-300">Training is disabled in configuration.</p>}
        {notice&&<p role="status" className="mt-3 text-sm text-emerald-300">{notice}</p>}
        <div className="mt-5 overflow-x-auto"><table className="w-full min-w-[700px] text-left text-sm"><thead className="text-xs text-slate-400"><tr>{["Requested","Trigger","Rows/file","Status","Candidate / message"].map(x=><th key={x} className="py-2 pr-3">{x}</th>)}</tr></thead><tbody className="divide-y divide-slate-800">
          {(training?.results||[]).map(j=><tr key={j.id}><td className="py-3 pr-3"><div>{date(j.created_at)}</div><div className="text-xs text-slate-400">{j.requested_by||"Scheduler"}</div></td><td>{j.trigger}</td><td>{number(j.rows_per_file)}</td><td className={(stateColor[j.status]||"")+" pr-3"}>{j.status}</td><td className="max-w-[260px] py-3 text-xs"><div className="font-mono break-all">{j.run_id||j.id}</div>{j.error&&<p className="text-rose-300">{j.error}</p>}</td></tr>)}
          {training&&!training.results.length&&<tr><td colSpan={5} className="py-8 text-center text-slate-400">No training jobs yet.</td></tr>}</tbody></table></div>
        <p className="mt-3 text-xs text-slate-400">The same already-inspected capture days are used. Retraining is not a new independent evaluation and does not imply performance improvement.</p>
      </section>
    </section>
  </main>;
}
