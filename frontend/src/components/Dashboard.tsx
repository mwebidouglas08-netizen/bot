"use client";

import { useEffect, useMemo, useState } from "react";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, BarChart, Bar } from "recharts";
import { api, WS_URL, getToken, setToken, clearToken } from "@/lib/api";
import { createClient as createSupabaseClient } from "@/lib/supabase/client";

type Tab = "overview"|"live"|"history"|"fairness"|"simulator"|"risk"|"analytics"|"logs"|"settings";

const tabs: {id:Tab; label:string}[] = [
  {id:"overview",label:"Overview"},
  {id:"live",label:"Live Monitor"},
  {id:"history",label:"Round History"},
  {id:"fairness",label:"Fairness Verification"},
  {id:"simulator",label:"Strategy Simulator"},
  {id:"risk",label:"Risk Management"},
  {id:"analytics",label:"Performance Analytics"},
  {id:"logs",label:"System Logs"},
  {id:"settings",label:"Settings"},
];

function fmt(n:any, d=2){ if(n===null||n===undefined||Number.isNaN(Number(n))) return "-"; return Number(n).toFixed(d); }

export default function Dashboard(){
  const [tab,setTab]=useState<Tab>("overview");
  const [health,setHealth]=useState<any>(null);
  const [monitor,setMonitor]=useState<any>(null);
  const [overview,setOverview]=useState<any>(null);
  const [rounds,setRounds]=useState<any[]>([]);
  const [dist,setDist]=useState<any>(null);
  const [logs,setLogs]=useState<any[]>([]);
  const [error,setError]=useState<string>("");
  const [loading,setLoading]=useState(false);
  const [wsStatus,setWsStatus]=useState("not configured");
  const [realtimeStatus,setRealtimeStatus]=useState("not configured");
  const [liveMsg,setLiveMsg]=useState<any>(null);

  // auth
  const [username,setUsername]=useState("admin");
  const [password,setPassword]=useState("");
  const [authed,setAuthed]=useState<boolean>(false);

  // fairness form
  const [fairness,setFairness]=useState<any>({
    round_id:"5697476",
    server_seed:"Wmaw8cebUPRHTrDYzOvs8dHFISMcRlwhkO73MEsq",
    server_seed_hash:"",
    client_seeds_text:"05cd58a4bb9f1964dfb9, afeabb905240cf1147f8, 326d2b0664554bbef941",
    nonce:"",
    combined_hash:"",
    hex_value:"e5e3ce53b3e00",
    decimal_value:"4044265310862848",
    recorded_multiplier:"9.51",
    algorithm:"spribe_sha512_52bit_3pct",
    house_edge_percent:"3"
  });
  const [fairnessResult,setFairnessResult]=useState<any>(null);
  const [fairnessRecords,setFairnessRecords]=useState<any[]>([]);

  // simulation form
  const [sim,setSim]=useState<any>({
    name:"conservative-fixed", base_stake:1, cashout_target:1.5, use_variable_cashout:false,
    variable_cashout_low:1.3, variable_cashout_high:2.0, stop_loss:50, stop_win:50, max_rounds:200,
    max_session_minutes:60, max_exposure:500, max_consecutive_losses:10, cooldown_after_loss:0,
    martingale_multiplier:1.0, reset_stake_on_win:true, round_count:200, source:"stored", starting_bankroll:1000, seed:42
  });
  const [simResult,setSimResult]=useState<any>(null);
  const [sessions,setSessions]=useState<any[]>([]);

  // settings
  const [settings,setSettings]=useState<any>(null);

  async function refreshAll(){
    setLoading(true); setError("");
    try{
      const [h,m,o,r,d,fr,sess,st] = await Promise.all([
        api.health(), api.monitor(), api.analytics(), api.rounds(100), api.distribution(), api.fairnessRecords(), api.sessions(), api.settings()
      ]);
      setHealth(h); setMonitor(m); setOverview(o); setRounds(r); setDist(d); setFairnessRecords(fr); setSessions(sess); setSettings(st);
      setLogs((o?.recent_events||[]));
      setAuthed(!!getToken());
    }catch(e:any){ setError(e.message||String(e)); }
    finally{ setLoading(false); }
  }

  // Initial API loading is asynchronous and intentionally shares the manual refresh path.
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(()=>{ void refreshAll(); const t=setInterval(()=>{ api.monitor().then(setMonitor).catch(()=>{}); api.analytics().then(setOverview).catch(()=>{}); api.rounds(100).then(setRounds).catch(()=>{}); }, 5000); return ()=>clearInterval(t); },[]);

  useEffect(()=>{
    const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
    const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
    if (!url || !key) return;
    let disposed = false;
    let channel: ReturnType<ReturnType<typeof createSupabaseClient>["channel"]> | undefined;
    try {
      const supabase = createSupabaseClient();
      channel = supabase.channel("dashboard-data")
        .on("postgres_changes", { event: "*", schema: "public", table: "rounds" }, () => { api.rounds(100).then(setRounds).catch(()=>{}); api.analytics().then(setOverview).catch(()=>{}); })
        .on("postgres_changes", { event: "*", schema: "public", table: "simulation_sessions" }, () => { api.sessions().then(setSessions).catch(()=>{}); })
        .subscribe((status) => { if (!disposed) setRealtimeStatus(status.toLowerCase()); });
    } catch { queueMicrotask(() => { if (!disposed) setRealtimeStatus("unavailable"); }); }
    return () => { disposed = true; if (channel) createSupabaseClient().removeChannel(channel).catch(()=>{}); };
  },[]);

  useEffect(()=>{
    if (!WS_URL) return;
    let ws: WebSocket | null = null;
    let closed = false;
    function connect(){
      try{
        ws = new WebSocket(WS_URL);
        setWsStatus("connecting");
        ws.onopen=()=>setWsStatus("connected");
        ws.onclose=()=>{ setWsStatus("disconnected"); if(!closed) setTimeout(connect, 2000); };
        ws.onerror=()=>setWsStatus("error");
        ws.onmessage=(ev)=>{ try{ const msg=JSON.parse(ev.data); setLiveMsg(msg); if(msg.type==="round"||msg.type==="status"){ api.monitor().then(setMonitor).catch(()=>{}); } }catch{} };
      }catch{ setWsStatus("error"); }
    }
    connect();
    return ()=>{ closed=true; ws?.close(); };
  },[]);

  async function doLogin(e:any){ e.preventDefault(); setError(""); try{ const r=await api.login(username,password); setToken(r.access_token); setAuthed(true); await refreshAll(); }catch(err:any){ setError(err.message); } }
  function doLogout(){ clearToken(); setAuthed(false); }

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
        monitor_source: settings.monitor_source,
        max_stake:Number(settings.max_stake), max_session_exposure:Number(settings.max_session_exposure),
        max_session_loss:Number(settings.max_session_loss), max_daily_loss:Number(settings.max_daily_loss),
        max_consecutive_losses:Number(settings.max_consecutive_losses), max_rounds_per_session:Number(settings.max_rounds_per_session),
        max_session_minutes:Number(settings.max_session_minutes),
      };
      const r = await api.updateSettings(payload); setSettings(r);
    }catch(err:any){ setError(err.message); }
  }

  const chartData = useMemo(()=> (rounds||[]).slice().reverse().map((r:any,i:number)=>({ idx:i+1, round:r.round_id, multiplier:r.multiplier||0 })),[rounds]);
  const distData = useMemo(()=> (dist?.buckets||[]),[dist]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-slate-800 bg-slate-950/60 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center justify-between gap-4">
          <div>
            <div className="text-lg font-semibold text-accent">Aviator Analysis Platform</div>
            <div className="text-xs text-slate-400">Monitoring, fairness verification, and strategy simulation (no prediction / no guaranteed profit)</div>
          </div>
          <div className="flex items-center gap-3 text-xs">
            <span className={`badge ${health?.status==="ok"?"bg-emerald-900 text-emerald-200":"bg-red-900 text-red-200"}`}>API: {health?.status||"unknown"}</span>
            <span className={`badge ${monitor?.connected?"bg-emerald-900 text-emerald-200":"bg-amber-900 text-amber-200"}`}>Monitor: {monitor?.connected?"connected":"degraded"}</span>
            <span className={`badge ${wsStatus==="connected"?"bg-emerald-900 text-emerald-200":"bg-slate-700 text-slate-200"}`}>WS: {wsStatus}</span>
            {authed ? <button className="btn-muted" onClick={doLogout}>Logout</button> : <span className="text-slate-400">Admin login required for imports/simulations/settings</span>}
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-4 py-4">
        {error && <div className="mb-4 p-3 rounded-lg bg-red-950 border border-red-800 text-red-200 text-sm">{error}</div>}
        <div className="flex flex-wrap gap-2 mb-4">
          {tabs.map(t=> (
            <button key={t.id} onClick={()=>setTab(t.id)} className={`px-3 py-2 rounded-lg text-sm ${tab===t.id?"bg-accent text-slate-900 font-semibold":"bg-slate-800 text-slate-200 hover:bg-slate-700"}`}>{t.label}</button>
          ))}
          <button className="ml-auto btn-muted" onClick={refreshAll}>{loading?"Loading...":"Refresh"}</button>
        </div>

        {tab==="overview" && (
          <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">
            <Card title="System Status"><KV k="API" v={health?.status}/><KV k="Env" v={health?.env}/><KV k="Monitor source" v={monitor?.source}/><KV k="Last heartbeat" v={monitor?.last_heartbeat||"-"}/></Card>
            <Card title="Latest Round"><KV k="Round ID" v={overview?.latest_round?.round_id}/><KV k="Multiplier" v={overview?.latest_round?.multiplier?`${fmt(overview.latest_round.multiplier)}x`:"-"}/><KV k="Source" v={overview?.latest_round?.source}/><KV k="Time" v={overview?.latest_round?.timestamp}/></Card>
            <Card title="Fairness & Risk"><KV k="Verified" v={`${overview?.fairness_verified||0} / ${overview?.fairness_total||0}`}/><KV k="Real-money" v={health?.real_money_enabled?"ENABLED (guarded)":"DISABLED"}/><KV k="Guard" v={health?.real_money_guard_reason}/></Card>
            <Card title="Simulation (last 20)"><KV k="Net result" v={fmt(overview?.simulation_net_last_20)}/><KV k="Total rounds stored" v={overview?.total_rounds}/><KV k="Avg multiplier" v={fmt(overview?.average_multiplier,4)}/><KV k="Max multiplier" v={fmt(overview?.max_multiplier)}/></Card>
            <div className="card xl:col-span-4">
              <div className="flex items-center justify-between mb-2"><h3 className="font-semibold">Recent Multipliers</h3><span className="text-xs text-slate-400">Historical/simulated data only</span></div>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
                    <XAxis dataKey="idx" stroke="#94a3b8" />
                    <YAxis stroke="#94a3b8" />
                    <Tooltip />
                    <Line type="monotone" dataKey="multiplier" stroke="#4cc9a8" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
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

        {tab==="history" && (
          <div className="card">
            <div className="flex items-center justify-between mb-3"><h3 className="font-semibold">Round History</h3><div className="text-xs text-slate-400">Stored in database (simulated/imported/authorized)</div></div>
            <div className="overflow-auto">
              <table className="table"><thead><tr><th>ID</th><th>Round</th><th>Multiplier</th><th>Status</th><th>Source</th><th>Timestamp</th></tr></thead>
              <tbody>{rounds.map((r:any)=>(<tr key={r.id}><td>{r.id}</td><td>{r.round_id}</td><td>{r.multiplier?`${fmt(r.multiplier)}x`:"-"}</td><td>{r.status}</td><td>{r.source}</td><td className="text-slate-400">{r.timestamp}</td></tr>))}</tbody></table>
            </div>
          </div>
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
                <table className="table"><thead><tr><th>ID</th><th>Strategy</th><th>Rounds</th><th>Net</th><th>ROI%</th><th>Stop reason</th><th>Created</th></tr></thead>
                <tbody>{sessions.map((s:any)=>(<tr key={s.id}><td>{s.id}</td><td>{s.strategy_name}</td><td>{s.rounds_simulated}</td><td>{fmt(s.summary?.net_result)}</td><td>{fmt(s.summary?.roi_percent)}</td><td className="text-xs">{s.stop_reason}</td><td className="text-xs text-slate-400">{s.created_at}</td></tr>))}</tbody></table>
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
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={distData}><CartesianGrid strokeDasharray="3 3" stroke="#334155" /><XAxis dataKey="bucket" stroke="#94a3b8" /><YAxis stroke="#94a3b8" /><Tooltip /><Bar dataKey="count" fill="#4cc9a8" /></BarChart>
                </ResponsiveContainer>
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
              <h3 className="font-semibold mb-2">Admin Login</h3>
              {authed ? (
                <div className="text-sm text-emerald-300">Authenticated. Admin actions enabled.</div>
              ) : (
                <form onSubmit={doLogin} className="space-y-3">
                  <Field label="Username"><input className="input" value={username} onChange={e=>setUsername(e.target.value)} /></Field>
                  <Field label="Password"><input type="password" className="input" value={password} onChange={e=>setPassword(e.target.value)} /></Field>
                  <button className="btn" type="submit">Login</button>
                </form>
              )}
              <p className="text-xs text-slate-400 mt-3">Default dev credentials come from backend env (`ADMIN_USERNAME`/`ADMIN_PASSWORD`). Change before deployment.</p>
            </div>
            <div className="card">
              <h3 className="font-semibold mb-2">Runtime Settings</h3>
              {!settings ? <div className="text-slate-400 text-sm">Loading...</div> : (
                <form onSubmit={saveSettings} className="grid grid-cols-2 gap-3">
                  <Field label="Monitor source">
                    <select className="input" value={settings.monitor_source} onChange={e=>setSettings({...settings,monitor_source:e.target.value})}>
                      <option value="simulated">simulated</option>
                      <option value="import">import</option>
                      <option value="authorized_api">authorized_api (guarded)</option>
                    </select>
                  </Field>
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

        <footer className="mt-8 text-xs text-slate-500 border-t border-slate-800 pt-4">
          Data labels: simulated/imported/authorized only. No real-money automation. Historical results do not predict future Aviator outcomes.
        </footer>
      </div>
    </div>
  );
}

function Card({title, children}:{title:string; children:any}){
  return <div className="card"><h3 className="font-semibold mb-3">{title}</h3><div className="space-y-2 text-sm">{children}</div></div>;
}
function KV({k,v}:{k:string; v:any}){ return <div className="flex justify-between gap-3"><span className="text-slate-400">{k}</span><span className="text-slate-100 text-right break-all">{v===undefined||v===null||v===""?"-":String(v)}</span></div>; }
function Field({label,children,full}:{label:string;children:any;full?:boolean}){ return <label className={full?"col-span-2 block":"block"}><span className="label">{label}</span>{children}</label>; }
