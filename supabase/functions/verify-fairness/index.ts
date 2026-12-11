import { createClient } from "https://esm.sh/@supabase/supabase-js@2.49.1";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" } });
Deno.serve(async (request) => {
  if (request.method !== "POST") return json({ error: "method_not_allowed" }, 405);
  const authorization = request.headers.get("Authorization");
  if (!authorization?.startsWith("Bearer ")) return json({ error: "unauthorized" }, 401);
  const url = Deno.env.get("SUPABASE_URL");
  const anon = Deno.env.get("SUPABASE_ANON_KEY");
  const serviceRole = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !anon || !serviceRole) return json({ error: "service_unavailable" }, 503);
  const userClient = createClient(url, anon, { global: { headers: { Authorization: authorization } }, auth: { persistSession: false } });
  const { data: { user }, error: authError } = await userClient.auth.getUser();
  if (authError || !user) return json({ error: "unauthorized" }, 401);
  let payload: Record<string, unknown>;
  try { payload = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
  const { round_id, server_seed, server_seed_hash } = payload;
  if (typeof round_id !== "string" || round_id.length > 128 || typeof server_seed !== "string" || typeof server_seed_hash !== "string") {
    return json({ error: "invalid_input", detail: "round_id, server_seed and server_seed_hash are required strings" }, 400);
  }
  // This performs only the independently reproducible SHA-256 commitment check.
  // Bundle evidence does not establish Aviator's seed preimage or crash formula.
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(server_seed));
  const calculated = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  const commitmentMatches = calculated === server_seed_hash.trim().toLowerCase();
  const verificationStatus = commitmentMatches ? "INSUFFICIENT_DATA" : "FAILED";
  const details = { commitment_matches: commitmentMatches, note: "Commitment hash checked. Crash result remains unverified because the exact Aviator preimage/extraction algorithm is not independently established." };
  const trusted = createClient(url, serviceRole, { auth: { persistSession: false } });
  const { data: round } = await trusted.from("rounds").select("id").eq("external_round_id", round_id).maybeSingle();
  const { error: insertError } = await trusted.from("fairness_records").insert({
    round_id: round?.id ?? null,
    server_seed, server_seed_hash, hash_algorithm: "SHA-256 commitment only",
    verification_status: verificationStatus, verification_details: details,
    client_seeds: Array.isArray(payload.client_seeds) ? payload.client_seeds : [],
    recorded_multiplier: typeof payload.recorded_multiplier === "number" ? payload.recorded_multiplier : null,
  });
  if (insertError) return json({ error: "record_failed", detail: "Fairness record was not persisted" }, 503);
  await trusted.from("audit_logs").insert({ user_id: user.id, action: "fairness_verification_requested", resource_type: "round", resource_id: round_id, metadata: { verification_status: verificationStatus } });
  return json({ round_id, verification_status: verificationStatus, calculated_hash: calculated, details });
});
