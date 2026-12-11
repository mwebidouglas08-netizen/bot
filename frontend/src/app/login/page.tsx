"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { createClient } from "@/lib/supabase/client";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"login" | "signup" | "reset" | "recovery">(() => typeof window !== "undefined" && new URLSearchParams(window.location.search).get("mode") === "recovery" ? "recovery" : "login");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setMessage("");
    try {
      const supabase = createClient();
      if (mode === "login") {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
        router.replace("/"); router.refresh();
      } else if (mode === "recovery") {
        const { error } = await supabase.auth.updateUser({ password });
        if (error) throw error;
        setMessage("Password updated. You can now sign in with the new password."); setMode("login");
      } else if (mode === "signup") {
        const { error } = await supabase.auth.signUp({ email, password, options: { emailRedirectTo: `${location.origin}/auth/callback` } });
        if (error) throw error;
        setMessage("Registration submitted. Check your email if confirmation is enabled.");
      } else {
        const { error } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${location.origin}/auth/callback` });
        if (error) throw error;
        setMessage("If the address is registered, password reset instructions will be sent.");
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : "Authentication failed."); }
    finally { setBusy(false); }
  }
  return <main className="min-h-screen grid place-items-center bg-slate-950 text-slate-100 p-4"><form onSubmit={submit} className="w-full max-w-md rounded-xl border border-slate-800 bg-slate-900 p-6 space-y-4">
    <h1 className="text-xl font-semibold">Aviator Analysis Platform</h1><p className="text-sm text-slate-400">Supabase Auth</p>
    {mode !== "recovery" && <label className="block text-sm">Email<input required type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} className="mt-1 w-full rounded bg-slate-800 p-2" /></label>}
    {mode !== "reset" && <label className="block text-sm">{mode === "recovery" ? "New password" : "Password"}<input required minLength={8} type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={e=>setPassword(e.target.value)} className="mt-1 w-full rounded bg-slate-800 p-2" /></label>}
    <button disabled={busy} className="w-full rounded bg-emerald-600 p-2 font-medium disabled:opacity-50">{busy ? "Please wait…" : mode === "login" ? "Sign in" : mode === "signup" ? "Create account" : mode === "recovery" ? "Update password" : "Send reset link"}</button>
    {mode !== "recovery" && <div className="flex flex-wrap gap-3 text-sm text-sky-300"><button type="button" onClick={()=>setMode("login")}>Sign in</button><button type="button" onClick={()=>setMode("signup")}>Register</button><button type="button" onClick={()=>setMode("reset")}>Reset password</button></div>}
    {message && <p role="status" className="text-sm text-amber-300">{message}</p>}
  </form></main>;
}
