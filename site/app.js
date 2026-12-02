/* Account Health Radar: static demo. Everything shown comes from saved runs in data/*.json. */
(function () {
  "use strict";

  const D = {};
  const app = document.getElementById("app");
  const tip = document.getElementById("tip");

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const pln = v => (v == null ? "–" : `${Math.round(v).toLocaleString("en-US").replace(/,/g, " ")} PLN`);
  const num = v => (v == null ? "–" : Math.round(v).toLocaleString("en-US").replace(/,/g, " "));
  const pct = (v, d = 0) => (v == null ? "–" : `${(100 * v).toFixed(d)}%`);
  const fmtDate = s => { if (!s) return "–"; const d = new Date(s + "T00:00:00Z"); return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); };
  const shortDate = s => { const d = new Date(s + "T00:00:00Z"); return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }); };

  async function load(name) {
    if (!D[name]) {
      const r = await fetch(`data/${name}.json`);
      if (!r.ok) throw new Error(`data/${name}.json: ${r.status}`);
      D[name] = await r.json();
    }
    return D[name];
  }

  const STORY = {
    payroll_errors: "Payroll errors two months in a row lost the client's trust",
    contact_change: "The HR lead left; the new person brought their own tool",
    downsizing: "The company closed a site and cut staff",
    price: "The price at renewal, and an offer from another provider",
    low_adoption: "Bought, but never really started using it",
    support: "Slow support: tickets waited for days, escalations",
    outsourcing: "Payroll moved to an accounting office",
    silent: "Left without warning signs (budget decision, new owner)",
  };
  const EPISODE = {
    one_off_error: "one month with payroll corrections", contact_handover: "a new HR lead, with a hand-over",
    price_question: "a question about price", support_spike: "a few slow tickets", late_payment: "a late payment",
    downsize_stay: "fewer employees", competitor_stay: "an offer from another provider",
  };

  /* ---------- small UI parts ---------- */

  const ICON = {
    risk: `<svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><path d="M6 1 11 10.5H1z" fill="currentColor"/></svg>`,
    watch: `<svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><rect x="1.5" y="1.5" width="9" height="9" rx="1.5" fill="currentColor"/></svg>`,
    good: `<svg width="11" height="11" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4.8" fill="currentColor"/></svg>`,
  };
  const bandCls = b => (b === "At-risk" ? "risk" : b === "Neutral" ? "watch" : "good");
  const band = b => `<span class="band ${bandCls(b)}">${ICON[bandCls(b)]}${esc(b)}</span>`;
  const delta = (now, was) => {
    if (was == null) return "";
    const d = now - was;
    if (Math.abs(d) < 1) return `<span class="delta faint">±0</span>`;
    return `<span class="delta ${d < 0 ? "down" : "up"}" title="change in 4 weeks">${d < 0 ? "▼" : "▲"} ${Math.abs(d).toFixed(0)}</span>`;
  };
  const srcChip = id => `<button class="chip src" data-src="${esc(id)}" title="Show in the timeline">${esc(id)}</button>`;

  function showTip(html, e) {
    tip.innerHTML = html;
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX + 14, y = e.clientY + 14;
    if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
    if (y + h > window.innerHeight - 8) y = e.clientY - h - 14;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }
  const hideTip = () => { tip.hidden = true; };

  /* ---------- charts (inline SVG) ---------- */

  // Weekly health line with the band zones. opts: {bands, marks:[{date,label,cls}], height}
  function healthChart(points, opts) {
    const W = 720, H = opts.height || 220, L = 34, R = 12, T = 14, B = 26;
    if (!points.length) return `<p class="muted small">No scores yet.</p>`;
    const t0 = Date.parse(points[0][0]), t1 = Date.parse(points[points.length - 1][0]);
    const span = Math.max(t1 - t0, 1);
    const x = d => L + (W - L - R) * (Date.parse(d) - t0) / span;
    const y = v => T + (H - T - B) * (1 - v / 100);
    const b = opts.bands;
    let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opts.label || "Health score over time")}">`;
    s += `<rect class="zone-risk" x="${L}" y="${y(b.at_risk_below)}" width="${W - L - R}" height="${y(0) - y(b.at_risk_below)}"/>`;
    s += `<rect class="zone-watch" x="${L}" y="${y(b.healthy_from)}" width="${W - L - R}" height="${y(b.at_risk_below) - y(b.healthy_from)}"/>`;
    s += `<g class="grid">`;
    for (const v of [0, 25, 50, 75, 100]) s += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    s += `</g>`;
    // month ticks
    const seen = new Set();
    for (const p of points) {
      const m = p[0].slice(0, 7);
      if (!seen.has(m) && p[0].slice(8) <= "07") {
        seen.add(m);
        if (seen.size % (points.length > 40 ? 3 : 1) === 0 || points.length <= 40) {
          const d = new Date(p[0] + "T00:00:00Z");
          s += `<text x="${x(p[0])}" y="${H - 8}" text-anchor="middle">${d.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" })}${d.getUTCMonth() === 0 ? " " + d.getUTCFullYear() : ""}</text>`;
        }
      }
    }
    for (const m of opts.marks || []) {
      if (!m.date) continue;
      const mx = Math.min(Math.max(x(m.date), L), W - R);
      s += `<line class="${m.cls}" x1="${mx}" x2="${mx}" y1="${T}" y2="${H - B}"/>`;
      s += `<text class="lbl" x="${mx + (m.anchor === "end" ? -4 : 4)}" y="${T + 10 + (m.row || 0) * 13}" text-anchor="${m.anchor || "start"}">${esc(m.label)}</text>`;
    }
    s += `<path class="line" d="${points.map((p, i) => `${i ? "L" : "M"}${x(p[0]).toFixed(1)},${y(p[1]).toFixed(1)}`).join("")}"/>`;
    s += `<line class="cross" x1="0" x2="0" y1="${T}" y2="${H - B}" visibility="hidden"/><circle class="dot" r="4" visibility="hidden"/>`;
    s += `<rect class="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}"/>`;
    s += `</svg>`;
    return `<div class="hchart" data-points='${esc(JSON.stringify(points))}' data-l="${L}" data-r="${R}" data-w="${W}" data-t="${T}" data-b="${B}" data-h="${H}">${s}</div>`;
  }

  function wireHealthCharts(root, bands) {
    root.querySelectorAll(".hchart").forEach(el => {
      const pts = JSON.parse(el.dataset.points);
      const svg = el.querySelector("svg");
      const L = +el.dataset.l, R = +el.dataset.r, W = +el.dataset.w, T = +el.dataset.t, B = +el.dataset.b, H = +el.dataset.h;
      const t0 = Date.parse(pts[0][0]), t1 = Date.parse(pts[pts.length - 1][0]);
      const cross = svg.querySelector(".cross"), dot = svg.querySelector(".dot");
      const hit = svg.querySelector(".hit");
      hit.addEventListener("mousemove", e => {
        const r = svg.getBoundingClientRect();
        const px = (e.clientX - r.left) * W / r.width;
        const t = t0 + (px - L) / (W - L - R) * (t1 - t0);
        let best = pts[0];
        for (const p of pts) if (Math.abs(Date.parse(p[0]) - t) < Math.abs(Date.parse(best[0]) - t)) best = p;
        const bx = L + (W - L - R) * (Date.parse(best[0]) - t0) / Math.max(t1 - t0, 1);
        const by = T + (H - T - B) * (1 - best[1] / 100);
        cross.setAttribute("x1", bx); cross.setAttribute("x2", bx); cross.setAttribute("visibility", "visible");
        dot.setAttribute("cx", bx); dot.setAttribute("cy", by); dot.setAttribute("visibility", "visible");
        const b = best[1] < bands.at_risk_below ? "At-risk" : best[1] >= bands.healthy_from ? "Healthy" : "Neutral";
        showTip(`<b>${fmtDate(best[0])}</b><br>Health ${best[1].toFixed(1)} · ${b}`, e);
      });
      hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden"); hideTip(); });
    });
  }

  // Small weekly series (one measure, one axis)
  function miniChart(rows, idx, label, unit) {
    const W = 340, H = 120, L = 30, R = 8, T = 10, B = 20;
    if (!rows.length) return "";
    const vals = rows.map(r => r[idx]);
    const max = Math.max(...vals, 1) * 1.1;
    const x = i => L + (W - L - R) * i / Math.max(rows.length - 1, 1);
    const y = v => T + (H - T - B) * (1 - v / max);
    let s = `<svg class="chart mini" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">`;
    s += `<g class="grid"><line x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/><line x1="${L}" x2="${W - R}" y1="${y(max / 1.1)}" y2="${y(max / 1.1)}"/>`;
    s += `<text x="${L - 4}" y="${y(0) + 4}" text-anchor="end">0</text><text x="${L - 4}" y="${y(max / 1.1) + 4}" text-anchor="end">${Math.round(max / 1.1)}</text></g>`;
    s += `<text x="${L}" y="${H - 5}">${shortDate(rows[0][0])}</text><text x="${W - R}" y="${H - 5}" text-anchor="end">${shortDate(rows[rows.length - 1][0])}</text>`;
    s += `<path class="line" d="${vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("")}"/>`;
    rows.forEach((r, i) => { s += `<rect class="hit mini-hit" x="${x(i) - (W - L - R) / rows.length / 2}" y="${T}" width="${(W - L - R) / rows.length}" height="${H - T - B}" data-tip="${esc(`<b>Week of ${fmtDate(r[0])}</b><br>${label}: ${r[idx]}${unit || ""}`)}"/>`; });
    s += `</svg>`;
    return `<div><div class="small muted">${esc(label)}</div>${s}</div>`;
  }

  function wireTips(root) {
    root.querySelectorAll("[data-tip]").forEach(el => {
      el.addEventListener("mousemove", e => showTip(el.dataset.tip, e));
      el.addEventListener("mouseleave", hideTip);
    });
  }

  function wireSources(root) {
    root.querySelectorAll(".chip.src").forEach(b => b.addEventListener("click", () => {
      const id = b.dataset.src;
      const li = root.querySelector(`.tl li[data-id="${CSS.escape(id)}"]`);
      if (li) {
        li.scrollIntoView({ behavior: "smooth", block: "center" });
        li.classList.remove("flash"); void li.offsetWidth; li.classList.add("flash");
      }
    }));
  }

  /* ---------- dashboard ---------- */

  const dashState = { band: "At-risk", segment: "all", q: "", shown: 60 };

  async function viewDashboard() {
    const d = await load("dashboard");
    const accs = d.accounts;
    const count = b => accs.filter(a => a.band === b).length;
    const arrRisk = accs.filter(a => a.band === "At-risk").reduce((s, a) => s + a.arr, 0);
    const arrAll = accs.reduce((s, a) => s + a.arr, 0);
    const ren = accs.filter(a => a.renewal_days != null && a.renewal_days > 30 && a.renewal_days <= 120 && a.band !== "Healthy");
    const newRisk = accs.filter(a => a.new).length;

    app.innerHTML = `
      <div class="head"><div>
        <h1>Account health, week of ${fmtDate(d.today)}</h1>
        <p class="sub">${esc(d.company)} is a fictional Polish online payroll and HR service with about 1,200 client companies. Every Monday the radar scores each client from product use, payroll runs, tickets, invoices, NPS and the topics of their messages, and explains every point it takes away. Click an account for the reasons, a pre-call brief and the suggested playbook.</p>
        <p class="walk-link"><a href="#/about">▶ Watch the walkthrough (under 2 min)</a></p>
      </div></div>
      <div class="grid kpis">
        <div class="card kpi"><div class="v">${num(accs.length)}</div><div class="l">active accounts scored</div><div class="n">${num(arrAll)} PLN yearly revenue</div></div>
        <div class="card kpi"><div class="v bad">${count("At-risk")}</div><div class="l">At-risk</div><div class="n">${newRisk} new this week · ${pln(arrRisk)}</div></div>
        <div class="card kpi"><div class="v" style="color:var(--watch)">${count("Neutral")}</div><div class="l">Neutral (watch list)</div><div class="n">health ${d.bands.at_risk_below}–${d.bands.healthy_from}</div></div>
        <div class="card kpi"><div class="v">${ren.length}</div><div class="l">renewals in 31-120 days, not Healthy</div><div class="n">${pln(ren.reduce((s, a) => s + a.arr, 0))}</div></div>
        <div class="card kpi"><div class="v">${d.alerts_this_week}</div><div class="l">alerts to account owners</div><div class="n">entered At-risk, or lost 25+ points in 4 weeks</div></div>
      </div>
      <div class="card">
        <div class="filters">
          <div class="seg" id="f-band">${["At-risk", "Neutral", "Healthy", "All"].map(b => `<button data-b="${b}" class="${dashState.band === b ? "on" : ""}">${b}</button>`).join("")}</div>
          <select id="f-seg" aria-label="Segment"><option value="all">All sizes</option><option value="small">Small (10–49)</option><option value="mid">Mid (50–249)</option><option value="large">Large (250+)</option></select>
          <input id="f-q" type="search" placeholder="Search account or reason" value="${esc(dashState.q)}" aria-label="Search">
          <span class="small faint" id="f-n"></span>
        </div>
        <div class="tbl-wrap"><table class="tbl" id="acc-tbl">
          <thead><tr><th>Account</th><th class="num">Health</th><th>Status</th><th>Why (biggest point losses)</th><th class="num">Renewal in</th><th class="num">ARR</th><th>Suggested playbook</th><th>Owner</th></tr></thead>
          <tbody></tbody></table></div>
        <div id="more-wrap"></div>
      </div>
      <p class="small faint" style="margin-top:12px">Health is 100 minus the points each risk signal takes away. Bands were set on 2025 data: At-risk is the lowest 7% of scores (about 10 accounts per CSM), Neutral the next 13%. ▲▼ = change in 4 weeks. Nothing here is sent to clients: alerts and briefs go to the account owner.</p>`;
    document.getElementById("f-seg").value = dashState.segment;
    const render = () => {
      const q = dashState.q.trim().toLowerCase();
      const rows = accs.filter(a => (dashState.band === "All" || a.band === dashState.band)
        && (dashState.segment === "all" || a.segment === dashState.segment)
        && (!q || a.name.toLowerCase().includes(q) || a.reasons.join(" ").toLowerCase().includes(q) || a.id.toLowerCase().includes(q)));
      document.getElementById("f-n").textContent = plural(rows.length, "account");
      const tb = document.querySelector("#acc-tbl tbody");
      tb.innerHTML = rows.slice(0, dashState.shown).map(a => `
        <tr class="${a.card ? "click" : ""} ${a.new ? "hl" : ""}" ${a.card ? `data-go="#/account/${a.id}"` : ""}>
          <td><div class="name">${esc(a.name)}${a.new ? ` <span class="chip topic">new</span>` : ""}</div><div class="sub">${esc(a.segment)} · ${esc(a.sector)}</div></td>
          <td class="num"><span class="health">${a.health.toFixed(0)}</span>${delta(a.health, a.was4)}</td>
          <td>${band(a.band)}</td>
          <td>${a.reasons.map(r => `<span class="chip">${esc(r)}</span>`).join("") || `<span class="faint small">no risk signals</span>`}</td>
          <td class="num">${a.renewal_days == null ? "–" : `${a.renewal_days} d`}</td>
          <td class="num">${pln(a.arr)}</td>
          <td>${a.playbook ? esc(a.playbook) : `<span class="faint">–</span>`}${a.urgent ? ` <span class="urgent" title="The client wrote about notice, a data export or another tool">● call decision maker</span>` : ""}${a.brief ? ` <span class="chip topic" title="AI pre-call brief available">brief</span>` : ""}</td>
          <td class="small">${esc(a.csm)}</td>
        </tr>`).join("");
      tb.querySelectorAll("tr[data-go]").forEach(tr => tr.addEventListener("click", () => { location.hash = tr.dataset.go; }));
      const more = document.getElementById("more-wrap");
      more.innerHTML = rows.length > dashState.shown ? `<button class="more">Show ${Math.min(100, rows.length - dashState.shown)} more</button>` : "";
      if (rows.length > dashState.shown) more.querySelector("button").addEventListener("click", () => { dashState.shown += 100; render(); });
    };
    document.querySelectorAll("#f-band button").forEach(b => b.addEventListener("click", () => {
      dashState.band = b.dataset.b; dashState.shown = 60;
      document.querySelectorAll("#f-band button").forEach(x => x.classList.toggle("on", x === b));
      render();
    }));
    document.getElementById("f-seg").addEventListener("change", e => { dashState.segment = e.target.value; dashState.shown = 60; render(); });
    document.getElementById("f-q").addEventListener("input", e => { dashState.q = e.target.value; dashState.shown = 60; render(); });
    render();
  }

  /* ---------- account card ---------- */

  function reasonsBlock(reasons) {
    const max = Math.max(...reasons.map(r => Math.abs(r.points)), 1);
    return reasons.map(r => `
      <div class="reason">
        <div class="lab">${esc(r.label)}</div>
        <div class="pts ${r.points < 0 ? "neg" : "pos"}">${r.points > 0 ? "+" : ""}${r.points.toFixed(1)}</div>
        <div>${esc(r.text)}${r.sources && r.sources.length ? `<div>${r.sources.slice(0, 6).map(srcChip).join("")}</div>` : ""}
          <div class="bar"><i class="${r.points > 0 ? "pos" : ""}" style="width:${(100 * Math.abs(r.points) / max).toFixed(0)}%"></i></div></div>
      </div>`).join("");
  }

  function briefBlock(b, opts) {
    if (!b) return `<div class="notice">${opts && opts.none ? esc(opts.none) : "No AI brief for this account in the demo: briefs were written for every account At-risk this week. In use, the CSM opens one with one click before a call."}</div>`;
    const br = b.brief, ck = b.check;
    const qs = br.client_words.map(c => `
      <div class="quote"><div class="pl">„${esc(c.quote)}”</div><div class="en">${esc(c.meaning)}</div>
      <div class="why">${esc(c.why_it_matters)}</div>
      <div class="small" style="margin-top:6px">${srcChip(c.source)} ${c.checked !== false && ck.quotes_not_found.every(q => q.quote !== c.quote) ? `<span class="ck">✓ found word for word</span>` : `<span class="ck no">✗ not found in the source</span>`}</div></div>`).join("");
    return `<div class="brief">
      ${ck.passed ? "" : `<div class="notice warn">This brief failed a check in code (marked below). The CSM sees it with this warning; the marked points need checking before the call.</div>`}
      <div class="headline">${esc(br.headline)}</div>
      <h3>Situation</h3>
      <ul>${br.situation.map(p => `<li>${esc(p.text)} ${p.sources.map(srcChip).join("")}</li>`).join("")}</ul>
      ${qs ? `<h3>In the client's words</h3>${qs}` : ""}
      <h3>Questions for the call</h3>
      <ul>${br.questions_for_the_call.map(q => `<li>${esc(q)}</li>`).join("")}</ul>
      <h3>Why this playbook</h3><p>${esc(br.playbook_note)}</p>
      <h3>Avoid</h3><ul>${br.avoid.map(q => `<li>${esc(q)}</li>`).join("")}</ul>
      <div class="checkline">
        <span>Written by ${esc(modelName(b.model))} from masked facts. Checked in code:</span>
        <span class="ck ${ck.numbers_missing.length ? "no" : ""}">${ck.numbers_found}/${ck.numbers} numbers in the data</span>
        <span class="ck ${ck.quotes_not_found.length ? "no" : ""}">${ck.quotes_found}/${ck.quotes} quotes word for word</span>
        <span class="ck ${ck.unknown_sources.length ? "no" : ""}">${ck.unknown_sources.length ? "unknown sources" : "all sources exist"}</span>
        <span class="ck ${ck.emotion_words.length ? "no" : ""}">${ck.emotion_words.length ? `emotion word: ${esc(ck.emotion_words.join(", "))}` : "no emotion words"}</span>
        <span class="ck ${(ck.code_words || []).length ? "no" : ""}">${(ck.code_words || []).length ? "internal codes in the text" : "no internal codes"}</span>
      </div></div>`;
  }

  const modelName = m => m.replace("claude-", "Claude ").replace(/-(\d)-(\d)$/, " $1.$2").replace("sonnet", "Sonnet").replace("haiku", "Haiku").replace("opus", "Opus");

  function playbookBlock(p) {
    if (!p) return `<p class="muted">None: the account is Healthy. The owner keeps the usual contact rhythm.</p>`;
    return `${p.urgent ? `<div class="warnbox" style="margin-bottom:10px"><b>Decision-maker call first.</b> The client wrote about notice, a full data export or another tool.</div>` : ""}
      <h3>${esc(p.title)}</h3><p class="small muted" style="margin-top:4px">${esc(p.when)}</p>
      <ol class="steps">${p.steps.map(s => `<li>${esc(s)}</li>`).join("")}</ol>
      <p class="small faint" style="margin-top:8px">Owner: ${esc(p.owner)} · within ${p.within_days} days · chosen by rules from the reasons, not by the AI.</p>`;
  }

  const TL_ICON = { ticket: "T", email: "@", note: "N", nps: "★", payroll: "P", contact: "C", meeting: "M", invoice: "€" };
  function timelineBlock(items) {
    if (!items.length) return `<p class="muted small">Nothing in the last 180 days.</p>`;
    return `<ul class="tl">${items.map(e => {
      let body = "";
      if (e.type === "ticket") {
        body = `<div class="t">${esc(e.title)} <span class="id">${esc(e.id)}</span></div>
          <div class="small faint">${esc(e.category)} · ${e.closed ? `closed after ${plural(e.days_open, "day")}` : `open for ${plural(e.days_open, "day")}`}${e.escalated ? " · escalated" : ""}${e.reminders.length ? ` · ${plural(e.reminders.length, "reminder")}` : ""}</div>
          <div class="x">${esc(e.text_pl)}</div><div class="x en">${esc(e.text_en)}</div>
          ${e.reminders.map(r => `<div class="x">↳ ${esc(r.date)}: ${esc(r.text_pl)}</div><div class="x en">${esc(r.text_en)}</div>`).join("")}`;
      } else if (e.type === "email" || e.type === "note" || e.type === "nps") {
        const who = e.type === "note" ? "CSM call note" : e.type === "nps" ? `NPS answer: ${e.nps}` : `E-mail from the ${e.from}`;
        body = `<div class="t">${esc(who)}${e.type === "email" ? ` · ${esc(e.title)}` : ""} <span class="id">${esc(e.id)}</span></div>
          ${e.topics && e.topics.length ? `<div>${e.topics.map(t => `<span class="chip topic">${esc(t)}</span>`).join("")}</div>` : ""}
          ${e.text_pl ? `<div class="x">${esc(e.text_pl)}</div><div class="x en">${esc(e.text_en)}</div>` : ""}`;
      } else {
        body = `<div class="t">${esc(e.title)} <span class="id">${esc(e.id)}</span></div>`;
      }
      return `<li data-id="${esc(e.id)}"><div class="d">${esc(e.date)}</div><div><span class="ic ${e.type}">${TL_ICON[e.type] || "•"}</span></div><div>${body}</div></li>`;
    }).join("")}</ul>`;
  }

  function slackBlock(m) {
    if (!m) return `<p class="muted">No alert this week. An alert goes out when an account enters At-risk, or loses 25 or more points in four weeks and is not Healthy.</p>`;
    const blocks = m.blocks;
    const fields = blocks.find(b => b.fields);
    const secs = blocks.filter(b => b.type === "section" && b.text);
    const md = t => esc(t).replace(/\*(.+?)\*/g, "<b>$1</b>").replace(/\n/g, "<br>");
    return `<div class="slack"><div class="sh">${esc(blocks[0].text.text)}</div>
      <div class="sf">${fields.fields.map(f => `<div>${md(f.text)}</div>`).join("")}</div>
      ${secs.map(s => `<p style="margin-top:6px">${md(s.text.text)}</p>`).join("")}
      <div class="sc">${esc(blocks[blocks.length - 1].elements[0].text)}</div></div>`;
  }

  async function viewAccount(id) {
    const [a, dash] = await Promise.all([load(`accounts/${id}`), load("dashboard")]);
    const bands = dash.bands;
    app.innerHTML = `
      <div class="crumbs"><a href="#/">Accounts</a> / ${esc(a.name)}</div>
      <div class="acc-head">
        <div><h1>${esc(a.name)}</h1>
          <div class="acc-meta">${[a.segment, a.sector, a.city, `${a.plan} plan`, plural(a.seats, "licensed user"), `client since ${a.customer_since.slice(0, 4)}`, `owner: ${a.csm}`].map(c => `<span class="chip">${esc(c)}</span>`).join("")}${a.channel === "bureau" ? `<span class="chip">through an accounting office</span>` : ""}</div></div>
        <div class="scorebox card">
          <div><div class="bignum">${a.health.toFixed(0)}</div><div class="small faint">health, ${fmtDate(a.as_of)}</div></div>
          <div class="facts">${band(a.band)}<br>Chance of notice in 90 days: <b>${a.chance_90d}%</b><br>Renewal: ${a.renewal ? `${fmtDate(a.renewal)} (${plural(a.days_to_renewal, "day")})` : "–"}${a.price_change ? `, price list +${a.price_change}%` : ""}<br>ARR: ${pln(a.arr)}</div>
        </div>
      </div>
      <div class="grid card-grid">
        <div class="stack">
          <div class="card"><h2>Health over time <span class="h-note">weekly, since March 2025</span></h2>${healthChart(a.history, { bands, label: "Weekly health score" })}
            <div class="legend"><span><i style="background:var(--series)"></i>health score</span><span><i style="background:#fbe9e8;height:9px"></i>At-risk (below ${bands.at_risk_below})</span><span><i style="background:#fbf1dc;height:9px"></i>Neutral</span></div></div>
          <div class="card"><h2>Why this score <span class="h-note">points each signal takes away (−) or gives back (+)</span></h2>${reasonsBlock(a.reasons)}</div>
          <div class="card"><h2>Pre-call brief <span class="h-note">AI, from the facts below</span></h2>${briefBlock(a.brief)}</div>
          <div class="card"><h2>Last 180 days <span class="h-note">what the score and the brief are built from (contacts masked)</span></h2>${timelineBlock(a.timeline)}</div>
        </div>
        <div class="stack">
          <div class="card"><h2>Suggested playbook</h2>${playbookBlock(a.playbook)}</div>
          <div class="card"><h2>Usage</h2><div class="grid" style="gap:10px">${miniChart(a.usage, 1, "Logins per week")}${miniChart(a.usage, 3, "Employees on the payroll")}</div></div>
          <div class="card"><h2>HubSpot company properties</h2>
            <table class="tbl small">${Object.entries(a.hubspot.properties).map(([k, v]) => `<tr><td class="faint">${esc(k)}</td><td>${esc(v)}</td></tr>`).join("")}</table>
            <details><summary>Batch update body</summary><pre class="json">POST /crm/v3/objects/companies/batch/update\n${esc(JSON.stringify({ inputs: [a.hubspot] }, null, 2))}</pre></details></div>
          <div class="card"><h2>Alert to the account owner <span class="h-note">Slack; the same card goes to Teams</span></h2>${slackBlock(a.slack)}</div>
        </div>
      </div>`;
    wireHealthCharts(app, bands);
    wireTips(app);
    wireSources(app);
  }

  /* ---------- weekly digest ---------- */

  async function viewDigest() {
    const d = (await load("digest")).data;
    const b = d.bands, b0 = d.bands_week_ago;
    const row = r => `<tr class="click" data-go="#/account/${r.account_id}"><td><div class="name">${esc(r.name)}</div><div class="sub">${esc(r.segment)}</div></td>
      <td class="num">${r.health.toFixed(0)}${r.health_week_ago != null ? ` <span class="faint small">(was ${r.health_week_ago.toFixed(0)})</span>` : ""}</td>
      <td class="num">${r.days_to_renewal == null ? "–" : r.days_to_renewal + " d"}</td><td class="num">${pln(r.arr_pln)}</td>
      <td>${r.reasons.map(x => `<span class="chip">${esc(x)}</span>`).join("")}</td><td>${esc(r.playbook)}${r.urgent ? ` <span class="urgent">● call</span>` : ""}</td></tr>`;
    app.innerHTML = `
      <div class="head"><div><h1>Weekly digest for the head of CS</h1>
        <p class="sub">Week of ${fmtDate(d.week_of)}. Built from the scores with plain code, no AI. It groups accounts by status and never compares or ranks people.</p></div></div>
      <div class="grid kpis">
        <div class="card kpi"><div class="v bad">${b["At-risk"] || 0}</div><div class="l">At-risk</div><div class="n">last week ${b0["At-risk"] || 0}</div></div>
        <div class="card kpi"><div class="v">${d.new_at_risk.length}</div><div class="l">new At-risk this week</div><div class="n">${d.left_at_risk} left At-risk</div></div>
        <div class="card kpi"><div class="v">${pln(d.arr_by_band_pln["At-risk"])}</div><div class="l">ARR in At-risk accounts</div><div class="n">Neutral: ${pln(d.arr_by_band_pln.Neutral)}</div></div>
        <div class="card kpi"><div class="v">${d.renewals_open_for_notice_not_healthy.length}</div><div class="l">renewals in 31-120 days, not Healthy</div></div>
        <div class="card kpi"><div class="v">${d.urgent_topics_7d.length}</div><div class="l">messages about notice, export or another tool (7 days)</div></div>
      </div>
      <div class="stack">
        <div class="card"><h2>New At-risk this week</h2><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Account</th><th class="num">Health</th><th class="num">Renewal in</th><th class="num">ARR</th><th>Why</th><th>Playbook</th></tr></thead><tbody>${d.new_at_risk.map(row).join("") || `<tr><td colspan="6" class="muted">None.</td></tr>`}</tbody></table></div></div>
        <div class="grid two">
          <div class="card"><h2>Clients who wrote about notice, a data export or another tool</h2>${d.urgent_topics_7d.length ? `<ul class="tl">${d.urgent_topics_7d.map(u => `<li><div class="d">${esc(u.date)}</div><div><span class="ic email">@</span></div><div><a href="#/account/${u.account_id}">${esc(u.name)}</a> <span class="id">${esc(u.message_id)}</span><div>${u.topics.map(t => `<span class="chip topic">${esc(t)}</span>`).join("")}</div></div></li>`).join("")}</ul>` : `<p class="muted">None in the last 7 days.</p>`}</div>
          <div class="card"><h2>Most common reasons among At-risk accounts</h2><table class="tbl">${d.top_reasons_at_risk.map(r => `<tr><td>${esc(r.reason)}</td><td class="num">${plural(r.accounts, "account")}</td></tr>`).join("")}</table></div>
        </div>
        <div class="card"><h2>Renewals in 31-120 days that are not Healthy <span class="h-note">the client can still give notice</span></h2><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Account</th><th class="num">Health</th><th class="num">Renewal in</th><th class="num">ARR</th><th>Why</th><th>Playbook</th></tr></thead><tbody>${d.renewals_open_for_notice_not_healthy.map(row).join("")}</tbody></table></div></div>
      </div>`;
    app.querySelectorAll("tr[data-go]").forEach(tr => tr.addEventListener("click", () => { location.hash = tr.dataset.go; }));
  }

  /* ---------- QBR drafts ---------- */

  async function viewQbrList() {
    const q = await load("qbr");
    app.innerHTML = `<div class="head"><div><h1>QBR drafts</h1>
      <p class="sub">Drafts of a quarterly business review for eight of the largest clients. The tables are computed from the data; the AI writes the words around them, using only those numbers, and code checks that it did. The CSM edits the draft before showing it to the client.</p></div></div>
      <div class="card"><table class="tbl"><thead><tr><th>Client</th><th>Status today</th><th class="num">Health</th><th>Checks in code</th></tr></thead><tbody>
      ${q.map(x => `<tr class="click" data-go="#/qbr/${x.id}"><td><div class="name">${esc(x.name)}</div><div class="sub">${esc(x.facts.client.size || x.facts.client.segment)} · ${esc(x.facts.client.plan)}</div></td><td>${band(x.band)}</td><td class="num">${x.health.toFixed(0)}</td>
      <td><span class="ck ${x.check.numbers_missing.length ? "no" : ""}">${x.check.numbers_found}/${x.check.numbers} numbers in the data</span>
        <span class="ck ${x.check.passed ? "" : "no"}">${x.check.passed ? "passed" : "failed: see the draft"}</span></td></tr>`).join("")}
      </tbody></table></div>`;
    app.querySelectorAll("tr[data-go]").forEach(tr => tr.addEventListener("click", () => { location.hash = tr.dataset.go; }));
  }

  // one QBR table: a list of rows (each an object) or an object of label -> value / list
  function tableCard(v) {
    const kv = (k, x) => `<tr><td class="faint">${esc(k)}</td><td class="num">${x === null || x === undefined ? "–" : esc(String(x))}</td></tr>`;
    if (Array.isArray(v)) {
      if (!v.length) return `<p class="small faint">None in the period.</p>`;
      return `<table class="tbl small">${v.map(r => { const vals = Object.values(r); return kv(vals[0], vals.slice(1).join(" · ")); }).join("")}</table>`;
    }
    return `<table class="tbl small">${Object.entries(v).map(([k, x]) => Array.isArray(x)
      ? (x.length && typeof x[0] === "object" ? x.map(r => { const vals = Object.values(r); return kv(`${k}: ${vals[0]}`, vals.slice(1).join(" · ")); }).join("")
        : `<tr><td class="faint">${esc(k)}</td><td>${x.map(m => `<span class="chip">${esc(m)}</span>`).join("") || "–"}</td></tr>`)
      : kv(k, x)).join("")}</table>`;
  }

  async function viewQbr(id) {
    const q = (await load("qbr")).find(x => x.id === id);
    if (!q) { app.innerHTML = `<p>Not found.</p>`; return; }
    const t = q.facts.tables, dr = q.draft, ck = q.check;
    app.innerHTML = `
      <div class="crumbs"><a href="#/qbr">QBR drafts</a> / ${esc(q.name)}</div>
      <div class="head"><div><h1>${esc(q.name)}: business review</h1><p class="sub">Period ${esc(t.period)} · ${esc(q.facts.client.plan)} plan · client since ${esc((q.facts.client["client since"] || q.facts.client.customer_since).slice(0, 4))} · <a href="#/account/${q.id}">account card</a></p></div><div>${band(q.band)}</div></div>
      <div class="grid card-grid">
        <div class="stack">
          <div class="card brief"><h2>Draft <span class="h-note">AI, for the CSM to edit</span></h2>
            ${ck.passed ? "" : `<div class="notice warn">This draft failed a check in code (marked at the bottom). The CSM sees it with this warning and fixes the marked point before using the draft.</div>`}
            <p>${esc(dr.summary)}</p>
            <h3>What went well</h3><ul>${dr.went_well.map(p => `<li>${esc(p.text)} ${p.table_rows.map(r => `<span class="chip">${esc(r)}</span>`).join("")}</li>`).join("")}</ul>
            <h3>What needs attention</h3><ul>${dr.needs_attention.map(p => `<li>${esc(p.text)} ${p.table_rows.map(r => `<span class="chip">${esc(r)}</span>`).join("")}</li>`).join("") || "<li>Nothing in the tables.</li>"}</ul>
            <h3>Goals for the next quarter</h3><ul>${dr.goals_next_quarter.map(g => `<li>${esc(g)}</li>`).join("")}</ul>
            <h3>Questions for the client</h3><ul>${dr.questions_for_the_client.map(g => `<li>${esc(g)}</li>`).join("")}</ul>
            <div class="checkline"><span>Written by ${esc(modelName(q.model))}. Checked in code:</span>
              <span class="ck ${ck.numbers_missing.length ? "no" : ""}">${ck.numbers_found}/${ck.numbers} numbers in the tables</span>
              <span class="ck ${ck.unknown_rows.length ? "no" : ""}">${ck.unknown_rows.length ? "unknown table rows" : "every point names its table"}</span>
              <span class="ck ${ck.emotion_words.length ? "no" : ""}">${ck.emotion_words.length ? `emotion word: ${esc(ck.emotion_words.join(", "))}` : "no emotion words"}</span>
              <span class="ck ${(ck.code_words || []).length ? "no" : ""}">${(ck.code_words || []).length ? "internal codes in the text" : "no internal codes"}</span></div>
          </div>
        </div>
        <div class="stack">
          ${Object.entries(t).filter(([k]) => k !== "period").map(([k, v]) => `<div class="card"><h2>${esc(k)}</h2>${tableCard(v)}</div>`).join("")}
        </div>
      </div>`;
  }

  /* ---------- hindsight ---------- */

  const caseState = { filter: "all" };

  async function viewCases() {
    const h = await load("hindsight");
    const q = await load("quality");
    const ev = q.methods.rules.events;
    const cases = h.cases;
    const render = () => {
      const rows = cases.filter(c => caseState.filter === "all" || (caseState.filter === "seen" ? c.detected : !c.detected));
      document.getElementById("case-body").innerHTML = rows.map(c => `
        <tr class="click" data-go="#/case/${c.id}"><td><div class="name">${esc(c.name)}</div><div class="sub">${esc(c.segment)} · ${esc(c.sector)}</div></td>
        <td>${esc(STORY[c.story] || c.story)}</td><td class="num">${fmtDate(c.notice)}</td>
        <td>${c.detected ? `<span class="ok">✓ flagged ${fmtDate(c.first_flag)}</span>` : `<span class="bad">✗ not At-risk before the notice</span>`}</td>
        <td class="num">${c.detected ? `<b>${c.lead_days}</b> days` : "–"}</td>
        <td>${c.playbook ? `${esc(h.playbooks[c.playbook])} ${c.playbook_right === true ? `<span class="ok">✓</span>` : c.playbook_right === false ? `<span class="bad" title="does not match the real cause">✗</span>` : ""}` : "–"}</td></tr>`).join("");
      app.querySelectorAll("tr[data-go]").forEach(tr => tr.addEventListener("click", () => { location.hash = tr.dataset.go; }));
    };
    app.innerHTML = `
      <div class="head"><div><h1>Would the radar have seen it coming?</h1>
        <p class="sub">Every client that gave notice between April and November 2026, the period the radar was tested on after all its settings were frozen. The data generator knows the real reason for each one; the radar never saw it. Here it is revealed next to what the radar showed at the time. "Flagged" means At-risk at the last weekly score before the notice; the warning time counts from the start of that At-risk run, which can be days or months. This stricter measure replaced a more lenient one after the first test run (see the Quality page).</p></div></div>
      <div class="grid kpis">
        <div class="card kpi"><div class="v">${ev.notices}</div><div class="l">notices in the test period</div></div>
        <div class="card kpi"><div class="v ok">${pct(ev.detected_share)}</div><div class="l">At-risk at the last score before the notice</div></div>
        <div class="card kpi"><div class="v">${pct(ev.detected_30d_share)}</div><div class="l">flagged 30+ days before the notice</div></div>
        <div class="card kpi"><div class="v">${ev.median_lead_days} days</div><div class="l">median warning time</div></div>
        <div class="card kpi"><div class="v">${esc(ev.playbook_matches_cause)}</div><div class="l">playbook matched the real cause</div><div class="n">detected, excluding "silent"</div></div>
      </div>
      <div class="card"><div class="filters"><div class="seg" id="c-f">${[["all", "All"], ["seen", "Seen in advance"], ["missed", "Missed"]].map(([k, l]) => `<button data-k="${k}" class="${caseState.filter === k ? "on" : ""}">${l}</button>`).join("")}</div></div>
        <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Client</th><th>What really happened (hidden from the radar)</th><th class="num">Notice</th><th>Radar</th><th class="num">Warning</th><th>Playbook it suggested</th></tr></thead><tbody id="case-body"></tbody></table></div></div>
      <div class="card" style="margin-top:16px"><h2>False alarms <span class="h-note">clients flagged At-risk in the test period who did not leave</span></h2>
        <p class="small muted">${pct(q.methods.rules.false_alarms.share_of_flags)} of the At-risk flags in the test period were on clients who did not give notice within 180 days. ${(() => { const w = q.methods.rules.false_alarms.why, all = Object.values(w).reduce((x, y) => x + y, 0), real = Object.entries(w).filter(([k]) => EPISODE[k]), nReal = real.reduce((x, [, v]) => x + v, 0); return `${num(nReal)} of ${num(all)} had a real problem that passed: ${real.slice(0, 5).map(([k, v]) => `${esc(EPISODE[k])} (${v})`).join(", ")}. ${num(w["no episode (noise)"] || 0)} had no such episode (chance in the signals), and the rest gave notice more than 180 days later or after the data ends.`; })()} Some examples with their brief:</p>
        <table class="tbl" style="margin-top:8px"><tbody>${h.false_alarms.map(f => `<tr class="click" data-go="#/alarm/${f.id}"><td><div class="name">${esc(f.name)}</div><div class="sub">${esc(f.segment)} · ${esc(f.sector)}</div></td><td>${fmtDate(f.as_of)}</td><td class="num">${f.health.toFixed(0)}</td><td>${f.episodes.length ? f.episodes.map(e => esc(EPISODE[e.kind] || e.kind)).join(", ") : "no episode: chance"}</td></tr>`).join("")}</tbody></table></div>`;
    document.querySelectorAll("#c-f button").forEach(b => b.addEventListener("click", () => {
      caseState.filter = b.dataset.k;
      document.querySelectorAll("#c-f button").forEach(x => x.classList.toggle("on", x === b));
      render();
    }));
    render();
    app.querySelectorAll("tr[data-go]").forEach(tr => tr.addEventListener("click", () => { location.hash = tr.dataset.go; }));
  }

  async function viewCase(id, alarm) {
    const [h, dash] = await Promise.all([load("hindsight"), load("dashboard")]);
    const c = (alarm ? h.false_alarms : h.cases).find(x => x.id === id);
    if (!c) { app.innerHTML = `<p>Not found.</p>`; return; }
    const marks = alarm ? [{ date: c.as_of, label: "flagged", cls: "mark-flag" }]
      : [{ date: c.onset && c.onset >= c.history[0]?.[0] ? c.onset : null, label: "problem starts", cls: "mark-onset", row: 1 },
        { date: c.first_flag, label: "first At-risk", cls: "mark-flag" },
        { date: c.notice, label: "notice", cls: "mark-notice", anchor: "end" }];
    app.innerHTML = `
      <div class="crumbs"><a href="#/cases">Seen in advance?</a> / ${esc(c.name)}</div>
      <div class="head"><div><h1>${esc(c.name)}</h1><p class="sub">${esc(c.segment)} · ${esc(c.sector)} · ${pln(c.arr)} a year</p></div></div>
      <div class="grid card-grid">
        <div class="stack">
          <div class="card"><h2>${alarm ? "Health around the flag" : "Health in the six months before the notice"}</h2>${healthChart(c.history, { bands: dash.bands, marks, label: "Weekly health score" })}</div>
          <div class="case-truth">${alarm
            ? `<b>What really happened (hidden from the radar)</b>The client stayed. ${c.episodes.length ? `In the data generator it had ${c.episodes.map(e => `${esc(EPISODE[e.kind] || e.kind)} (${fmtDate(e.date)})`).join(", ")}.` : "Nothing was planned: the signals lined up by chance."} A CSM call would have cost time but done no harm.`
            : `<b>What really happened (hidden from the radar)</b>${esc(STORY[c.story] || c.story)}.${c.onset ? ` The problem started around ${fmtDate(c.onset)}; ` : " "}the client gave notice on ${fmtDate(c.notice)}. ${c.detected ? `The radar put it At-risk on ${fmtDate(c.first_flag)}, <b>${plural(c.lead_days, "day")} before the notice</b>, and suggested “${esc(h.playbooks[c.playbook])}”${c.playbook_right === true ? ", the playbook for this cause" : c.playbook_right === false ? ", which does not match the real cause" : ""}.` : "The radar did not have it At-risk before the notice."}`}</div>
          <div class="card"><h2>${alarm ? "Why it was flagged" : c.detected ? "Why it was flagged" : "The score at its last check"} <span class="h-note">${fmtDate(c.as_of)}</span></h2>${reasonsBlock(c.reasons)}</div>
          <div class="card"><h2>Pre-call brief on ${fmtDate(c.as_of)} <span class="h-note">AI, from the facts known that day</span></h2>${briefBlock(c.brief, { none: "No brief was generated for this account (the reference set has 50 briefs: 30 leavers at their first flag, 10 false alarms and 10 other accounts)." })}</div>
        </div>
        <div class="stack">
          <div class="card"><h2>Timeline <span class="h-note">${alarm ? "180 days before the flag" : "200 days before the notice"}</span></h2>${timelineBlock(c.timeline)}</div>
        </div>
      </div>`;
    wireHealthCharts(app, dash.bands);
    wireSources(app);
  }

  /* ---------- quality ---------- */

  function leadHistogram(leads) {
    const W = 520, H = 170, L = 30, R = 8, T = 12, B = 26;
    const bins = [0, 15, 30, 45, 60, 75, 90, 105, 121];
    const cnt = bins.slice(0, -1).map((b, i) => leads.filter(v => v >= b && v < bins[i + 1]).length);
    const max = Math.max(...cnt, 1);
    const bw = (W - L - R) / cnt.length;
    let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Warning time in days">`;
    s += `<g class="grid"><line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}"/></g>`;
    cnt.forEach((c, i) => {
      const h = (H - T - B) * c / max;
      const x = L + i * bw + 1;
      s += `<path class="barv" d="M${x},${H - B} V${H - B - h + 4} q0,-4 4,-4 H${x + bw - 6} q4,0 4,4 V${H - B} Z" data-tip="${esc(`<b>${bins[i]}–${bins[i + 1] - 1} days</b><br>${c} clients`)}"/>`;
      if (c) s += `<text x="${x + bw / 2 - 1}" y="${H - B - h - 4}" text-anchor="middle" class="lbl">${c}</text>`;
      s += `<text x="${x + bw / 2 - 1}" y="${H - 8}" text-anchor="middle">${bins[i]}–${bins[i + 1] - 1}</text>`;
    });
    return s + `</svg>`;
  }

  function calibChart(bins) {
    const W = 360, H = 220, L = 38, R = 10, T = 10, B = 30;
    const max = Math.max(...bins.map(b => Math.max(b.predicted, b.observed)), 0.05) * 1.1;
    const x = v => L + (W - L - R) * v / max, y = v => T + (H - T - B) * (1 - v / max);
    let s = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Predicted against observed chance of notice">`;
    s += `<g class="grid"><line x1="${x(0)}" y1="${y(0)}" x2="${x(max)}" y2="${y(max)}" style="stroke-dasharray:3 3"/>`;
    for (const v of [0, max / 2, max / 1.1]) s += `<text x="${L - 4}" y="${y(v) + 4}" text-anchor="end">${(100 * v).toFixed(0)}%</text><text x="${x(v)}" y="${H - 12}" text-anchor="middle">${(100 * v).toFixed(0)}%</text>`;
    s += `</g><text x="${(L + W) / 2}" y="${H - 1}" text-anchor="middle">predicted</text>`;
    s += `<path class="line" d="${bins.map((b, i) => `${i ? "L" : "M"}${x(b.predicted).toFixed(1)},${y(b.observed).toFixed(1)}`).join("")}"/>`;
    bins.forEach(b => { s += `<circle class="dot" r="4" cx="${x(b.predicted)}" cy="${y(b.observed)}" data-tip="${esc(`Predicted ${(100 * b.predicted).toFixed(1)}%<br>Observed ${(100 * b.observed).toFixed(1)}%<br>${b.n} account-weeks`)}"/>`; });
    return s + `</svg>`;
  }

  async function viewQuality() {
    const q = await load("quality");
    const m = q.methods, r = m.rules, t = q.test;
    const name = {
      rules: "Radar: rules + AI topics (default)", logistic: "Logistic model on the same 16 signals",
      "rules_tags_tags-sonnet-5-5": "Rules, topics by Sonnet 5.5", rules_tags_keywords: "Rules, topics by keyword lists (no AI)",
      rules_tags_none: "Rules without message topics", baseline: "Simple rule: logins down + tickets up", random_list: "Random list of the same size",
    };
    const order = ["rules", "rules_tags_tags-sonnet-5-5", "rules_tags_keywords", "rules_tags_none", "logistic", "baseline", "random_list"];
    const tp = q.topics;
    const topicRows = Object.keys(tp["tags-haiku-5-5"].per_topic);
    const br = q.briefs, bt = q.briefs_today;
    app.innerHTML = `
      <div class="head"><div><h1>How well it works, and how that was measured</h1>
        <p class="sub">All numbers below are measured on synthetic data where the truth is known. They are not results from a real company. The method matters more than the numbers: tune on the past, freeze, test once on the future.</p></div></div>
      <div class="stack">
        <div class="card"><h2>Method</h2>
          <div class="method">
            <div><b>1 · Synthetic world with a hidden truth</b>${num(q.test.accounts_per_week)} active accounts a week over 104 weeks. Before any data is drawn, each client is given a fate: renews, or gives notice for one of 8 reasons, with a start date. Then usage, payroll runs, tickets, e-mails, notes, NPS and invoices are drawn from it with noise, false alarms and leavers without warning signs.</div>
            <div><b>2 · Tune on 2025</b>Scores every Monday, March to December 2025; outcomes up to March 2026. Two rounds changed the rules (logins instead of active users, employees compared with the same sector) and picked the bands: At-risk = lowest 7% of scores.</div>
            <div><b>3 · Test once on 2026</b>Rules, bands and the probability mapping frozen. Weekly measures (precision, lift, chance of notice) use the scores of April to August 2026: ${t.positives} of ${num(t.account_weeks)} account-weeks were followed by a notice within 90 days. The leaver measures take the ${r.events.notices} notices of April to November 2026 and look at the frozen radar's scores before each one, so a warning can start before April.</div>
          </div>
          <div class="small muted" style="margin-top:10px"><b>Changed after the first test run.</b> The scores and the test numbers on this page come from the frozen setup. Around them, these changed after the test, each in the CHANGELOG:
            <ul style="margin:6px 0 0 18px">
              <li>the first leaver measure ("At-risk at any time in the 120 days before the notice") was too lenient: a random list scored well on it, so the stricter one below replaced it;</li>
              <li>the playbook rules: a scale bug (playbook match 46 → 51 of 60), then each playbook was made to need its own trigger, after a review found "new contact onboarding" chosen with no contact change (51 of 60 again);</li>
              <li>the AI texts: a review by a separate AI agent found field names in briefs and future contact changes in their facts; facts and checks were fixed, the brief prompt was calibrated again on 2025 accounts (v3) and the briefs and QBR drafts were written again. The QBR prompt was improved on the same 8 drafts, so QBR results are a demo, not a measurement;</li>
              <li>data fixes, none made to move a result: renewal dates a year ahead, contact end dates, two HR leads open at once, a few ticket texts, one client name that matched a real company. Together they moved only the comparison row with keyword topics (30+ days ahead 55% → 56%); the radar's own numbers, the logistic model and the false alarms are the same as in the first test run.</li>
            </ul></div></div>
        <div class="grid kpis">
          <div class="card kpi"><div class="v">${pct(r.events.detected_share)}</div><div class="l">of leavers At-risk at the last score before their notice</div><div class="n">${q.lead_days.filter(d => d < 14).length} of them with under 2 weeks' warning · random list: ${pct(m.random_list.events.detected_share)}</div></div>
          <div class="card kpi"><div class="v">${pct(r.events.detected_30d_share)}</div><div class="l">flagged at least 30 days before</div><div class="n">simple rule: ${pct(m.baseline.events.detected_30d_share)}</div></div>
          <div class="card kpi"><div class="v">${r.events.median_lead_days} d</div><div class="l">median warning time</div><div class="n">${pln(r.events.arr_detected_30d_pln)} of ${pln(r.events.arr_noticed_pln)} ARR flagged 30+ days early</div></div>
          <div class="card kpi"><div class="v">${r.ranking.lift_top10}×</div><div class="l">more leavers in the riskiest 10% than on average</div><div class="n">simple rule: ${m.baseline.ranking.lift_top10}×</div></div>
          <div class="card kpi"><div class="v">${pct(r.at_budget.precision)}</div><div class="l">of At-risk flags followed by a notice within 90 days</div><div class="n">base rate ${pct(r.ranking.base_rate, 1)}</div></div>
        </div>
        <div class="card"><h2>All methods at the same number of alerts <span class="h-note">${t.alerts_per_week} At-risk accounts a week, test period</span></h2>
          <div class="tbl-wrap"><table class="tbl cmp"><thead><tr><th>Method</th><th class="num">Flags followed by notice (90 d)</th><th class="num">Leaver-weeks flagged</th><th class="num">Lift, riskiest 10%</th><th class="num">Leavers At-risk before notice</th><th class="num">… 30+ days before</th><th class="num">Median warning</th></tr></thead><tbody>
          ${order.filter(k => m[k]).map(k => `<tr class="${k === "rules" ? "main" : ""}"><td>${esc(name[k])}</td><td class="num">${pct(m[k].at_budget.precision)}</td><td class="num">${pct(m[k].at_budget.recall)}</td><td class="num">${m[k].ranking.lift_top10}×</td><td class="num">${pct(m[k].events.detected_share)}</td><td class="num">${pct(m[k].events.detected_30d_share)}</td><td class="num">${m[k].events.median_lead_days ?? "–"} d</td></tr>`).join("")}
          </tbody></table></div>
          <p class="small muted" style="margin-top:10px">The AI's share of the work is the message topics: without them the same rules catch ${pct(m.rules_tags_none.events.detected_30d_share)} of leavers 30+ days early, with keyword lists ${pct(m.rules_tags_keywords.events.detected_30d_share)}, with Haiku topics ${pct(r.events.detected_30d_share)}. The logistic model ranks better than the hand-set weights on this test; the rules stay the default because every point has a reason a CSM can check (see the README for the trade-off).</p></div>
        <div class="grid two">
          <div class="card"><h2>Warning time <span class="h-note">days from the first At-risk to the notice, ${r.events.detected} detected leavers</span></h2>${leadHistogram(q.lead_days)}</div>
          <div class="card"><h2>By the real reason <span class="h-note">test notices</span></h2><table class="tbl small"><thead><tr><th>Reason (hidden from the radar)</th><th class="num">Notices</th><th class="num">At-risk before</th><th class="num">Median warning</th></tr></thead><tbody>
            ${Object.entries(r.events.by_story).map(([k, v]) => `<tr><td>${esc(STORY[k])}</td><td class="num">${v.notices}</td><td class="num">${v.detected}</td><td class="num">${v.median_lead_days == null ? "–" : v.median_lead_days + " d"}</td></tr>`).join("")}</tbody></table>
            <p class="small faint" style="margin-top:8px">Price decisions show up only near renewal, so the warning is short; "silent" leavers have no signals by design.</p></div>
        </div>
        <div class="grid two">
          <div class="card"><h2>Is "chance of notice" honest? <span class="h-note">predicted against observed, test period</span></h2>${calibChart(r.probability.bins)}
            <p class="small muted">Most accounts get a chance of about 1%, so the useful check is the riskiest tenth: predicted ${pct(r.probability.bins[9].predicted, 1)}, observed ${pct(r.probability.bins[9].observed, 1)}. Brier score ${r.probability.brier.toFixed(4)} against ${r.probability.brier_base_rate.toFixed(4)} for always saying the base rate. Fitted on 2025 only.</p></div>
          <div class="card"><h2>False alarms <span class="h-note">At-risk flags without a notice within 180 days</span></h2>
            <p>${pct(r.false_alarms.share_of_flags)} of flags (${r.false_alarms.accounts} accounts). What was going on, from the hidden truth:</p>
            <table class="tbl small" style="margin-top:8px">${Object.entries(r.false_alarms.why).map(([k, v]) => `<tr><td>${esc(EPISODE[k] || k)}</td><td class="num">${v}</td></tr>`).join("")}</table>
            <p class="small faint" style="margin-top:8px">With about 2.6% of account-weeks followed by a notice, even a good list is mostly clients who stay. That is why the playbook is a call, not a discount.</p></div>
        </div>
        <div class="card"><h2>Message topics <span class="h-note">${num(tp["tags-haiku-5-5"].messages)} e-mails, call notes and NPS comments of the test period, worded differently from those used to tune</span></h2>
          <div class="tbl-wrap"><table class="tbl small"><thead><tr><th>Topic</th><th class="num">Haiku 5.5 (default)</th><th class="num">Sonnet 5.5</th><th class="num">Keyword lists</th></tr></thead><tbody>
          ${topicRows.filter(k => tp["tags-haiku-5-5"].per_topic[k].f1 != null).map(k => `<tr><td>${esc(k.replace("_", " "))}</td>${["tags-haiku-5-5", "tags-sonnet-5-5", "keywords"].map(s => `<td class="num">${tp[s].per_topic[k].f1 == null ? "–" : tp[s].per_topic[k].f1.toFixed(2)}</td>`).join("")}</tr>`).join("")}
          <tr class="main"><td><b>All topics (micro F1)</b></td>${["tags-haiku-5-5", "tags-sonnet-5-5", "keywords"].map(s => `<td class="num"><b>${tp[s].micro_f1.toFixed(3)}</b></td>`).join("")}</tr>
          <tr><td>Trap messages tagged with a risk topic</td>${["tags-haiku-5-5", "tags-sonnet-5-5", "keywords"].map(s => `<td class="num">${tp[s].traps_tagged_with_a_risk_topic} of ${tp[s].trap_messages}</td>`).join("")}</tr>
          <tr><td>Cost per 1,000 messages</td><td class="num">$${q.topic_cost["tags-haiku-5-5"].cost_per_1000_messages}</td><td class="num">$${q.topic_cost["tags-sonnet-5-5"].cost_per_1000_messages}</td><td class="num">$0</td></tr>
          </tbody></table></div>
          <p class="small muted" style="margin-top:8px">F1 per topic. Topics name what a message is about (price, another tool, notice…), never how someone feels. Traps are sentences like "eksport przelewów do banku" (a routine bank file, not a data export). The ${num(q.topic_sentences.messages)} messages are built from ${q.topic_sentences.sentences} different phrase-bank sentences, ${q.topic_sentences.trap_sentences} of them traps, so each sentence appears about ${Math.round(q.topic_sentences.messages / q.topic_sentences.sentences)} times. Counted by sentence: Haiku got every message right for ${q.topic_sentences.sentences - q.topic_sentences.by_tagger["tags-haiku-5-5"].sentences_with_a_wrong_message} of ${q.topic_sentences.sentences}, Sonnet ${q.topic_sentences.sentences - q.topic_sentences.by_tagger["tags-sonnet-5-5"].sentences_with_a_wrong_message}, keywords ${q.topic_sentences.sentences - q.topic_sentences.by_tagger.keywords.sentences_with_a_wrong_message}; trap sentences that fooled them: ${q.topic_sentences.by_tagger["tags-haiku-5-5"].trap_sentences_fooled}, ${q.topic_sentences.by_tagger["tags-sonnet-5-5"].trap_sentences_fooled} and ${q.topic_sentences.by_tagger.keywords.trap_sentences_fooled} of ${q.topic_sentences.trap_sentences}. The keyword lists were written for the calibration wordings, and the generator makes a leaver write about notice shortly before giving it, so part of the AI's advantage is built into this data.</p></div>
        <div class="grid two">
          <div class="card"><h2>Pre-call briefs: nothing made up</h2>${br ? `
            <table class="tbl small">
              <tr><td>Briefs checked (reference set: 30 leavers at their first flag, 10 false alarms, 10 others)</td><td class="num">${br.summary.briefs}</td></tr>
              <tr><td>Numbers that appear in the facts given to the model</td><td class="num">${br.summary.numbers_found_in_data} of ${br.summary.numbers}</td></tr>
              <tr><td>Quotes found word for word in the cited message or ticket</td><td class="num">${br.summary.quotes_found_word_for_word} of ${br.summary.quotes}</td></tr>
              <tr><td>Briefs citing a source that does not exist</td><td class="num">${br.summary.briefs_with_unknown_sources}</td></tr>
              <tr><td>Briefs with words about emotions</td><td class="num">${br.summary.briefs_with_emotion_words}</td></tr>
              <tr><td>Briefs with internal field names or codes</td><td class="num">${br.summary.briefs_with_internal_codes ?? "–"}</td></tr>
              <tr><td>Passed every check</td><td class="num">${br.summary.briefs_passed_all_checks} of ${br.summary.briefs}</td></tr>
              <tr><td>Model cost per brief, median time</td><td class="num">$${br.summary.cost_usd_per_brief} · ${br.summary.median_seconds} s</td></tr>
            </table>${bt ? `<p class="small faint" style="margin-top:8px">This week's ${bt.summary.briefs} briefs (every At-risk account): ${bt.summary.numbers_found_in_data}/${bt.summary.numbers} numbers, ${bt.summary.quotes_found_word_for_word}/${bt.summary.quotes} quotes, ${bt.summary.briefs_passed_all_checks}/${bt.summary.briefs} passed.</p>` : ""}` : `<p class="muted">Not run yet.</p>`}</div>
          <div class="card"><h2>Saved revenue: a calculator, not a result</h2>
            <div class="calc"><div>
              <label>Yearly revenue of leavers flagged 30+ days early (measured, test period, 8 months): <b>${pln(r.events.arr_detected_30d_pln)}</b></label>
              <label for="c-save">Share of them a CSM keeps after the playbook (assumption): <b id="c-save-v">20%</b></label><input id="c-save" type="range" min="0" max="50" step="5" value="20">
              <label for="c-cost">CSM hours per At-risk account (assumption): <b id="c-cost-v">3</b></label><input id="c-cost" type="range" min="1" max="8" step="1" value="3">
              <label for="c-rate">Cost of a CSM hour in PLN (assumption): <b id="c-rate-v">120</b></label><input id="c-rate" type="range" min="60" max="250" step="10" value="120">
            </div><div class="out"><div class="small muted">Kept revenue a year</div><div class="num-big" id="c-out">–</div><div class="small muted" style="margin-top:8px">CSM time on At-risk accounts</div><div id="c-out2" style="font-weight:600">–</div><div class="small faint" style="margin-top:8px">Projection with your assumptions. Real save rates are unknown until a pilot. The CSM time is mostly spent on clients who would stay anyway (3 of 4 flags), and a kept client usually renews for more than one year, so compare over several years, not one.</div></div></div></div>
        </div>
        <div class="card"><h2>Costs and speed</h2><table class="tbl small">
          <tr><td>Weekly score of every account (rules, no AI)</td><td class="num">about 0.1 s for 1,200 accounts on a laptop</td></tr>
          <tr><td>Message topics, Haiku 5.5</td><td class="num">$${q.topic_cost["tags-haiku-5-5"].cost_per_1000_messages} per 1,000 messages (batches of 25)</td></tr>
          <tr><td>Pre-call brief, Sonnet 5.5</td><td class="num">${br ? `$${br.summary.cost_usd_per_brief} and ${br.summary.median_seconds} s per brief` : "–"}</td></tr>
          <tr><td>QBR draft, Sonnet 5.5</td><td class="num">${q.qbr ? `$${q.qbr.summary.cost_usd_per_draft} per draft` : "–"}</td></tr>
          </table><p class="small faint" style="margin-top:8px">Model costs are what the Claude Code CLI reported (list prices, with prompt caching); the runs used a subscription.</p></div>
      </div>`;
    wireTips(app);
    // revenue: notices of 8 months (April-November) scaled to a year; accounts: At-risk at least once in the last 52 scored weeks (measured)
    const arr = r.events.arr_detected_30d_pln * 12 / 8, flaggedAcc = q.volume.accounts_at_risk_last_52_weeks;
    const calc = () => {
      const s = +document.getElementById("c-save").value, h = +document.getElementById("c-cost").value, rate = +document.getElementById("c-rate").value;
      document.getElementById("c-save-v").textContent = `${s}%`;
      document.getElementById("c-cost-v").textContent = h;
      document.getElementById("c-rate-v").textContent = rate;
      document.getElementById("c-out").textContent = pln(arr * s / 100);
      document.getElementById("c-out2").textContent = `${pln(flaggedAcc * h * rate)} (${num(flaggedAcc)} accounts At-risk at least once in the last 52 weeks × ${h} h)`;
    };
    ["c-save", "c-cost", "c-rate"].forEach(i => document.getElementById(i).addEventListener("input", calc));
    calc();
  }

  /* ---------- about ---------- */

  async function viewAbout() {
    const meta = await load("meta");
    app.innerHTML = `
      <div class="head"><div><h1>About this demo</h1></div></div>
      <div class="card video-card">
        <video controls preload="metadata" playsinline poster="video/poster.jpg">
          <source src="video/walkthrough.mp4" type="video/mp4">
        </video>
      </div>
      <p class="small muted video-note">A walkthrough of this demo (under 2 minutes), with subtitles. The voice-over is generated with ElevenLabs.</p>
      <div class="grid two">
        <div class="card prose"><h2>The scenario</h2>
          <p><b>Demo scenario: fictional company, synthetic data.</b> ${esc(meta.company)} is an invented Polish online payroll and HR service (no company or product of this name was found in the Polish court register or on the web). Its ${num(meta.accounts_total)} client companies, their people, messages and tickets are generated by code in the repository, with a seed. Client names are made of random syllables; any match with a real company is a coincidence. Contact e-mails use the reserved .example domain and phone numbers start with +48 999.</p>
          <p>Polish facts used in the data were checked in official sources on 1 December 2026: minimum wage from 1 January 2026 (4,806 zł), PIT-11/PIT-4R deadlines, ZUS and PPK payment dates, the 2026 rules counting periods of work into seniority, eZUS.</p>
          <p>The demo replays saved model outputs. Nothing runs a model in your browser and nothing is sent anywhere.</p></div>
        <div class="card prose"><h2>People decide</h2>
          <ul>
            <li>The radar never writes to a client. Briefs, playbooks and QBR drafts are for the account owner, who decides what to do.</li>
            <li>It scores accounts, not people: there is no score of a client's employees and no comparison or ranking of CSMs.</li>
            <li>Message topics name subjects (price, another tool, notice), not emotions. The EU AI Act forbids emotion recognition at work from biometric data; reading text by topic keeps the radar away from that line, and it never analyses the CSMs' own e-mails.</li>
            <li>Names, e-mails and phone numbers of client contacts are masked before any model call and in logs; logs are deleted after 90 days.</li>
          </ul></div>
        <div class="card prose"><h2>How it was built</h2>
          <p>Built with the help of AI (Claude Code). I set the goals, designed the logic, the test on the future and the checks, and reviewed and tested the results.</p>
          <p>Source, method and every saved model output: <a href="https://github.com/barinov-web/account-health-radar">github.com/barinov-web/account-health-radar</a>.</p></div>
        <div class="card prose"><h2>Author</h2><p>Dmytro Barinov · <a href="https://www.linkedin.com/in/dmytro-barinov-headpills">LinkedIn</a></p><p class="small faint">Data as of ${fmtDate(meta.today)}. Portfolio case study.</p></div>
      </div>`;
  }

  /* ---------- router ---------- */

  async function route() {
    const h = location.hash.replace(/^#/, "") || "/";
    const parts = h.split("/").filter(Boolean);
    const navKey = { "": "dash", account: "dash", digest: "digest", qbr: "qbr", cases: "cases", case: "cases", alarm: "cases", quality: "quality", about: "about" }[parts[0] || ""];
    document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", a.dataset.nav === navKey));
    hideTip();
    try {
      if (!parts.length) await viewDashboard();
      else if (parts[0] === "account") await viewAccount(parts[1]);
      else if (parts[0] === "digest") await viewDigest();
      else if (parts[0] === "qbr" && parts[1]) await viewQbr(parts[1]);
      else if (parts[0] === "qbr") await viewQbrList();
      else if (parts[0] === "cases") await viewCases();
      else if (parts[0] === "case") await viewCase(parts[1], false);
      else if (parts[0] === "alarm") await viewCase(parts[1], true);
      else if (parts[0] === "quality") await viewQuality();
      else if (parts[0] === "about") await viewAbout();
      else app.innerHTML = `<p>Not found. <a href="#/">Back to accounts</a></p>`;
    } catch (e) {
      app.innerHTML = `<div class="card"><p class="bad">Could not load this page: ${esc(e.message)}</p><p class="small muted" style="margin-top:6px">Run <code>make site</code> to rebuild the demo data.</p></div>`;
    }
    window.scrollTo(0, 0);
  }

  window.addEventListener("hashchange", route);
  route();
})();
