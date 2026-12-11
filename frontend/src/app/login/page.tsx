"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { createClient } from "@/lib/supabase/client";

type AuthMode = "login" | "signup" | "reset" | "recovery";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<AuthMode>(() => typeof window !== "undefined" && new URLSearchParams(window.location.search).get("mode") === "recovery" ? "recovery" : "login");
  const [message, setMessage] = useState("");
  const [error, setError] = useState(() => typeof window !== "undefined" && new URLSearchParams(window.location.search).has("error") ? "The sign-in link could not be validated. Request a new link and try again." : "");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const supabase = createClient();
      if (mode === "login") {
        const { error: authError } = await supabase.auth.signInWithPassword({ email, password });
        if (authError) throw authError;
        const requested = new URLSearchParams(window.location.search).get("next") || "/";
        const destination = requested.startsWith("/") && !requested.startsWith("//") ? requested : "/";
        router.replace(destination);
        router.refresh();
      } else if (mode === "recovery") {
        const { error: authError } = await supabase.auth.updateUser({ password });
        if (authError) throw authError;
        setMessage("Password updated. You can now sign in with the new password.");
        setMode("login");
      } else if (mode === "signup") {
        const { error: authError } = await supabase.auth.signUp({ email, password, options: { emailRedirectTo: `${location.origin}/auth/callback` } });
        if (authError) throw authError;
        setMessage("Registration submitted. Check your email if confirmation is enabled.");
      } else {
        const { error: authError } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${location.origin}/auth/callback?mode=recovery` });
        if (authError) throw authError;
        setMessage("If the address is registered, password reset instructions will be sent.");
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Authentication could not be completed.");
    } finally {
      setBusy(false);
    }
  }

  const title = mode === "login" ? "Welcome back" : mode === "signup" ? "Create your account" : mode === "recovery" ? "Choose a new password" : "Reset your password";
  const submitLabel = mode === "login" ? "Sign in" : mode === "signup" ? "Create account" : mode === "recovery" ? "Update password" : "Send reset link";

  return (
    <main className="login-shell">
      <section className="login-aside" aria-label="Platform information">
        <Link className="login-brand" href="/">
          <span className="brand-mark" aria-hidden="true">A</span>
          <span><strong>Aviator</strong><small>ANALYSIS PLATFORM</small></span>
        </Link>
        <div className="login-aside-copy">
          <span className="eyebrow">HISTORICAL ANALYSIS · RESEARCH · SIMULATION</span>
          <h1>Clear evidence.<br/><em>Honest analysis.</em></h1>
          <p>Review recorded rounds, inspect available fairness evidence, and run reproducible historical simulations.</p>
        </div>
        <p className="login-disclaimer">Past outcomes do not predict future results. No real-money execution.</p>
      </section>

      <section className="login-main">
        <form onSubmit={submit} className="login-card">
          <span className="eyebrow">SECURE ACCOUNT ACCESS</span>
          <h2>{title}</h2>
          <p className="login-intro">{mode === "login" ? "Sign in with your platform account." : mode === "signup" ? "Create an account to access protected features." : mode === "reset" ? "We will send a recovery link if the account exists." : "Set a new password for your account."}</p>

          {mode !== "recovery" && <label className="login-field">Email address<input required type="email" autoComplete="email" value={email} onChange={(event)=>setEmail(event.target.value)} /></label>}
          {mode !== "reset" && <label className="login-field">{mode === "recovery" ? "New password" : "Password"}<input required minLength={8} type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(event)=>setPassword(event.target.value)} /></label>}

          {error && <p className="login-message login-error" role="alert">{error}</p>}
          {message && <p className="login-message login-success" role="status">{message}</p>}
          <button className="login-submit" disabled={busy} type="submit">{busy ? "Please wait…" : submitLabel}</button>

          {mode !== "recovery" && <div className="login-links">
            <button type="button" onClick={()=>{setMode("login");setError("");setMessage("");}}>Sign in</button>
            <button type="button" onClick={()=>{setMode("signup");setError("");setMessage("");}}>Register</button>
            <button type="button" onClick={()=>{setMode("reset");setError("");setMessage("");}}>Forgot password?</button>
          </div>}
          <div className="login-footnote">Fairness outcome checks remain limited to the evidence available for each round.</div>
        </form>
      </section>
    </main>
  );
}
