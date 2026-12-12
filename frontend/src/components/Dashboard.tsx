"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, BarChart, Bar } from "recharts";
import { api, WS_URL } from "@/lib/api";
import { createClient as createSupabaseClient } from "@/lib/supabase/client";

type Tab = "overview"|"live"|"odibet"|"history"|"fairness"|"simulator"|"risk"|"analytics"|"logs"|"settings";

const tabs: {id:Tab; label:string}[] = [
  {id:"overview",label:"Overview"},
  {id:"live",label:"Live Monitor"},
  {id:"odibet",label:"OdiBet Monitor"},
  {id:"history",label:"Round History"},
  {id:"fairness",label:"Fairness Verification"},
  {id:"simulator",label:"Strategy Simulator"},
  {id:"risk",label:"Risk Management"},
  {id:"analytics",label:"Performance Analytics"},
  {id:"logs",label:"System Logs"},
  {id:"settings",label:"Settings"},
];

function fmt(n:any, d=2){ if(n===null||n===undefined||Number.isNaN(Number(n))) return "-"; return Number(n).toFixed(d); }
type ImportPreviewRow = { line:number; record:any|null; errors:string[] };
function parseCsvCells(text:string){
  const rows:string[][]=[]; let row:string[]=[]; let field=""; let quoted=false;
  for(let i=0;i<text.length;i++){
    const char=text[i];
    if(quoted){if(char==='"'&&text[i+1]==='"'){field+='"';i++;}else if(char==='"')quoted=false;else field+=char;}
    else if(char==='"')quoted=true;
    else if(char===","){row.push(field);field="";}
    else if(char==="\n"||char==="\r"){if(char==="\r"&&text[i+1]==="\n")i++;row.push(field);field="";if(row.some(cell=>cell.trim()))rows.push(row);row=[];}
    else field+=char;
  }
  if(quoted)throw new Error("CSV has an unterminated quoted field.");
  row.push(field);if(row.some(cell=>cell.trim()))rows.push(row);
  if(rows.length<2)throw new Error("CSV must contain a header and at least one round row.");
  const headers=rows[0].map(value=>value.trim().toLowerCase());
  const id=headers.indexOf("round_id")>=0?headers.indexOf("round_id"):headers.indexOf("external_round_id");
  const mult=headers.indexOf("multiplier")>=0?headers.indexOf("multiplier"):headers.indexOf("crash_multiplier");
  const time=headers.indexOf("timestamp")>=0?headers.indexOf("timestamp"):headers.indexOf("source_timestamp");
  const status=headers.indexOf("status")>=0?headers.indexOf("status"):headers.indexOf("round_status");
  if(id<0)throw new Error("CSV requires a round_id (or external_round_id) column.");
  return rows.slice(1).map((cells,index)=>({line:index+2,record:{round_id:(cells[id]||"").trim(),multiplier:mult<0||(cells[mult]||"").trim()===""?null:Number((cells[mult]||"").trim()),timestamp:time>=0?(cells[time]||"").trim()||null:null,status:status>=0?(cells[status]||"").trim()||"completed":"completed"}}));
}
function validateImportRows(input:Array<{line:number;record:any}>):ImportPreviewRow[]{
  if(input.length>5000)throw new Error("Import is limited to 5000 records per file.");
  const seen=new Set<string>();
  return input.map(({line,record})=>{
    const errors:string[]=[];const round_id=String(record?.round_id??record?.external_round_id??"").trim();
    if(!round_id||round_id.length>128||!/^[A-Za-z0-9._:-]+$/.test(round_id))errors.push("round_id must be 1–128 letters, digits, dot, underscore, colon, or hyphen");
    const status=String(record?.status??record?.round_status??"completed").trim().toLowerCase();
    if(!["bet","run","end","completed","unknown"].includes(status))errors.push("unsupported status");
    const rawMultiplier=record?.multiplier??record?.crash_multiplier;
    const multiplier=rawMultiplier===null||rawMultiplier===""||rawMultiplier===undefined?null:Number(rawMultiplier);
    if(multiplier!==null&&(!Number.isFinite(multiplier)||multiplier<1||multiplier>1000000))errors.push("multiplier must be between 1 and 1,000,000");
    if((status==="completed"||status==="end")&&multiplier===null)errors.push("multiplier required for completed/end status");
    let timestamp:string|null=null;
    const rawTimestamp=record?.timestamp??record?.source_timestamp;
    if(rawTimestamp!==null&&rawTimestamp!==undefined&&String(rawTimestamp).trim()!==""){
      const raw=String(rawTimestamp).trim();const parsed=new Date(raw);
      const dateOnly=/^\d{4}-\d{2}-\d{2}$/.test(raw);
      if(!/^\d{4}-\d{2}-\d{2}(?:T.*)?$/.test(raw)||Number.isNaN(parsed.getTime())||(dateOnly&&parsed.toISOString().slice(0,10)!==raw))errors.push("timestamp must be a valid ISO date or datetime");
      else if(parsed.getTime()>Date.now())errors.push("timestamp cannot be in the future");
      else timestamp=parsed.toISOString();
    }
    if(round_id&&seen.has(round_id))errors.push("duplicate round_id in this file");
    if(round_id)seen.add(round_id);
    const {source: _source, ...safeRecord}=record??{};
    const normalized={...safeRecord,round_id,multiplier,status,timestamp,source:"historical_import"};
    return {line,record:errors.length?null:normalized,errors};
  });
}
function parseRoundImport(text:string,fileName:string):ImportPreviewRow[]{
  if(fileName.toLowerCase().endsWith(".json")){
    const value=JSON.parse(text);
    if(!Array.isArray(value))throw new Error("JSON import must be an array of round objects.");
    return validateImportRows(value.map((record,index)=>({line:index+1,record})));
  }
  const csv=parseCsvCells(text.replace(/^\uFEFF/,""));
  return validateImportRows(csv);
}
function capSimulationToRisk(current:any, risk:any){
  return {
    ...current,
    base_stake:Math.min(Number(current.base_stake)||1, Number(risk.max_stake)||1),
    stop_loss:Math.min(Number(current.stop_loss)||1, Number(risk.max_session_loss)||1),
    max_rounds:Math.min(Number(current.max_rounds)||1, Number(risk.max_rounds_per_session)||1),
    max_session_minutes:Math.min(Number(current.max_session_minutes)||1, Number(risk.max_session_minutes)||1),
    max_exposure:Math.min(Number(current.max_exposure)||1, Number(risk.max_session_exposure)||1),
    max_consecutive_losses:Math.min(Number(current.max_consecutive_losses)||1, Number(risk.max_consecutive_losses)||1),
  };
}

