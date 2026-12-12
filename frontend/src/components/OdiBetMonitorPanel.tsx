"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { createClient } from "@/lib/supabase/client";

type Row = Record<string, unknown>;
type PanelState = "loading" | "ready" | "signed_out" | "schema_missing" | "unavailable";

function text(value: unknown, fallback = "—") {
  return typeof value === "string" && value.trim() ? value : fallback;
}

function when(value: unknown) {
  if (typeof value !== "string") return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
}

function errorKind(error: { code?: string; message?: string } | null) {
  if (!error) return "";
  const code = error.code || "";
  if (["42P01", "PGRST204", "PGRST205"].includes(code)) return "schema_missing";
  return "unavailable";
}

function Status({ value }: { value: string }) {
  const positive = ["observing", "valid", "delivered", "ready", "realtime_subscribed"].includes(value);
  const negative = ["blocked", "expired", "failed", "reauth_required", "degraded"].includes(value);
  return <span className={`status-pill ${positive ? "status-good" : negative ? "status-bad" : "status-warn"}`}><i />{value.replaceAll("_", " ")}</span>;
}

function Empty({ children }: { children: string }) {
  return <p className="text-sm text-slate-400 py-2">{children}</p>;
}

function Card({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}><h3 className="font-semibold mb-3">{title}</h3>{children}</section>;
}

