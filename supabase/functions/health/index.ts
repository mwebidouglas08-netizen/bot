Deno.serve(() => Response.json({ status: "ok", service: "aviator-edge-health", real_money_execution: "disabled" }, { headers: { "Cache-Control": "no-store" } }));