export default function Dashboard(){
  const [tab,setTab]=useState<Tab>("overview");
  const [health,setHealth]=useState<any>(null);
  const [monitor,setMonitor]=useState<any>(null);
  const [overview,setOverview]=useState<any>(null);
  const [rounds,setRounds]=useState<any[]>([]);
  const [historySearch,setHistorySearch]=useState("");
  const [historySource,setHistorySource]=useState("");
  const [historyMin,setHistoryMin]=useState("");
  const [historyMax,setHistoryMax]=useState("");
  const [historyStart,setHistoryStart]=useState("");
  const [historyEnd,setHistoryEnd]=useState("");
  const [historySort,setHistorySort]=useState<"newest"|"oldest"|"multiplier_desc"|"multiplier_asc">("newest");
  const [historyPage,setHistoryPage]=useState(0);
  const [historyPageSize,setHistoryPageSize]=useState(25);
  const [historyRows,setHistoryRows]=useState<any[]>([]);
  const [historyTotal,setHistoryTotal]=useState(0);
  const [historyLoading,setHistoryLoading]=useState(false);
  const [importBusy,setImportBusy]=useState(false);
  const [importNotice,setImportNotice]=useState("");
  const [importPreview,setImportPreview]=useState<ImportPreviewRow[]>([]);
  const [importFileName,setImportFileName]=useState("");
  const [dist,setDist]=useState<any>(null);
  const [logs,setLogs]=useState<any[]>([]);
  const [error,setError]=useState<string>("");
  const [loading,setLoading]=useState(false);
  const [wsStatus,setWsStatus]=useState("not configured");
  const [realtimeStatus,setRealtimeStatus]=useState("not configured");
  const [liveMsg,setLiveMsg]=useState<any>(null);

  // Supabase session state is the only browser authentication state.
  const [authed,setAuthed]=useState<boolean>(false);

  // fairness form
  const [fairness,setFairness]=useState<any>({
    round_id:"",
    server_seed:"",
    server_seed_hash:"",
    client_seeds_text:"",
    nonce:"",
    combined_hash:"",
    hex_value:"",
    decimal_value:"",
    recorded_multiplier:"",
    algorithm:"auto",
    house_edge_percent:""
  });
  const [fairnessResult,setFairnessResult]=useState<any>(null);
  const [fairnessRecords,setFairnessRecords]=useState<any[]>([]);

  // simulation form
  const [sim,setSim]=useState<any>({
    name:"conservative-fixed", base_stake:1, cashout_target:1.5, use_variable_cashout:false,
    variable_cashout_low:1.3, variable_cashout_high:2.0, stop_loss:25, stop_win:50, max_rounds:100,
    max_session_minutes:60, max_exposure:100, max_consecutive_losses:5, cooldown_after_loss:0,
    martingale_multiplier:1.0, reset_stake_on_win:true, round_count:200, source:"stored", starting_bankroll:1000, seed:42
  });
  const [simResult,setSimResult]=useState<any>(null);
  const [sessions,setSessions]=useState<any[]>([]);

  // settings
  const [settings,setSettings]=useState<any>(null);

  const reportError = useCallback((area:string, problem:unknown)=>{
    const detail = problem instanceof Error ? problem.message : String(problem);
    setError((current)=>current || `${area}: ${detail}`);
  },[]);

  const refreshSession = useCallback(async()=>{
    try{
      const {data} = await createSupabaseClient().auth.getSession();
      setAuthed(Boolean(data.session));
    }catch{ setAuthed(false); }
  },[]);

  const refreshAll = useCallback(async()=>{
    setLoading(true); setError("");
    try{
      const results = await Promise.allSettled([
        api.health(), api.monitor(), api.analytics(), api.rounds(100), api.distribution(), api.fairnessRecords(), api.sessions(), api.settings()
      ]);
      const labels = ["Health", "Monitor", "Analytics", "Rounds", "Distribution", "Fairness", "Sessions", "Settings"];
      const failures:string[] = [];
      results.forEach((result,index)=>{
        if(result.status==="rejected") failures.push(`${labels[index]}: ${result.reason instanceof Error ? result.reason.message : String(result.reason)}`);
      });
      const [h,m,o,r,d,fr,sess,st] = results;
      if(h.status==="fulfilled") setHealth(h.value);
      if(m.status==="fulfilled") setMonitor(m.value);
      if(o.status==="fulfilled"){ setOverview(o.value); setLogs(Array.isArray(o.value?.recent_events)?o.value.recent_events as any[]:[]); }
      if(r.status==="fulfilled") setRounds(r.value);
      if(d.status==="fulfilled") setDist(d.value);
      if(fr.status==="fulfilled") setFairnessRecords(fr.value);
      if(sess.status==="fulfilled") setSessions(sess.value);
      if(st.status==="fulfilled"){
        setSettings(st.value);
        setSim((current:any)=>capSimulationToRisk(current,st.value));
      }
      if(failures.length) setError(failures.join(" · "));
      await refreshSession();
    }finally{ setLoading(false); }
  },[refreshSession]);

  // Initial API loading is asynchronous and intentionally shares the manual refresh path.
  useEffect(()=>{
    void refreshAll();
    const t=setInterval(()=>{
      Promise.allSettled([api.monitor(),api.analytics(),api.rounds(100)]).then(([m,o,r])=>{
        if(m.status==="fulfilled") setMonitor(m.value); else reportError("Monitor refresh",m.reason);
        if(o.status==="fulfilled") setOverview(o.value); else reportError("Analytics refresh",o.reason);
        if(r.status==="fulfilled") setRounds(r.value); else reportError("Rounds refresh",r.reason);
      });
    },5000);
    return ()=>clearInterval(t);
  },[refreshAll,reportError]);

  useEffect(()=>{
    if(tab!=="history") return;
    let active = true;
    setHistoryLoading(true);
    const startAt = historyStart ? new Date(`${historyStart}T00:00:00Z`).toISOString() : undefined;
    const endAt = historyEnd ? new Date(`${historyEnd}T23:59:59.999Z`).toISOString() : undefined;
    api.roundHistory({
      limit:historyPageSize,
      offset:historyPage*historyPageSize,
      search:historySearch.trim()||undefined,
      source:historySource||undefined,
      min_multiplier:historyMin?Number(historyMin):undefined,
      max_multiplier:historyMax?Number(historyMax):undefined,
      start_at:startAt,
      end_at:endAt,
      sort:historySort,
    }).then(({items,total})=>{
      if(active){ setHistoryRows(items); setHistoryTotal(total); }
    }).catch((problem)=>{ if(active) reportError("Round history",problem); })
      .finally(()=>{ if(active) setHistoryLoading(false); });
    return ()=>{ active=false; };
  },[tab,historySearch,historySource,historyMin,historyMax,historyStart,historyEnd,historySort,historyPage,historyPageSize,reportError]);

  useEffect(()=>{
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    if (!url || !key) return;
    let disposed = false;
    let channel: ReturnType<ReturnType<typeof createSupabaseClient>["channel"]> | undefined;
    try {
      const supabase = createSupabaseClient();
      channel = supabase.channel("dashboard-data")
        .on("postgres_changes", { event: "*", schema: "public", table: "rounds" }, () => {
          api.rounds(100).then(setRounds).catch((problem)=>reportError("Realtime round refresh",problem));
          api.analytics().then(setOverview).catch((problem)=>reportError("Realtime analytics refresh",problem));
        })
        .on("postgres_changes", { event: "*", schema: "public", table: "simulation_sessions" }, () => {
          api.sessions().then(setSessions).catch((problem)=>reportError("Realtime session refresh",problem));
        })
        .subscribe((status) => { if (!disposed) setRealtimeStatus(status.toLowerCase()); });
    } catch (problem) { queueMicrotask(() => { if (!disposed) { setRealtimeStatus("unavailable"); reportError("Realtime",problem); } }); }
    return () => {
      disposed = true;
      if (channel) createSupabaseClient().removeChannel(channel).then((result)=>{
        if(result==="error") reportError("Realtime unsubscribe",new Error("The channel could not be removed cleanly."));
      }).catch((problem)=>reportError("Realtime unsubscribe",problem));
    };
  },[reportError]);

  useEffect(()=>{
    if (!WS_URL) return;
    let ws: WebSocket | null = null;
    let closed = false;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let attempts = 0;
    function connect(){
      if(closed) return;
      try{
        ws = new WebSocket(WS_URL);
        setWsStatus("connecting");
        ws.onopen=()=>{ attempts=0; setWsStatus("connected"); };
        ws.onclose=()=>{
          setWsStatus("disconnected");
          if(!closed){
            attempts += 1;
            const delay = Math.min(30_000, 1000 * (2 ** Math.min(attempts,5))) + Math.floor(Math.random()*300);
            reconnectTimer=setTimeout(connect,delay);
          }
        };
        ws.onerror=()=>{ setWsStatus("error"); reportError("WebSocket",new Error("The configured socket endpoint reported an error.")); };
        ws.onmessage=(event)=>{
          try{
            const msg=JSON.parse(event.data);
            setLiveMsg(msg);
            if(msg.type==="round"||msg.type==="status") api.monitor().then(setMonitor).catch((problem)=>reportError("Socket status refresh",problem));
          }catch(problem){ reportError("WebSocket message",problem); }
        };
      }catch(problem){ setWsStatus("error"); reportError("WebSocket connection",problem); }
    }
    connect();
    return ()=>{ closed=true; if(reconnectTimer) clearTimeout(reconnectTimer); ws?.close(); };
  },[reportError]);

  async function doLogout(){
    try{
      const {error:signOutError}=await createSupabaseClient().auth.signOut();
      if(signOutError) throw signOutError;
      setAuthed(false);
      await refreshAll();
    }catch(problem){ reportError("Sign out",problem); }
  }

  async function submitFairness(e:any){
    e.preventDefault(); setError("");
    try{
      const payload = {
        ...fairness,
        client_seeds: String(fairness.client_seeds_text||"").split(",").map((s:string)=>s.trim()).filter(Boolean),
        nonce: fairness.nonce===""?null:Number(fairness.nonce),
        recorded_multiplier: fairness.recorded_multiplier===""?null:Number(fairness.recorded_multiplier),
        house_edge_percent: Number(fairness.house_edge_percent||3),
        server_seed: fairness.server_seed||null,
        server_seed_hash: fairness.server_seed_hash||null,
        combined_hash: fairness.combined_hash||null,
        hex_value: fairness.hex_value||null,
        decimal_value: fairness.decimal_value||null,
        round_id: fairness.round_id||null,
      };
      const r = await api.verifyFairness(payload); setFairnessResult(r); const fr=await api.fairnessRecords(); setFairnessRecords(fr);
    }catch(err:any){ setError(err.message); }
  }

  async function prepareHistoricalImport(file:File|null){
    if(!file)return;
    setImportNotice("");setError("");setImportFileName(file.name);
    try{if(file.size>10*1024*1024)throw new Error("File is larger than the 10 MB preview limit.");setImportPreview(parseRoundImport(await file.text(),file.name));}
    catch(problem:any){setImportPreview([]);setError(`Historical import preview: ${problem.message||String(problem)}`);}
  }

  async function importHistoricalPreview(){
    const valid=importPreview.filter(row=>row.record).map(row=>row.record);
    if(!valid.length){setError("Historical import: no valid records to submit.");return;}
    setImportBusy(true);setImportNotice("");setError("");
    try{
      const result=await api.importRounds(valid);
      const imported=Number(result.created??result.imported??0);
      const duplicates=Number(result.duplicates??result.updated_or_duplicates??0);
      const rejected=importPreview.filter(row=>!row.record).length+Number(result.rejected??0);
      const rowErrors=Array.isArray(result.errors)?` ${result.errors.length} server-reported row error(s).`:"";
      setImportNotice(`Historical import complete: ${imported} imported, ${duplicates} duplicates, ${rejected} rejected.${rowErrors} Source: historical_import.`);
      setImportPreview([]);setImportFileName("");await refreshAll();
    }catch(problem:any){setError(`Historical import: ${problem.message||String(problem)}`);}
    finally{setImportBusy(false);}
  }

  async function runSimulation(e:any){
    e.preventDefault(); setError("");
    try{
      const payload = {
        strategy: {
          name: sim.name, base_stake:Number(sim.base_stake), cashout_target:Number(sim.cashout_target),
          use_variable_cashout: !!sim.use_variable_cashout, variable_cashout_low:Number(sim.variable_cashout_low),
          variable_cashout_high:Number(sim.variable_cashout_high), stop_loss:Number(sim.stop_loss), stop_win:Number(sim.stop_win),
          max_rounds:Number(sim.max_rounds), max_session_minutes:Number(sim.max_session_minutes), max_exposure:Number(sim.max_exposure),
          max_consecutive_losses:Number(sim.max_consecutive_losses), cooldown_after_loss:Number(sim.cooldown_after_loss),
          martingale_multiplier:Number(sim.martingale_multiplier), reset_stake_on_win: !!sim.reset_stake_on_win,
        },
        round_count: Number(sim.round_count), source: sim.source, starting_bankroll: Number(sim.starting_bankroll),
        seed: sim.seed===""?null:Number(sim.seed), save_session: true
      };
      const r = await api.simulate(payload); setSimResult(r); setSessions(await api.sessions());
    }catch(err:any){ setError(err.message); }
  }

  async function saveSettings(e:any){
    e.preventDefault(); setError("");
    try{
      const payload = {
        max_stake:Number(settings.max_stake), max_session_exposure:Number(settings.max_session_exposure),
        max_session_loss:Number(settings.max_session_loss), max_daily_loss:Number(settings.max_daily_loss),
        max_consecutive_losses:Number(settings.max_consecutive_losses), max_rounds_per_session:Number(settings.max_rounds_per_session),
        max_session_minutes:Number(settings.max_session_minutes),
      };
      const r = await api.updateSettings(payload); setSettings(r); setSim((current:any)=>capSimulationToRisk(current,r));
    }catch(err:any){ setError(err.message); }
  }

  const chartData = useMemo(()=> (rounds||[]).slice().reverse().map((r:any,i:number)=>({ idx:i+1, round:r.round_id, multiplier:r.multiplier||0 })),[rounds]);
  const distData = useMemo(()=> (dist?.buckets||[]),[dist]);
  const importPreviewRows = useMemo(()=>importPreview.filter((row,index)=>index<100||!row.record),[importPreview]);
  const currentTitle = tabs.find((item)=>item.id===tab)?.label ?? "Overview";
  const databaseStatus = (health?.checks as any)?.database?.status ?? "unknown";
  const readyStatus = health?.readiness ?? "unknown";

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <Link className="brand-lockup" href="/" aria-label="Aviator Analysis Platform home">
          <span className="brand-mark" aria-hidden="true">A</span>
          <span><strong>Aviator</strong><small>ANALYSIS PLATFORM</small></span>
        </Link>
        <div className="sidebar-caption">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Primary navigation">
          {tabs.map((item,index)=>(
            <button key={item.id} type="button" onClick={()=>setTab(item.id)} aria-current={tab===item.id?"page":undefined} className={`nav-item ${tab===item.id?"is-active":""}`}>
              <span className="nav-index">{String(index+1).padStart(2,"0")}</span><span>{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-callout">
          <span className="callout-kicker">DATA SOURCE</span>
          <strong>{monitor?.source ?? "Not connected"}</strong>
          <p>Only imported or authorized observations are treated as historical data.</p>
        </div>
        <div className="sidebar-footnote">Research and simulation only<br/>No real-money execution</div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-title"><span className="breadcrumb">WORKSPACE <span>/</span> {currentTitle.toUpperCase()}</span><h1>{currentTitle}</h1></div>
          <div className="topbar-actions">
            <span className={`status-pill ${readyStatus==="ready"?"status-good":"status-warn"}`}><i/>API {readyStatus}</span>
            <span className={`status-pill ${databaseStatus==="connected"?"status-good":"status-warn"}`}><i/>DB {databaseStatus}</span>
            {authed ? <button className="btn-muted" onClick={doLogout}>Sign out</button> : <Link className="btn-muted" href="/login">Sign in</Link>}
            <button className="btn refresh-btn" onClick={()=>void refreshAll()} disabled={loading} aria-label="Refresh dashboard data">{loading?"Refreshing…":"Refresh"}</button>
          </div>
        </header>

        <main className="page-content">
          <div className="research-notice"><span aria-hidden="true">ⓘ</span><p>Historical analysis only. Past outcomes do not predict future results. Synthetic data is never represented as live operator data.</p></div>
          {error && <div role="alert" className="error-banner"><strong>Some data could not be refreshed.</strong><span>{error}</span><button type="button" onClick={()=>setError("")} aria-label="Dismiss error">×</button></div>}

        {tab==="overview" && (
          <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
            <Card title="Operational Health"><KV k="API liveness" v={health?.status}/><KV k="API readiness" v={readyStatus}/><KV k="Database" v={databaseStatus}/><KV k="Authentication" v={(health?.checks as any)?.authentication?.status}/><KV k="Monitoring" v={(health?.checks as any)?.monitoring?.status}/><KV k="Worker" v={(health?.checks as any)?.worker?.status}/><KV k="Realtime" v={(health?.checks as any)?.realtime?.status}/></Card>
            <Card title="Latest Recorded Round"><KV k="Round ID" v={overview?.latest_round?.round_id}/><KV k="Multiplier" v={overview?.latest_round?.multiplier?`${fmt(overview.latest_round.multiplier)}x`:"-"}/><KV k="Source" v={overview?.latest_round?.source}/><KV k="Time" v={overview?.latest_round?.timestamp}/><KV k="Total stored" v={overview?.total_rounds}/></Card>
            <Card title="Fairness & Risk"><KV k="Verified" v={`${overview?.fairness_verified||0} / ${overview?.fairness_total||0}`}/><KV k="Real-money" v={health?.real_money_enabled?"ENABLED (guarded)":"DISABLED"}/><KV k="Guard" v={health?.real_money_guard_reason}/></Card>
            <Card title="Simulation (last 20)"><KV k="Net result" v={fmt(overview?.simulation_net_last_20)}/><KV k="Total rounds stored" v={overview?.total_rounds}/><KV k="Avg multiplier" v={fmt(overview?.average_multiplier,4)}/><KV k="Max multiplier" v={fmt(overview?.max_multiplier)}/></Card>
            <div className="card xl:col-span-4">
              <div className="flex items-center justify-between mb-2"><h3 className="font-semibold">Recent Multipliers</h3><span className="text-xs text-slate-400">Historical/simulated data only</span></div>
              <div className="h-72">
                {chartData.length ? <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                    <XAxis dataKey="idx" stroke="#94a3b8" />
                    <YAxis stroke="#94a3b8" />
                    <Tooltip />
                    <Line type="monotone" dataKey="multiplier" stroke="#62d7b0" dot={false} />
                  </LineChart>
                </ResponsiveContainer> : <div className="chart-empty"><strong>No round observations yet</strong><span>Imported or authorized historical records will appear here when available.</span></div>}
              </div>
            </div>
          </div>
        )}

        {tab==="live" && (
          <div className="grid lg:grid-cols-3 gap-4">
            <Card title="Live / Monitor Status">
              <KV k="API WebSocket" v={wsStatus}/><KV k="Supabase Realtime" v={realtimeStatus}/><KV k="Connected" v={String(monitor?.connected)}/><KV k="Source" v={monitor?.source}/>
              <KV k="Last heartbeat" v={monitor?.last_heartbeat||"-"}/><KV k="Last round" v={monitor?.last_round_id||"-"}/>
              <KV k="Last error" v={monitor?.last_error||"-"}/>
              <div className="text-xs text-slate-400 mt-3">Live operator SmartFox connection is not auto-guessed. Use simulated/import/authorized adapter mode.</div>
            </Card>
            <div className="card lg:col-span-2">
              <h3 className="font-semibold mb-2">Latest Feed Message</h3>
              <pre className="text-xs bg-slate-950 p-3 rounded-lg overflow-auto max-h-80">{JSON.stringify(liveMsg || {note:"No websocket message yet"}, null, 2)}</pre>
            </div>
            <div className="card lg:col-span-3">
              <h3 className="font-semibold mb-2">Recent Rounds (live refresh)</h3>
              <div className="overflow-auto">
                <table className="table"><thead><tr><th>Round</th><th>Multiplier</th><th>Status</th><th>Source</th><th>Timestamp</th></tr></thead>
                <tbody>{rounds.slice(0,30).map((r:any)=>(<tr key={r.id}><td>{r.round_id}</td><td className={r.multiplier>=2?"text-emerald-300":"text-slate-200"}>{r.multiplier?`${fmt(r.multiplier)}x`:"-"}</td><td>{r.status}</td><td>{r.source}</td><td className="text-slate-400">{r.timestamp}</td></tr>))}</tbody></table>
              </div>
            </div>
          </div>
        )}

        {tab==="odibet" && (
          <div className="grid lg:grid-cols-3 gap-4" data-testid="odibet-monitor-panel">
            <div className="card lg:col-span-3 border border-amber-700/60">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-lg">OdiBet Aviator monitoring</h2>
                  <p className="text-sm text-slate-300 mt-1">Read-only integration is not connected. This panel is a status placeholder, not a live promotion feed.</p>
                </div>
                <span className="status-pill status-warn"><i/>Authorization and live discovery pending</span>
              </div>
            </div>
            <Card title="Worker and authentication">
              <KV k="Connection" v="Not connected"/>
              <KV k="Worker" v="Not deployed"/>
              <KV k="OdiBet authentication" v="No browser session attached"/>
              <KV k="Last successful observation" v="Not available"/>
              <KV k="Recovery state" v="Not running"/>
            </Card>
            <Card title="Latest promotions">
              <KV k="Rain announcements" v="No live feed configured"/>
              <KV k="Free Bet announcements" v="No live feed configured"/>
              <KV k="Promotion status" v="Unavailable until authorized live observations"/>
              <KV k="Detection time" v="Not available"/>
              <KV k="Source" v="No live OdiBet events"/>
            </Card>
            <Card title="Notifications and credits">
              <KV k="Notification history" v="Not configured"/>
              <KV k="Verified Free Bet credits" v="None observed"/>
              <KV k="Cash balance" v="Not read"/>
              <KV k="Claim automation" v="Disabled"/>
              <KV k="Real-money betting" v="Disabled"/>
            </Card>
            <div className="card lg:col-span-3">
              <h3 className="font-semibold mb-2">Next gate</h3>
              <p className="text-sm text-slate-300">The account owner must run the supervised Chrome discovery helper locally after confirming OdiBet permits automated UI observation. No announcements, claim outcomes, or credits are inferred from static bundle data, imported rounds, or simulations.</p>
            </div>
          </div>
        )}

        {tab==="history" && (
          <section className="card history-panel">
            <div className="history-heading"><div><h3 className="font-semibold">Round History</h3><p>Filter stored observations by provenance, multiplier and date. Values reflect recorded data only.</p></div><div className="flex flex-wrap gap-2"><label className="btn-muted cursor-pointer">{importBusy?"Importing…":"Choose CSV / JSON"}<input className="sr-only" type="file" accept=".csv,.json,text/csv,application/json" disabled={importBusy} onChange={(event)=>{void prepareHistoricalImport(event.target.files?.[0]??null);event.currentTarget.value="";}} /></label><button className="btn-muted" type="button" onClick={()=>downloadRoundCsv(historyRows)} disabled={!historyRows.length}>Export current page CSV</button></div></div>{importNotice&&<p role="status" className="text-xs text-emerald-300 mt-2">{importNotice}</p>}<p className="text-xs text-slate-400 mt-2">CSV or JSON preview validates rows before submission. Import is restricted to authorized operator accounts; provenance is always historical_import.</p>{importPreview.length>0&&<section className="mt-4 rounded-xl border border-slate-700 bg-slate-950/40 p-3" aria-label="Historical import preview"><div className="flex flex-wrap items-center justify-between gap-3"><div><h4 className="font-semibold">Preview · {importFileName}</h4><p className="text-xs text-slate-400">{importPreview.filter(row=>row.record).length} valid · {importPreview.filter(row=>!row.record).length} rejected before submission</p></div><div className="flex gap-2"><button className="btn-muted" type="button" disabled={importBusy} onClick={()=>{setImportPreview([]);setImportFileName("");}}>Cancel</button><button className="btn" type="button" disabled={importBusy||!importPreview.some(row=>row.record)} onClick={()=>void importHistoricalPreview()}>{importBusy?"Submitting batch…":"Import valid rows"}</button></div></div>{importBusy&&<p role="status" className="mt-2 text-xs text-amber-200">Submitting one authenticated batch; waiting for server persistence and duplicate counts…</p>}<div className="mt-3 max-h-72 overflow-auto"><table className="table"><thead><tr><th>File row</th><th>Round ID</th><th>Multiplier</th><th>Status</th><th>Validation</th></tr></thead><tbody>{importPreviewRows.map((row,index)=><tr key={`${row.line}-${index}`}><td>{row.line}</td><td>{row.record?.round_id??"—"}</td><td>{row.record?.multiplier??"—"}</td><td>{row.record?.status??"—"}</td><td className={row.errors.length?"text-rose-300":"text-emerald-300"}>{row.errors.join("; ")||"Ready"}</td></tr>)}</tbody></table>{importPreviewRows.length<importPreview.length&&<p className="p-2 text-xs text-slate-400">Showing first 100 valid rows and every rejected row. All {importPreview.length} rows are validated before submission.</p>}</div></section>}
            <div className="history-filters">
              <Field label="Search round ID"><input className="input" value={historySearch} onChange={(event)=>{setHistorySearch(event.target.value);setHistoryPage(0);}} placeholder="Search round identifier" /></Field>
              <Field label="Source"><select className="input" value={historySource} onChange={(event)=>{setHistorySource(event.target.value);setHistoryPage(0);}}><option value="">All sources</option><option value="imported">Imported</option><option value="historical_import">Historical import</option><option value="authorized_live">Authorized live</option><option value="simulated">Simulated</option><option value="simulation">Simulation</option></select></Field>
              <Field label="Min multiplier"><input className="input" type="number" min="1" step="0.01" value={historyMin} onChange={(event)=>{setHistoryMin(event.target.value);setHistoryPage(0);}} /></Field>
              <Field label="Max multiplier"><input className="input" type="number" min="1" step="0.01" value={historyMax} onChange={(event)=>{setHistoryMax(event.target.value);setHistoryPage(0);}} /></Field>
              <Field label="From (UTC)"><input className="input" type="date" value={historyStart} onChange={(event)=>{setHistoryStart(event.target.value);setHistoryPage(0);}} /></Field>
              <Field label="To (UTC)"><input className="input" type="date" value={historyEnd} onChange={(event)=>{setHistoryEnd(event.target.value);setHistoryPage(0);}} /></Field>
              <Field label="Sort"><select className="input" value={historySort} onChange={(event)=>{setHistorySort(event.target.value as typeof historySort);setHistoryPage(0);}}><option value="newest">Newest first</option><option value="oldest">Oldest first</option><option value="multiplier_desc">Multiplier high to low</option><option value="multiplier_asc">Multiplier low to high</option></select></Field>
              <Field label="Rows per page"><select className="input" value={historyPageSize} onChange={(event)=>{setHistoryPageSize(Number(event.target.value));setHistoryPage(0);}}><option value={25}>25</option><option value={50}>50</option><option value={100}>100</option></select></Field>
            </div>
            <div className="history-table-meta"><span>{historyLoading?"Loading records…":`${historyTotal.toLocaleString()} records matched`}</span><span>Page {historyPage+1} of {Math.max(1,Math.ceil(historyTotal/historyPageSize))}</span></div>
            <div className="overflow-auto">
              <table className="table"><thead><tr><th>Round ID</th><th>Multiplier</th><th>Status</th><th>Source</th><th>Timestamp (UTC)</th></tr></thead>
              <tbody>{historyRows.length ? historyRows.map((row:any)=>(<tr key={row.id}><td>{row.round_id}</td><td>{row.multiplier?`${fmt(row.multiplier)}x`:"-"}</td><td>{row.status}</td><td>{row.source}</td><td className="text-slate-400">{row.timestamp}</td></tr>)) : <tr><td colSpan={5} className="empty-table-cell">{historyLoading?"Loading historical rounds…":"No records match these filters."}</td></tr>}</tbody></table>
            </div>
            <div className="history-pagination"><button className="btn-muted" type="button" onClick={()=>setHistoryPage((page)=>Math.max(0,page-1))} disabled={historyPage===0||historyLoading}>Previous</button><button className="btn-muted" type="button" onClick={()=>setHistoryPage((page)=>page+1)} disabled={historyLoading||(historyPage+1)*historyPageSize>=historyTotal}>Next</button></div>
          </section>
        )}

        {tab==="fairness" && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="font-semibold mb-2">Verify Round Fairness</h3>
              <p className="text-xs text-slate-400 mb-3">Uses only explicit algorithms. If preimage/concatenation is unknown, result is INSUFFICIENT_DATA (no guessing).</p>
              <form onSubmit={submitFairness} className="grid grid-cols-2 gap-3">
                <Field label="Round ID"><input className="input" value={fairness.round_id} onChange={e=>setFairness({...fairness,round_id:e.target.value})}/></Field>
                <Field label="Algorithm">
                  <select className="input" value={fairness.algorithm} onChange={e=>setFairness({...fairness,algorithm:e.target.value})}>
                    <option value="auto">auto (conservative)</option>
                    <option value="spribe_sha512_52bit_3pct">spribe_sha512_52bit_3pct (plausible)</option>
                    <option value="spribe_sha512_52bit_no_edge">spribe_sha512_52bit_no_edge</option>
                    <option value="sha256_first8_hex_dec_mod">sha256_first8_hex_dec_mod (demo only)</option>
                    <option value="insufficient_data">insufficient_data</option>
                  </select>
                </Field>
                <Field label="Server seed" full><input className="input" value={fairness.server_seed} onChange={e=>setFairness({...fairness,server_seed:e.target.value})}/></Field>
                <Field label="Server seed SHA-256 commitment" full><input className="input" value={fairness.server_seed_hash} onChange={e=>setFairness({...fairness,server_seed_hash:e.target.value})}/></Field>
                <Field label="Client seeds (comma-separated)" full><input className="input" value={fairness.client_seeds_text} onChange={e=>setFairness({...fairness,client_seeds_text:e.target.value})}/></Field>
                <Field label="Combined hash (optional)"><input className="input" value={fairness.combined_hash} onChange={e=>setFairness({...fairness,combined_hash:e.target.value})}/></Field>
                <Field label="Nonce (optional)"><input className="input" value={fairness.nonce} onChange={e=>setFairness({...fairness,nonce:e.target.value})}/></Field>
                <Field label="Hex value"><input className="input" value={fairness.hex_value} onChange={e=>setFairness({...fairness,hex_value:e.target.value})}/></Field>
                <Field label="Decimal value"><input className="input" value={fairness.decimal_value} onChange={e=>setFairness({...fairness,decimal_value:e.target.value})}/></Field>
                <Field label="Recorded multiplier"><input className="input" value={fairness.recorded_multiplier} onChange={e=>setFairness({...fairness,recorded_multiplier:e.target.value})}/></Field>
                <Field label="House edge %"><input className="input" value={fairness.house_edge_percent} onChange={e=>setFairness({...fairness,house_edge_percent:e.target.value})}/></Field>
                <div className="col-span-2"><button className="btn" type="submit">Verify & Save</button></div>
              </form>
            </div>
            <div className="card">
              <h3 className="font-semibold mb-2">Verification Result</h3>
              {fairnessResult ? (
                <div className="space-y-2 text-sm">
                  <KV k="Status" v={fairnessResult.verification_status}/>
                  <KV k="Algorithm" v={fairnessResult.algorithm}/>
                  <KV k="Commitment valid" v={String(fairnessResult.server_seed_commitment_valid)}/>
                  <KV k="Hex" v={fairnessResult.hex_value}/>
                  <KV k="Decimal" v={fairnessResult.decimal_value}/>
                  <KV k="Calculated multiplier" v={fairnessResult.calculated_multiplier?`${fmt(fairnessResult.calculated_multiplier)}x`:"-"}/>
                  <KV k="Recorded multiplier" v={fairnessResult.recorded_multiplier?`${fmt(fairnessResult.recorded_multiplier)}x`:"-"}/>
                  <KV k="Matches" v={String(fairnessResult.matches_recorded)}/>
                  <div className="text-xs text-slate-300 bg-slate-950 p-3 rounded-lg whitespace-pre-wrap">{fairnessResult.verification_notes}</div>
                </div>
              ) : <div className="text-slate-400 text-sm">No verification run yet.</div>}
            </div>
            <div className="card lg:col-span-2">
              <h3 className="font-semibold mb-2">Saved Fairness Records</h3>
              <div className="overflow-auto">
                <table className="table"><thead><tr><th>Round</th><th>Status</th><th>Algorithm</th><th>Calc</th><th>Recorded</th><th>Hex</th><th>Notes</th></tr></thead>
                <tbody>{fairnessRecords.map((r:any)=>(<tr key={r.id}><td>{r.round_id}</td><td>{r.verification_status}</td><td className="text-xs">{r.algorithm}</td><td>{r.calculated_multiplier??"-"}</td><td>{r.recorded_multiplier??"-"}</td><td className="text-xs">{r.hex_value||"-"}</td><td className="text-xs text-slate-400 max-w-md truncate" title={r.verification_notes||""}>{r.verification_notes}</td></tr>))}</tbody></table>
              </div>
            </div>
          </div>
        )}

        {tab==="simulator" && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="font-semibold mb-2">Strategy Simulator (historical/simulated)</h3>
              <p className="text-xs text-amber-300 mb-3">Simulation only. No prediction of future crash points. No guaranteed profit.</p>
              {!authed && <div className="text-xs text-red-300 mb-3">Login required to run/save simulations.</div>}
              <form onSubmit={runSimulation} className="grid grid-cols-2 gap-3">
                <Field label="Strategy name"><input className="input" value={sim.name} onChange={e=>setSim({...sim,name:e.target.value})}/></Field>
                <Field label="Data source">
                  <select className="input" value={sim.source} onChange={e=>setSim({...sim,source:e.target.value})}>
                    <option value="stored">stored rounds</option>
                    <option value="generated">generated simulated</option>
                  </select>
                </Field>
                <Field label="Base stake"><input type="number" step="0.01" className="input" value={sim.base_stake} onChange={e=>setSim({...sim,base_stake:e.target.value})}/></Field>
                <Field label="Cashout target"><input type="number" step="0.01" className="input" value={sim.cashout_target} onChange={e=>setSim({...sim,cashout_target:e.target.value})}/></Field>
                <Field label="Stop loss"><input type="number" step="0.01" className="input" value={sim.stop_loss} onChange={e=>setSim({...sim,stop_loss:e.target.value})}/></Field>
                <Field label="Stop win"><input type="number" step="0.01" className="input" value={sim.stop_win} onChange={e=>setSim({...sim,stop_win:e.target.value})}/></Field>
                <Field label="Max rounds"><input type="number" className="input" value={sim.max_rounds} onChange={e=>setSim({...sim,max_rounds:e.target.value})}/></Field>
                <Field label="Round count (data)"><input type="number" className="input" value={sim.round_count} onChange={e=>setSim({...sim,round_count:e.target.value})}/></Field>
                <Field label="Max exposure"><input type="number" className="input" value={sim.max_exposure} onChange={e=>setSim({...sim,max_exposure:e.target.value})}/></Field>
                <Field label="Max consecutive losses"><input type="number" className="input" value={sim.max_consecutive_losses} onChange={e=>setSim({...sim,max_consecutive_losses:e.target.value})}/></Field>
                <Field label="Cooldown after loss"><input type="number" className="input" value={sim.cooldown_after_loss} onChange={e=>setSim({...sim,cooldown_after_loss:e.target.value})}/></Field>
                <Field label="Martingale multiplier"><input type="number" step="0.01" className="input" value={sim.martingale_multiplier} onChange={e=>setSim({...sim,martingale_multiplier:e.target.value})}/></Field>
                <Field label="Starting bankroll"><input type="number" className="input" value={sim.starting_bankroll} onChange={e=>setSim({...sim,starting_bankroll:e.target.value})}/></Field>
                <Field label="Seed (optional)"><input className="input" value={sim.seed} onChange={e=>setSim({...sim,seed:e.target.value})}/></Field>
                <label className="flex items-center gap-2 text-sm col-span-2"><input type="checkbox" checked={!!sim.use_variable_cashout} onChange={e=>setSim({...sim,use_variable_cashout:e.target.checked})}/> Use variable cashout (low after win / high after loss)</label>
                <Field label="Variable low"><input type="number" step="0.01" className="input" value={sim.variable_cashout_low} onChange={e=>setSim({...sim,variable_cashout_low:e.target.value})}/></Field>
                <Field label="Variable high"><input type="number" step="0.01" className="input" value={sim.variable_cashout_high} onChange={e=>setSim({...sim,variable_cashout_high:e.target.value})}/></Field>
                <div className="col-span-2"><button className="btn" type="submit">Run Simulation</button></div>
              </form>
            </div>
            <div className="card">
              <h3 className="font-semibold mb-2">Simulation Result</h3>
              {simResult ? (
                <div className="space-y-2 text-sm">
                  <div className="grid grid-cols-2 gap-2">
                    <KV k="Net result" v={fmt(simResult.summary.net_result)} />
                    <KV k="ROI %" v={fmt(simResult.summary.roi_percent)} />
                    <KV k="Bets" v={simResult.summary.bets_placed} />
                    <KV k="W/L" v={`${simResult.summary.wins}/${simResult.summary.losses}`} />
                    <KV k="Max drawdown" v={fmt(simResult.summary.max_drawdown)} />
                    <KV k="Longest loss streak" v={simResult.summary.longest_losing_streak} />
                    <KV k="Exposure" v={fmt(simResult.summary.total_exposure)} />
                    <KV k="Stop reason" v={simResult.summary.stop_reason} />
                  </div>
                  <div className="text-xs text-slate-300 bg-slate-950 p-3 rounded-lg whitespace-pre-wrap">{simResult.summary.disclaimer}</div>
                  <div className="rounded-lg border border-slate-700 bg-slate-950/60 p-3 text-xs text-slate-300">
                    <strong className="block mb-1">Data provenance and assumptions</strong>
                    {(simResult.summary.assumptions||[]).map((assumption:string,index:number)=><div key={index}>• {assumption}</div>)}
                  </div>
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={(simResult.bets||[]).map((b:any,i:number)=>({i:i+1, bankroll:b.bankroll_after}))}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                        <XAxis dataKey="i" stroke="#94a3b8" /><YAxis stroke="#94a3b8" /><Tooltip />
                        <Line type="monotone" dataKey="bankroll" stroke="#4cc9a8" dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              ) : <div className="text-slate-400 text-sm">No simulation run yet.</div>}
            </div>
            <div className="card lg:col-span-2">
              <h3 className="font-semibold mb-2">Saved Sessions</h3>
              <div className="overflow-auto">
                <table className="table"><thead><tr><th>ID</th><th>Strategy</th><th>Rounds</th><th>Source</th><th>Net</th><th>ROI%</th><th>Stop reason</th><th>Created</th></tr></thead>
                <tbody>{sessions.map((s:any)=>(<tr key={s.id}><td>{s.id}</td><td>{s.strategy_name}</td><td>{s.rounds_simulated}</td><td className="text-xs" title={s.source_note||""}>{s.source||"-"}</td><td>{fmt(s.summary?.net_result)}</td><td>{fmt(s.summary?.roi_percent)}</td><td className="text-xs">{s.stop_reason}</td><td className="text-xs text-slate-400">{s.created_at}</td></tr>))}</tbody></table>
              </div>
            </div>
          </div>
        )}

        {tab==="risk" && (
          <div className="grid lg:grid-cols-2 gap-4">
            <Card title="Active Risk Limits (backend-enforced)">
              <KV k="Max stake" v={settings?.max_stake}/><KV k="Max session exposure" v={settings?.max_session_exposure}/>
              <KV k="Max session loss" v={settings?.max_session_loss}/><KV k="Max daily loss" v={settings?.max_daily_loss}/>
              <KV k="Max consecutive losses" v={settings?.max_consecutive_losses}/><KV k="Max rounds/session" v={settings?.max_rounds_per_session}/>
              <KV k="Max session minutes" v={settings?.max_session_minutes}/>
              <div className="text-xs text-slate-400 mt-3">Risk controls are enforced by backend simulation/risk manager. Frontend cannot override limits.</div>
            </Card>
            <Card title="Real-Money Guard">
              <KV k="Real-money enabled" v={String(health?.real_money_enabled)}/>
              <KV k="Real-money ready" v={String(health?.real_money_ready)}/>
              <KV k="Guard reason" v={health?.real_money_guard_reason}/>
              <div className="text-xs text-amber-300 mt-3">Real-money execution remains disabled unless an authorized, documented operator integration is configured and independently reviewed.</div>
            </Card>
          </div>
        )}

        {tab==="analytics" && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="font-semibold mb-2">Multiplier Distribution (stored rounds)</h3>
              <div className="h-72">
                {distData.length ? <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={distData}><CartesianGrid strokeDasharray="3 3" stroke="#334155" /><XAxis dataKey="bucket" stroke="#94a3b8" /><YAxis stroke="#94a3b8" /><Tooltip /><Bar dataKey="count" fill="#62d7b0" /></BarChart>
                </ResponsiveContainer> : <div className="chart-empty"><strong>No distribution available</strong><span>There are no stored round observations for this view.</span></div>}
              </div>
            </div>
            <Card title="Performance Summary">
              <KV k="Total rounds" v={overview?.total_rounds}/><KV k="Average multiplier" v={fmt(overview?.average_multiplier,4)}/>
              <KV k="Min multiplier" v={fmt(overview?.min_multiplier)}/><KV k="Max multiplier" v={fmt(overview?.max_multiplier)}/>
              <KV k="Under 2.00x rate" v={overview?.under_2_rate!=null?`${fmt(overview.under_2_rate*100)}%`:"-"}/>
              <KV k="Over 10.00x rate" v={overview?.over_10_rate!=null?`${fmt(overview.over_10_rate*100)}%`:"-"}/>
              <KV k="Simulation net (last 20)" v={fmt(overview?.simulation_net_last_20)}/>
            </Card>
          </div>
        )}

        {tab==="logs" && (
          <div className="card">
            <h3 className="font-semibold mb-2">Recent System Events</h3>
            <div className="overflow-auto">
              <table className="table"><thead><tr><th>ID</th><th>Type</th><th>Round</th><th>Source</th><th>Time</th></tr></thead>
              <tbody>{(overview?.recent_events||[]).map((e:any)=>(<tr key={e.id}><td>{e.id}</td><td>{e.event_type}</td><td>{e.round_id||"-"}</td><td>{e.source}</td><td className="text-xs text-slate-400">{e.created_at}</td></tr>))}</tbody></table>
            </div>
          </div>
        )}

        {tab==="settings" && (
          <div className="grid lg:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="font-semibold mb-2">Account session</h3>
              {authed ? (
                <div className="text-sm text-emerald-300">Signed in with the Supabase browser session.</div>
              ) : (
                <div className="space-y-3"><p className="text-sm text-slate-400">Sign in to the configured account to access protected operations.</p><Link className="btn inline-flex" href="/login">Open sign in</Link></div>
              )}
              <p className="text-xs text-slate-400 mt-3">The dashboard uses the Supabase session; legacy browser-stored admin tokens are not used.</p>
            </div>
            <div className="card">
              <h3 className="font-semibold mb-2">Runtime Settings</h3>
              {!settings ? <div className="text-slate-400 text-sm">Loading...</div> : (
                <form onSubmit={saveSettings} className="grid grid-cols-2 gap-3">
                  <div className="col-span-2 rounded-lg border border-slate-700 bg-slate-950/60 p-3">
                    <div className="label">Monitor source · deployment managed</div>
                    <div className="text-sm text-slate-100">{settings.monitor_source || "not configured"}</div>
                    <p className="mt-1 text-xs text-slate-400">Changing this setting here cannot start a worker or connect a data source. No live adapter is configured in production.</p>
                  </div>
                  <Field label="Max stake"><input className="input" type="number" value={settings.max_stake} onChange={e=>setSettings({...settings,max_stake:e.target.value})}/></Field>
                  <Field label="Max session exposure"><input className="input" type="number" value={settings.max_session_exposure} onChange={e=>setSettings({...settings,max_session_exposure:e.target.value})}/></Field>
                  <Field label="Max session loss"><input className="input" type="number" value={settings.max_session_loss} onChange={e=>setSettings({...settings,max_session_loss:e.target.value})}/></Field>
                  <Field label="Max daily loss"><input className="input" type="number" value={settings.max_daily_loss} onChange={e=>setSettings({...settings,max_daily_loss:e.target.value})}/></Field>
                  <Field label="Max consecutive losses"><input className="input" type="number" value={settings.max_consecutive_losses} onChange={e=>setSettings({...settings,max_consecutive_losses:e.target.value})}/></Field>
                  <Field label="Max rounds/session"><input className="input" type="number" value={settings.max_rounds_per_session} onChange={e=>setSettings({...settings,max_rounds_per_session:e.target.value})}/></Field>
                  <Field label="Max session minutes"><input className="input" type="number" value={settings.max_session_minutes} onChange={e=>setSettings({...settings,max_session_minutes:e.target.value})}/></Field>
                  <div className="col-span-2"><button className="btn" type="submit" disabled={!authed}>Save Settings</button></div>
                </form>
              )}
            </div>
          </div>
        )}

        <footer className="app-footer">
          Data provenance is shown where available. No real-money automation. Historical results do not predict future outcomes.
        </footer>
        </main>
      </div>
    </div>
  );
}

function downloadRoundCsv(rows:any[]){
  if(!rows.length) return;
  const fields:[string,string][] = [["round_id","Round ID"],["multiplier","Multiplier"],["status","Status"],["source","Source"],["timestamp","Timestamp"]];
  const quote=(value:unknown)=>`"${String(value??"").replaceAll('"','""')}"`;
  const csv=[fields.map(([,label])=>quote(label)).join(","),...rows.map((row)=>fields.map(([key])=>quote(row[key])).join(","))].join("\r\n");
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  const link=document.createElement("a");
  link.href=url;
  link.download=`aviator-rounds-${new Date().toISOString().slice(0,10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
}

function Card({title, children}:{title:string; children:any}){
  return <div className="card"><h3 className="font-semibold mb-3">{title}</h3><div className="space-y-2 text-sm">{children}</div></div>;
}
function KV({k,v}:{k:string; v:any}){ return <div className="flex justify-between gap-3"><span className="text-slate-400">{k}</span><span className="text-slate-100 text-right break-all">{v===undefined||v===null||v===""?"-":String(v)}</span></div>; }
function Field({label,children,full}:{label:string;children:any;full?:boolean}){ return <label className={full?"col-span-2 block":"block"}><span className="label">{label}</span>{children}</label>; }
