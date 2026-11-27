const API = "REPLACE_WITH_WORKER_URL";

const form = document.getElementById("form");
const btn = document.getElementById("btn");
const status = document.getElementById("status");
const result = document.getElementById("result");

function setStatus(msg, type = "info") {
  status.textContent = msg;
  status.className = type;
}

function escapeHtml(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

function renderResult(data) {
  result.innerHTML = "";
  if (data.conversation_summary) {
    const div = document.createElement("div");
    div.className = "summary";
    div.innerHTML = `<strong>خلاصه:</strong><br>${escapeHtml(data.conversation_summary)}`;
    result.appendChild(div);
  }
  for (const u of data.users || []) {
    const card = document.createElement("div");
    card.className = "user-card";
    const name = (u.names && u.names[0]) || u.author || "?";
    let html = `<h3>${escapeHtml(name)}</h3>`;
    const fields = [
      ["names", "نام"], ["age", "سن"], ["city", "شهر"],
      ["education", "تحصیلات"], ["field", "رشته"], ["job", "شغل"],
      ["marital", "تاهل"], ["health", "سلامتی"],
      ["friends", "دوستان"], ["topics", "موضوعات"],
    ];
    for (const [key, label] of fields) {
      const v = u[key];
      if (!v) continue;
      const val = Array.isArray(v) ? v.join(", ") : v;
      html += `<div class="field"><span class="label">${label}:</span>${escapeHtml(String(val))}</div>`;
    }
    if (u.family_relations && u.family_relations.length) {
      html += `<div class="field"><span class="label">خانواده:</span>`;
      html += u.family_relations.map(r =>
        `${escapeHtml(r.relation)}: ${escapeHtml(r.name)}`).join(" | ");
      html += `</div>`;
    }
    if (u.evidence) {
      html += `<div style="margin-top:12px"><strong>شاهدها:</strong>`;
      for (const [k, v] of Object.entries(u.evidence).slice(0, 3)) {
        html += `<div class="evidence">${escapeHtml(k)}: «${escapeHtml(String(v))}»</div>`;
      }
      html += `</div>`;
    }
    card.innerHTML = html;
    result.appendChild(card);
  }
}

async function poll(lid) {
  for (let i = 0; i < 60; i++) {
    await new Promise(r => setTimeout(r, 5000));
    try {
      const r = await fetch(`${API}/api/status/${lid}`);
      const data = await r.json();
      if (data.status === "ready") {
        setStatus("آماده شد!", "success");
        const report = await fetch(`${API}/api/report/${data.data.ident}`);
        renderResult(await report.json());
        return;
      }
    } catch (e) { console.error(e); }
  }
  setStatus("خیلی طول کشید. بعداً دوباره چک کن.", "error");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  status.className = "";
  result.innerHTML = "";
  btn.disabled = true;
  setStatus("در حال ارسال...");
  try {
    const r = await fetch(`${API}/api/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: document.getElementById("url").value }),
    });
    const data = await r.json();
    if (data.status === "cached") {
      setStatus("از کش", "success");
      const report = await fetch(`${API}/api/report/${data.data.ident}`);
      renderResult(await report.json());
    } else if (data.status === "processing") {
      setStatus("در حال تحلیل...", "info");
      await poll(data.lid || "");
    } else if (data.status === "queued") {
      setStatus("در صف...", "info");
      await poll(data.lid);
    } else {
      setStatus(data.error || "خطا", "error");
    }
  } catch (e) {
    setStatus(e.message, "error");
  } finally {
    btn.disabled = false;
  }
});
