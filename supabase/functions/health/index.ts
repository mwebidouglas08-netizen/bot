import { createClient } from "https://esm.sh/@supabase/supabase-js@2.120.0";

Deno.serve(async (request) => {
  if (request.method !== "GET") return Response.json({ status: "method_not_allowed" }, { status: 405, headers: { "Cache-Control": "no-store" } });
  const url = Deno.env.get("SUPABASE_URL");
  const serviceRole = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!url || !serviceRole) return Response.json({ status: "unavailable" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  const supabase = createClient(url, serviceRole, { auth: { persistSession: false } });
  const { error } = await supabase.from("rounds").select("id", { head: true, count: "exact" }).limit(1);
  if (error) return Response.json({ status: "degraded", database: "unavailable" }, { status: 503, headers: { "Cache-Control": "no-store" } });
  return Response.json({ status: "ok", database: "ok", real_money_execution: "disabled" }, { headers: { "Cache-Control": "no-store" } });
});
