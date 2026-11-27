export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const cors = {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });

    if (url.pathname.startsWith("/api/status/")) {
      const lid = url.pathname.split("/").pop();
      const index = await fetchIndex(env);
      const entry = index[lid];
      if (!entry) return Response.json({ status: "not_found" }, { headers: cors });
      return Response.json({ status: "ready", data: entry }, { headers: cors });
    }

    if (url.pathname.startsWith("/api/report/")) {
      const ident = url.pathname.split("/").pop();
      const r = await fetch(
        `https://raw.githubusercontent.com/${env.GITHUB_REPO}/main/data/analyzed/${ident}/result.json`
      );
      if (!r.ok) return Response.json({ error: "not found" }, { status: 404, headers: cors });
      return Response.json(await r.json(), { headers: cors });
    }

    if (url.pathname === "/api/analyze" && request.method === "POST") {
      const { url: targetUrl } = await request.json();
      if (!targetUrl) return Response.json({ error: "url required" }, { status: 400, headers: cors });
      const lid = await hashUrl(targetUrl);
      const index = await fetchIndex(env);
      if (index[lid]) {
        const age = (Date.now() - new Date(index[lid].analyzed_at).getTime()) / 86400000;
        if (age < 7) return Response.json({ status: "cached", data: index[lid] }, { headers: cors });
      }
      const locked = await env.KV.get(`lock:${lid}`);
      if (locked) return Response.json({ status: "processing" }, { headers: cors });
      await env.KV.put(`lock:${lid}`, "1", { expirationTtl: 900 });
      const r = await fetch(
        `https://api.github.com/repos/${env.GITHUB_REPO}/dispatches`,
        {
          method: "POST",
          headers: {
            "Authorization": `token ${env.GITHUB_TOKEN}`,
            "Accept": "application/vnd.github+json",
            "User-Agent": "namasha-osint",
          },
          body: JSON.stringify({
            event_type: "analyze",
            client_payload: { url: targetUrl, lid },
          }),
        }
      );
      if (!r.ok) {
        await env.KV.delete(`lock:${lid}`);
        return Response.json({ error: "github failed" }, { status: 500, headers: cors });
      }
      return Response.json({ status: "queued", lid }, { headers: cors });
    }

    return Response.json({ error: "not found" }, { status: 404, headers: cors });
  },
};

async function fetchIndex(env) {
  const r = await fetch(
    `https://raw.githubusercontent.com/${env.GITHUB_REPO}/main/data/index.json`
  );
  if (!r.ok) return {};
  return r.json();
}

async function hashUrl(url) {
  const normalized = url.split("?")[0].split("#")[0].replace(/\/$/, "").toLowerCase();
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(normalized));
  return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, "0")).join("").slice(0, 16);
}