export default function OdiBetMonitorPanel() {
  const [panelState, setPanelState] = useState<PanelState>("loading");
  const [worker, setWorker] = useState<Row | null>(null);
  const [configuration, setConfiguration] = useState<Row | null>(null);
  const [events, setEvents] = useState<Row[]>([]);
  const [notifications, setNotifications] = useState<Row[]>([]);
  const [credits, setCredits] = useState<Row[]>([]);
  const [errors, setErrors] = useState<Row[]>([]);
  const [realtime, setRealtime] = useState("connecting");
  const [lastRefresh, setLastRefresh] = useState<string | null>(null);
  const [now, setNow] = useState(0);

  useEffect(() => {
    const client = createClient();
    let active = true;
    let refreshTimer: ReturnType<typeof setInterval> | undefined;
    let clockTimer: ReturnType<typeof setInterval> | undefined;
    let channel: ReturnType<typeof client.channel> | undefined;
    let ownerId = "";

    const refresh = async () => {
      if (!ownerId) return;
      const [workerResult, configurationResult, eventResult, notificationResult, creditResult, errorResult] = await Promise.all([
        client.from("odibet_worker_status")
          .select("worker_state,auth_state,browser_state,worker_process_alive,worker_id,last_heartbeat,last_observed_at,last_successful_observation_at,worker_started_at,reconnect_count,last_error_code")
          .eq("owner_id", ownerId).maybeSingle(),
        client.from("odibet_monitor_configurations")
          .select("monitor_enabled,observation_authorized,cloud_session_authorized,notification_channels,updated_at")
          .eq("owner_id", ownerId).maybeSingle(),
        client.from("odibet_promotion_events")
          .select("id,event_id,promotion_type,promotion_status,confidence,identity_quality,display_text,amount_display,observed_at,visible_timestamp,expires_at,source_kind")
          .eq("owner_id", ownerId).order("observed_at", { ascending: false }).limit(30),
        client.from("odibet_notifications")
          .select("id,event_id,channel,delivery_status,title,body,attempt_count,last_error_code,created_at,delivered_at")
          .eq("owner_id", ownerId).order("created_at", { ascending: false }).limit(30),
        client.from("odibet_credit_verifications")
          .select("id,event_id,verification_status,value_type,amount,currency,observed_at,expires_at")
          .eq("owner_id", ownerId).order("observed_at", { ascending: false }).limit(30),
        client.from("odibet_monitoring_errors")
          .select("id,error_code,error_category,occurred_at,recovered_at")
          .eq("owner_id", ownerId).order("occurred_at", { ascending: false }).limit(10),
      ]);
      if (!active) return;
      const errorsFound = [workerResult.error, configurationResult.error, eventResult.error, notificationResult.error, creditResult.error, errorResult.error].filter(Boolean);
      const missingSchema = errorsFound.some((error) => errorKind(error) === "schema_missing");
      if (missingSchema) {
        setPanelState("schema_missing");
        setWorker(null); setConfiguration(null); setEvents([]); setNotifications([]); setCredits([]); setErrors([]);
        return;
      }
      if (errorsFound.length) {
        setPanelState("unavailable");
        return;
      }
      setWorker(workerResult.data as Row | null);
      setConfiguration(configurationResult.data as Row | null);
      setEvents((eventResult.data || []) as Row[]);
      setNotifications((notificationResult.data || []) as Row[]);
      setCredits((creditResult.data || []) as Row[]);
      setErrors((errorResult.data || []) as Row[]);
      setPanelState("ready");
      setLastRefresh(new Date().toISOString());
    };

    const init = async () => {
      try {
        const { data, error } = await client.auth.getUser();
        if (!active) return;
        if (error || !data.user) {
          setPanelState("signed_out");
          setRealtime("not authenticated");
          return;
        }
        ownerId = data.user.id;
        await refresh();
        if (!active) return;
        channel = client.channel(`odibet-monitor-${ownerId}`)
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_monitor_configurations", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_promotion_events", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_notifications", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_credit_verifications", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_worker_status", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_monitoring_errors", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .on("postgres_changes", { event: "*", schema: "public", table: "odibet_promotion_state_changes", filter: `owner_id=eq.${ownerId}` }, () => void refresh())
          .subscribe((status) => { if (active) setRealtime(status.toLowerCase()); });
        refreshTimer = setInterval(() => void refresh(), 30_000);
        setNow(Date.now());
        clockTimer = setInterval(() => setNow(Date.now()), 1_000);
      } catch {
        if (active) setPanelState("unavailable");
      }
    };
    void init();
    return () => {
      active = false;
      if (refreshTimer) clearInterval(refreshTimer);
      if (clockTimer) clearInterval(clockTimer);
      if (channel) void client.removeChannel(channel);
    };
  }, []);

  const rainEvents = useMemo(() => events.filter((event) => event.promotion_type === "rain"), [events]);
  const freeBetEvents = useMemo(() => events.filter((event) => event.promotion_type === "free_bet"), [events]);
  const confirmedCredits = useMemo(() => credits.filter((credit) =>
    credit.verification_status === "credit_confirmed_available" || credit.verification_status === "credit_confirmed_expired"
  ), [credits]);
  const uptimeSeconds = (() => {
    const started = typeof worker?.worker_started_at === "string" ? new Date(worker.worker_started_at).getTime() : NaN;
    return worker?.worker_process_alive === true && Number.isFinite(started)
      ? Math.max(0, Math.floor((now - started) / 1000)) : null;
  })();
  const workerState = text(worker?.worker_state, "not configured");
  const authState = text(worker?.auth_state, "unknown");

  return (
    <div className="grid gap-4 lg:grid-cols-2" data-testid="odibet-monitor-panel">
      <section className="card lg:col-span-2 border border-slate-700">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-semibold text-lg">OdiBet Aviator monitoring</h2>
            <p className="text-sm text-slate-300 mt-1">Read-only observation. Announcement detection, manual claim confirmation, and account-credit verification are separate records.</p>
            <p className="text-xs text-slate-400 mt-2">Data refreshes from owner-scoped Supabase Realtime with a 30-second fallback poll. Cash balance is never read.</p>
          </div>
          <div className="flex flex-wrap gap-2"><Status value={panelState} /><Status value={`realtime_${realtime.replaceAll(" ", "_")}`} /></div>
        </div>
        {panelState === "schema_missing" && <p role="status" className="mt-3 text-sm text-amber-200">OdiBet database migrations are not applied to this project yet. No live feed is available.</p>}
        {panelState === "signed_out" && <p role="status" className="mt-3 text-sm text-amber-200">Sign in to the existing dashboard to view owner-scoped monitoring records.</p>}
        {panelState === "unavailable" && <p role="status" className="mt-3 text-sm text-amber-200">OdiBet data is currently unavailable. The panel will retry automatically.</p>}
        {panelState === "ready" && !worker && <p className="mt-3 text-sm text-slate-300">No worker status record exists. Monitoring is not configured.</p>}
      </section>

      <Card title="Monitoring overview">
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div><dt className="text-slate-400">Worker</dt><dd><Status value={workerState} /></dd></div>
          <div><dt className="text-slate-400">Authentication</dt><dd><Status value={authState} /></dd></div>
          <div><dt className="text-slate-400">Browser connection</dt><dd><Status value={text(worker?.browser_state, "unknown")} /></dd></div>
          <div><dt className="text-slate-400">Last heartbeat</dt><dd>{when(worker?.last_heartbeat)}</dd></div>
          <div><dt className="text-slate-400">Last successful observation</dt><dd>{when(worker?.last_successful_observation_at)}</dd></div>
          <div><dt className="text-slate-400">Uptime (current worker process)</dt><dd>{uptimeSeconds === null ? "Unavailable" : `${Math.floor(uptimeSeconds / 3600)}h ${Math.floor((uptimeSeconds % 3600) / 60)}m`}</dd></div>
          <div><dt className="text-slate-400">Reconnections</dt><dd>{typeof worker?.reconnect_count === "number" ? worker.reconnect_count : 0}</dd></div>
          <div><dt className="text-slate-400">Last refresh</dt><dd>{when(lastRefresh)}</dd></div>
        </dl>
        {typeof worker?.last_error_code === "string" && <p className="text-xs text-amber-200 mt-3">Last safe error code: {text(worker.last_error_code)}</p>}
      </Card>

      <Card title="Worker setup gates">
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
          <div><dt className="text-slate-400">Configuration record</dt><dd>{configuration ? "Present" : "Missing · defaults closed"}</dd></div>
          <div><dt className="text-slate-400">Monitor enabled flag</dt><dd><Status value={configuration?.monitor_enabled === true ? "enabled" : "disabled"} /></dd></div>
          <div><dt className="text-slate-400">Observation authorization flag</dt><dd><Status value={configuration?.observation_authorized === true ? "enabled" : "disabled"} /></dd></div>
          <div><dt className="text-slate-400">Cloud-session authorization flag</dt><dd><Status value={configuration?.cloud_session_authorized === true ? "enabled" : "disabled"} /></dd></div>
          <div><dt className="text-slate-400">Notification channels</dt><dd>{Array.isArray(configuration?.notification_channels) ? configuration.notification_channels.join(", ") || "None" : "dashboard (default)"}</dd></div>
        </dl>
        <p className="mt-3 text-xs text-amber-200">These are stored application flags, not independent proof of OdiBet permission. This dashboard cannot enable monitoring. Keep the worker stopped until owner/platform authorization and an approved session are confirmed.</p>
      </Card>

      <Card title="Rain announcements">
        {rainEvents.length ? <ul className="divide-y divide-slate-700">{rainEvents.slice(0, 10).map((event) => <li key={String(event.id)} className="py-2">
          <div className="flex flex-wrap justify-between gap-2"><strong className="text-sm">Rain · {text(event.promotion_status)}</strong><span className="text-xs text-slate-400">{when(event.observed_at)}</span></div>
          <p className="text-sm text-slate-200 mt-1">{text(event.display_text, "No promotion text retained")}</p>
          <p className="text-xs text-slate-400">Source: {text(event.source_kind)} · confidence: {text(event.confidence)}{text(event.amount_display, "") ? ` · visible amount: ${text(event.amount_display)}` : ""}</p>
        </li>)}</ul> : <Empty>No Rain announcements observed.</Empty>}
      </Card>

      <Card title="Free Bet announcements">
        {freeBetEvents.length ? <ul className="divide-y divide-slate-700">{freeBetEvents.slice(0, 10).map((event) => <li key={String(event.id)} className="py-2">
          <div className="flex flex-wrap justify-between gap-2"><strong className="text-sm">Free Bet · {text(event.promotion_status)}</strong><span className="text-xs text-slate-400">{when(event.observed_at)}</span></div>
          <p className="text-sm text-slate-200 mt-1">{text(event.display_text, "No promotion text retained")}</p>
          <p className="text-xs text-slate-400">Announcement only; this does not prove a Free Bet was awarded. {text(event.amount_display, "") ? `Visible amount: ${text(event.amount_display)}` : ""}</p>
        </li>)}</ul> : <Empty>No Free Bet announcements observed.</Empty>}
      </Card>

      <Card title="Notification history">
        {notifications.length ? <ul className="divide-y divide-slate-700">{notifications.slice(0, 10).map((notification) => <li key={String(notification.id)} className="py-2">
          <div className="flex flex-wrap justify-between gap-2"><strong className="text-sm">{text(notification.title)}</strong><Status value={text(notification.delivery_status)} /></div>
          <p className="text-xs text-slate-400">{text(notification.channel)} · {when(notification.created_at)} · attempts {typeof notification.attempt_count === "number" ? notification.attempt_count : 0}</p>
          {typeof notification.delivered_at === "string" && <p className="text-xs text-emerald-300">Provider accepted at {when(notification.delivered_at)}</p>}
          {typeof notification.last_error_code === "string" && <p className="text-xs text-amber-200">{text(notification.last_error_code)}</p>}
        </li>)}</ul> : <Empty>No notifications recorded.</Empty>}
      </Card>

      <Card title="Verified promotional credits">
        {confirmedCredits.length ? <ul className="divide-y divide-slate-700">{confirmedCredits.slice(0, 10).map((credit) => <li key={String(credit.id)} className="py-2">
          <div className="flex flex-wrap justify-between gap-2"><strong className="text-sm">Free Bet credit · {text(credit.verification_status)}</strong><span className="text-xs text-slate-400">{when(credit.observed_at)}</span></div>
          <p className="text-sm">{text(credit.amount)} {text(credit.currency, "unit not supplied")}</p>
          <p className="text-xs text-slate-400">Account-ledger evidence only · expires {when(credit.expires_at)}</p>
        </li>)}</ul> : <Empty>No account credits have been verified. Announcements are not credit evidence.</Empty>}
      </Card>

      <Card title="System health and recent errors" className="lg:col-span-2">
        <p className="text-sm text-slate-300">Supabase data queries: {panelState === "ready" ? "available" : panelState.replaceAll("_", " ")}. Realtime: {realtime}. Cash balance is not read.</p>
        {errors.length ? <ul className="mt-2 divide-y divide-slate-700">{errors.map((item) => <li key={String(item.id)} className="py-2 text-sm">{text(item.error_category)} · {text(item.error_code)} · {when(item.occurred_at)}{item.recovered_at ? ` · recovered ${when(item.recovered_at)}` : " · not marked recovered"}</li>)}</ul> : <Empty>No monitoring errors recorded.</Empty>}
      </Card>
    </div>
  );
}
