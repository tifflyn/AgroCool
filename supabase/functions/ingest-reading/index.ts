import "jsr:@supabase/functions-js/edge-runtime.d.ts";

function timingSafeEqualStr(a: string, b: string): boolean {
  const enc = new TextEncoder();
  const ab = enc.encode(a);
  const bb = enc.encode(b);
  if (ab.length !== bb.length) return false;
  let diff = 0;
  for (let i = 0; i < ab.length; i++) {
    diff |= ab[i] ^ bb[i];
  }
  return diff === 0;
}

function jsonResp(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

Deno.serve(async (req: Request) => {
  if (req.method !== "POST") {
    return jsonResp({ error: "Method not allowed. Use POST." }, 405);
  }

  const expectedToken = Deno.env.get("ESP32_INGEST_TOKEN");
  if (!expectedToken) {
    return jsonResp(
      { error: "ESP32_INGEST_TOKEN secret is not configured in Supabase Edge Function secrets yet." },
      503,
    );
  }

  const providedToken = req.headers.get("x-device-token") ?? "";
  if (!providedToken || !timingSafeEqualStr(providedToken, expectedToken)) {
    return jsonResp({ error: "Unauthorized device token." }, 401);
  }

  let payload: Record<string, unknown>;
  try {
    payload = await req.json();
  } catch {
    return jsonResp({ error: "Invalid JSON body." }, 400);
  }

  const batch_id = typeof payload.batch_id === "string" ? payload.batch_id.trim() : "";
  const crate_id = typeof payload.crate_id === "string" && payload.crate_id.trim()
    ? payload.crate_id.trim()
    : "crate-01";
  const temp = Number(payload.temp);
  const rh = Number(payload.rh);
  const gas = Number(payload.gas);
  const thermal_hours = payload.thermal_hours === undefined ? 0 : Number(payload.thermal_hours);
  const remaining_hours =
    payload.remaining_hours === undefined || payload.remaining_hours === null
      ? null
      : Number(payload.remaining_hours);

  if (!batch_id) return jsonResp({ error: "batch_id is required." }, 400);
  if (!Number.isFinite(temp)) return jsonResp({ error: "temp must be a finite number." }, 400);
  if (!Number.isFinite(rh) || rh < 0 || rh > 100) {
    return jsonResp({ error: "rh must be between 0 and 100." }, 400);
  }
  if (!Number.isFinite(gas) || gas < 0) {
    return jsonResp({ error: "gas must be >= 0." }, 400);
  }
  if (!Number.isFinite(thermal_hours) || thermal_hours < 0) {
    return jsonResp({ error: "thermal_hours must be >= 0." }, 400);
  }
  if (remaining_hours !== null && (!Number.isFinite(remaining_hours) || remaining_hours < 0)) {
    return jsonResp({ error: "remaining_hours must be >= 0 or null." }, 400);
  }

  const supabaseUrl = Deno.env.get("SUPABASE_URL")!;
  const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;

  const res = await fetch(`${supabaseUrl}/rest/v1/readings`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "apikey": serviceKey,
      "Authorization": `Bearer ${serviceKey}`,
      "Prefer": "return=representation",
    },
    body: JSON.stringify({
      crate_id,
      batch_id,
      temp,
      rh,
      gas,
      thermal_hours,
      remaining_hours,
    }),
  });

  if (!res.ok) {
    const errText = await res.text();
    return jsonResp({ error: "Database insert failed.", detail: errText }, 500);
  }

  const inserted = await res.json();
  return jsonResp({ ok: true, reading: inserted[0] ?? null }, 201);
});
