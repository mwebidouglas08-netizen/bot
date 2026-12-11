import { createClient } from "https://esm.sh/@supabase/supabase-js@2.120.0";

const configuredOrigins = (Deno.env.get("ALLOWED_ORIGINS") ?? "http://localhost:3000").split(",").map((item) => item.trim()).filter(Boolean);
function corsHeaders(request: Request): Record<string, string> {
  const origin = request.headers.get("Origin") ?? "";
  const allowed = configuredOrigins.includes(origin) ? origin : "";
  return {
    ...(allowed ? { "Access-Control-Allow-Origin": allowed, "Vary": "Origin" } : {}),
    "Access-Control-Allow-Headers": "authorization, apikey, content-type, x-client-info",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
  };
}
function json(request: Request, body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { ...corsHeaders(request), "Content-Type": "application/json", "Cache-Control": "no-store" } });
}
async function readBoundedJson(request: Request, limit = 32_768): Promise<Record<string, unknown>> {
  const reader = request.body?.getReader();
  if (!reader) throw new Error("empty body");
  const chunks: Uint8Array[] = [];
  let size = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > limit) { await reader.cancel(); throw new Error("request too large"); }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
  const parsed: unknown = JSON.parse(new TextDecoder().decode(bytes));
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("JSON object required");
  return parsed as Record<string, unknown>;
}

Deno.serve(async (request) => {
  if (request.method === "OPTIONS") return new Response("ok", { headers: corsHeaders(request) });
  if (request.method !== "POST") return json(request, { error: "method_not_allowed" }, 405);
  const authorization = request.headers.get("Authorization");
  if (!authorization?.startsWith("Bearer ")) return json(request, { error: "unauthorized" }, 401);
  const url = Deno.env.get("SUPABASE_URL");
  const anon = Deno.env.get("SUPABASE_ANON_KEY");
  const serviceRole = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !anon || !serviceRole) return json(request, { error: "service_unavailable" }, 503);
  const userClient = createClient(url, anon, { global: { headers: { Authorization: authorization } }, auth: { persistSession: false } });
  const { data: { user }, error: authError } = await userClient.auth.getUser();
  if (authError || !user) return json(request, { error: "unauthorized" }, 401);

  let payload: Record<string, unknown>;
  try { payload = await readBoundedJson(request); }
  catch (error) { return json(request, { error: "invalid_request", detail: error instanceof Error && error.message === "request too large" ? "Request body exceeds 32 KB" : "A valid JSON object is required" }, 400); }
  const roundId = typeof payload.round_id === "string" ? payload.round_id.trim() : "";
  const seed = typeof payload.server_seed === "string" ? payload.server_seed : "";
  const commitment = typeof payload.server_seed_hash === "string" ? payload.server_seed_hash.trim().toLowerCase() : "";
  const seeds = payload.client_seeds === undefined ? [] : payload.client_seeds;
  const recorded = payload.recorded_multiplier;
  if (!roundId || roundId.length > 128 || !seed || seed.length > 4096 || !/^[a-f0-9]{64}$/.test(commitment) ||
      !Array.isArray(seeds) || seeds.length > 20 || seeds.some((item) => typeof item !== "string" || !item.trim() || item.length > 256) ||
      (recorded !== undefined && recorded !== null && (typeof recorded !== "number" || !Number.isFinite(recorded) || recorded < 1 || recorded > 1_000_000_000))) {
    return json(request, { error: "invalid_input", detail: "Round ID, seed, SHA-256 commitment, client seeds or recorded multiplier failed validation" }, 400);
  }

  // This only checks SHA-256(server_seed) against the commitment. The bundle does not
  // establish the game preimage, extraction window, or crash formula; never imply that it does.
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(seed));
  const calculated = [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  const commitmentMatches = calculated === commitment;
  const verificationStatus = commitmentMatches ? "INSUFFICIENT_DATA" : "FAILED";
  const details = { commitment_matches: commitmentMatches, note: "SHA-256 commitment checked; the round outcome remains unverified because the exact Aviator preimage and multiplier formula are not independently established." };

  const trusted = createClient(url, serviceRole, { auth: { persistSession: false } });
  const { data: round, error: roundError } = await trusted.from("rounds").select("id").eq("external_round_id", roundId).maybeSingle();
  if (roundError) return json(request, { error: "lookup_failed" }, 503);
  const { error: insertError } = await trusted.from("fairness_records").insert({
    round_id: round?.id ?? null,
    server_seed: seed,
    server_seed_hash: commitment,
    client_seeds: seeds,
    hash_algorithm: "SHA-256 commitment only",
    verification_status: verificationStatus,
    verification_details: details,
    recorded_multiplier: typeof recorded === "number" ? recorded : null,
  });
  if (insertError) return json(request, { error: "record_failed" }, 503);
  const { error: auditError } = await trusted.from("audit_logs").insert({
    user_id: user.id,
    action: "fairness_verification_requested",
    resource_type: "round",
    resource_id: roundId,
    metadata: { verification_status: verificationStatus },
  });
  if (auditError) return json(request, { error: "audit_write_failed" }, 503);
  return json(request, { round_id: roundId, verification_status: verificationStatus, calculated_hash: calculated, details });
});
