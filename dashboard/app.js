// Job Hunt dashboard - vanilla JS, no dependencies, talks to the local jobhunt server.
const TRACK_COLORS = { ai: "var(--s1)", fullstack: "var(--s2)", sde: "var(--s3)", intern: "var(--s4)" };
const REPLY_COLORS = { High: "var(--good)", Medium: "var(--warn)", Low: "var(--serious)" };
const STATUS_ORDER = ["new", "shortlisted", "tailored", "applied", "assessment", "interview", "offer", "rejected", "ghosted", "archived"];
const IN_PROGRESS = new Set(["shortlisted", "tailored", "applied", "assessment", "interview", "offer"]);
const LOC_LABEL = { "india": "India", "india-remote": "India · remote", "remote-global": "Remote · worldwide", "remote-unclear": "Remote · check country" };

let JOBS = [], STATS = null, PROFILE = { tracks: {}, statuses: STATUS_ORDER };
let view = "todo", sortKey = "fit", sortAsc = false;

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fitOf = (j) => (j.claude_fit ?? j.fit ?? 0);
const payOf = (j) => j.salary_max_lpa ?? null;
const today = () => new Date().toISOString().slice(0, 10);

async function load() {
  const [jobs, stats, profile] = await Promise.all([
    fetch("/api/jobs").then((r) => r.json()),
    fetch("/api/stats").then((r) => r.json()),
    fetch("/api/profile").then((r) => r.json()).catch(() => PROFILE),
  ]);
  JOBS = jobs; STATS = stats; PROFILE = profile;
  $("#who").textContent = profile.name ? `· ${profile.name}` : "";
  const lr = stats.last_run;
  $("#lastrun").textContent = lr ? `Last fetch ${lr.date} ${lr.time} · ${lr.scanned} scanned · ${Object.keys(lr.by_source || {}).length} sources` : "No fetch yet - run: python -m jobhunt fetch";
  fillSelects();
  renderTiles(); renderPerDay(); renderBars(); renderTable();
}

function fillSelects() {
  const tr = $("#f-track");
  if (tr.options.length === 1) {
    for (const [k, v] of Object.entries(PROFILE.tracks || {})) tr.add(new Option(v, k));
    const st = $("#f-status");
    for (const s of PROFILE.statuses || STATUS_ORDER) st.add(new Option(s[0].toUpperCase() + s.slice(1), s));
    const src = $("#f-src");
    const names = [...new Set(JOBS.map(srcGroup))].sort();
    for (const n of names) src.add(new Option(n, n));
  }
}
const srcGroup = (j) => (j.source || "?").endsWith(" careers") ? "Company careers" : (j.source || "?");

// ---------- tiles
function renderTiles() {
  const s = STATS;
  const tiles = [
    ["New today", s.new_today, `${s.total} found overall`],
    ["Active matches", s.active, `avg fit ${s.avg_fit}`],
    ["Strong fits", s.strong, "fit 80+"],
    ["Tailored resumes", s.tailored, "ready to send"],
    ["Applied", s.applied, s.responses ? `${s.responses} replies` : "no replies yet"],
    ["Interviews", s.interviews, s.applied ? `${s.response_rate}% reply rate` : "track replies here", s.interviews > 0],
  ];
  $("#tiles").innerHTML = tiles.map(([l, v, sub, up]) =>
    `<div class="tile"><div class="label">${l}</div><div class="value">${v ?? 0}</div><div class="sub ${up ? "up" : ""}">${esc(sub)}</div></div>`).join("");
}

// ---------- per-day bar chart (SVG, hover tooltip)
function renderPerDay() {
  const data = STATS.per_day;
  const el = $("#perday");
  const W = el.clientWidth || 600, H = 170, padL = 28, padB = 20, padT = 8;
  const max = Math.max(4, ...data.map((d) => d.count));
  const nice = Math.ceil(max / 4) * 4;
  const bw = (W - padL) / data.length;
  const y = (v) => padT + (H - padT - padB) * (1 - v / nice);
  let g = "";
  for (let i = 0; i <= 4; i++) {
    const v = (nice / 4) * i, yy = y(v);
    g += `<line class="${i ? "gridline" : "base"}" x1="${padL}" x2="${W}" y1="${yy}" y2="${yy}"/><text x="${padL - 6}" y="${yy + 4}" text-anchor="end">${v}</text>`;
  }
  data.forEach((d, i) => {
    const x = padL + i * bw + 1, w = Math.max(2, bw - 2), h = y(0) - y(d.count);
    const r = Math.min(4, w / 2, h);
    const path = h > 0 ? `M${x},${y(0)} V${y(d.count) + r} Q${x},${y(d.count)} ${x + r},${y(d.count)} H${x + w - r} Q${x + w},${y(d.count)} ${x + w},${y(d.count) + r} V${y(0)} Z` : "";
    const label = new Date(d.date + "T00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" });
    g += `<g data-tip="${esc(label)}: ${d.count} new"><rect class="hit" x="${x - 1}" y="${padT}" width="${bw}" height="${H - padT - padB}"/>${path ? `<path class="bar" d="${path}"/>` : ""}</g>`;
    if (i % 5 === 4 || i === data.length - 1) g += `<text x="${x + w / 2}" y="${H - 4}" text-anchor="middle">${esc(label)}</text>`;
  });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="New matching jobs per day, last 30 days">${g}</svg>`;
}

// ---------- horizontal bar lists
function hbars(el, entries, colorFn, labelFn = (k) => k) {
  const max = Math.max(1, ...entries.map(([, v]) => v));
  el.innerHTML = entries.length ? entries.map(([k, v]) =>
    `<div class="hbar" data-tip="${esc(labelFn(k))}: ${v}"><span class="name">${esc(labelFn(k))}</span>` +
    `<span class="track"><span class="fill" style="width:${(100 * v) / max}%;background:${colorFn(k)}"></span></span><span class="v">${v}</span></div>`).join("")
    : `<p class="muted small">Nothing yet.</p>`;
}

function renderBars() {
  const st = STATS.by_status || {};
  hbars($("#pipeline"), STATUS_ORDER.filter((s) => st[s]).map((s) => [s, st[s]]), () => "var(--s1)", (k) => k[0].toUpperCase() + k.slice(1));
  const tr = STATS.by_track || {};
  hbars($("#tracks"), Object.keys(TRACK_COLORS).filter((k) => tr[k]).map((k) => [k, tr[k]]), (k) => TRACK_COLORS[k], (k) => PROFILE.tracks?.[k] || k);
  const rp = STATS.by_reply || {};
  hbars($("#replies"), ["High", "Medium", "Low"].map((k) => [k, rp[k] || 0]), (k) => REPLY_COLORS[k], (k) => `${k} chance`);
  const src = Object.entries(STATS.by_source || {}).sort((a, b) => b[1] - a[1]).slice(0, 7);
  hbars($("#sources"), src, () => "var(--s1)");
}

// ---------- table
function filtered() {
  const q = $("#q").value.trim().toLowerCase();
  const tr = $("#f-track").value, loc = $("#f-loc").value, st = $("#f-status").value, src = $("#f-src").value;
  const minFit = +$("#f-fit").value, payOnly = $("#f-pay").checked, todayOnly = $("#f-today").checked;
  return JOBS.filter((j) => {
    if (view === "todo" && !["new", "shortlisted", "tailored"].includes(j.status)) return false;
    if (view === "pipeline" && !IN_PROGRESS.has(j.status)) return false;
    if (view !== "all" && j.status === "archived") return false;
    if (tr && j.track !== tr) return false;
    if (loc && j.location_bucket !== loc) return false;
    if (st && j.status !== st) return false;
    if (src && srcGroup(j) !== src) return false;
    if (fitOf(j) < minFit && view === "todo") return false;
    if (payOnly && payOf(j) == null) return false;
    if (todayOnly && j.first_seen !== today()) return false;
    if (q) {
      const hay = `${j.title} ${j.company} ${j.location} ${(j.matched_skills || []).join(" ")} ${j.source}`.toLowerCase();
      if (!q.split(/\s+/).every((w) => hay.includes(w))) return false;
    }
    return true;
  });
}

function sortVal(j, k) {
  if (k === "fit") return fitOf(j);
  if (k === "reply") return j.reply ?? 0;
  if (k === "pay") return payOf(j) ?? -1;
  return (j[k] ?? "").toString().toLowerCase();
}

function renderTable() {
  const rows = filtered().sort((a, b) => {
    const x = sortVal(a, sortKey), y = sortVal(b, sortKey);
    return (x < y ? -1 : x > y ? 1 : 0) * (sortAsc ? 1 : -1) || fitOf(b) - fitOf(a);
  });
  $("#count").textContent = `· ${rows.length}`;
  $("#empty").hidden = rows.length > 0;
  $("#tbl tbody").innerHTML = rows.map((j) => {
    const f = fitOf(j);
    const fc = f >= 80 ? "var(--s1)" : f >= 65 ? "var(--s7)" : "var(--axis)";
    const pay = payOf(j) != null ? `${j.salary_min_lpa === j.salary_max_lpa ? "" : j.salary_min_lpa + "–"}${j.salary_max_lpa}` :
      `<span class="muted" title="${j.pay_status === "good-payer" ? "Not listed; company usually pays well" : "Not listed"}">${j.pay_status === "good-payer" ? "★ n/l" : "n/l"}</span>`;
    const opts = STATUS_ORDER.map((s) => `<option value="${s}" ${s === j.status ? "selected" : ""}>${s}</option>`).join("");
    return `<tr data-id="${j.id}">
      <td class="num"><span class="fit" title="${j.claude_fit != null ? "Reviewed by Claude" : "Auto score"}">${f}${j.claude_fit != null ? "✓" : ""}<i style="--w:${f}%;--c:${fc}"></i></span></td>
      <td class="num"><span class="reply" style="--c:${REPLY_COLORS[j.reply_label] || "var(--axis)"}" data-tip="${esc((j.reply_reasons || []).join(" · ") || "")}">${j.reply ?? "–"}%</span></td>
      <td class="role"><b>${esc(j.title)}${j.first_seen === today() ? '<span class="new-pill">new</span>' : ""}</b><span>${esc(j.company)} · ${esc(srcGroup(j))}</span></td>
      <td><span class="tag" style="--c:${TRACK_COLORS[j.track] || "var(--axis)"}">${esc(PROFILE.tracks?.[j.track] || j.track || "")}</span></td>
      <td class="small">${esc(LOC_LABEL[j.location_bucket] || "")}<br><span class="muted">${esc((j.location || "").slice(0, 34))}</span></td>
      <td class="num">${pay}</td>
      <td class="small muted">${esc(j.first_seen || "")}</td>
      <td><select class="status-sel" aria-label="Status">${opts}</select></td>
      <td><a class="icon-btn" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open ↗</a>${j.resume_pdf ? ` <a class="icon-btn" href="/files/${esc(j.resume_pdf.replace(/^output\//, ""))}" target="_blank">CV</a>` : ""}</td>
    </tr>`;
  }).join("");
}

async function save(id, patch) {
  const r = await fetch(`/api/jobs/${id}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(patch) });
  if (!r.ok) { alert("Could not save - is the server still running?"); return; }
  const { job } = await r.json();
  const i = JOBS.findIndex((j) => j.id === id);
  JOBS[i] = { ...JOBS[i], ...job };
  STATS = await fetch("/api/stats").then((x) => x.json());
  renderTiles(); renderBars(); renderTable();
}

// ---------- drawer
function openDrawer(id) {
  const j = JOBS.find((x) => x.id === id);
  if (!j) return;
  const chips = (arr, cls = "") => (arr || []).map((s) => `<span class="chip ${cls}">${esc(s)}</span>`).join("") || '<span class="muted small">-</span>';
  $("#drawer-body").innerHTML = `
    <h3>${esc(j.title)}</h3><div class="co">${esc(j.company)} · ${esc(j.location || "")}</div>
    <div class="actions">
      <a class="btn" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open posting ↗</a>
      ${j.resume_pdf ? `<a class="btn ghost" href="/files/${esc(j.resume_pdf.replace(/^output\//, ""))}" target="_blank">Tailored resume</a>` : ""}
      ${j.cover_pdf ? `<a class="btn ghost" href="/files/${esc(j.cover_pdf.replace(/^output\//, ""))}" target="_blank">Cover letter</a>` : ""}
    </div>
    ${j.resume_pdf ? "" : `<p class="muted small">No tailored resume yet. In Claude: <code>/job-hunt tailor ${esc(j.id)}</code></p>`}
    <div class="kv">
      <div>Fit</div><div><b>${fitOf(j)}</b>${j.claude_fit != null ? ` (Claude) · auto ${j.fit}` : " (auto)"}</div>
      <div>Reply chance</div><div><b>${j.reply ?? "–"}%</b> ${esc(j.reply_label || "")}</div>
      <div>Pay</div><div>${esc(j.salary_text || (j.pay_status === "good-payer" ? "Not listed (company usually pays well)" : "Not listed"))}</div>
      <div>Experience asked</div><div>${j.years_required != null ? esc(j.years_required) + " yrs" : "Not stated"}</div>
      <div>Posted</div><div>${esc(j.posted_at || "unknown")} · found ${esc(j.first_seen)}</div>
      <div>Source</div><div>${esc((j.sources || [j.source]).join(", "))}</div>
      <div>Status</div><div>${esc(j.status)}${j.applied_on ? " · applied " + esc(j.applied_on) : ""}</div>
    </div>
    ${j.claude_notes ? `<h4>Claude's take</h4><div class="note">${esc(j.claude_notes)}</div>` : ""}
    <h4>Why this score</h4><div class="small">${esc((j.reasons || []).join(" · "))}</div>
    <h4>Reply chance factors</h4><div class="small">${esc((j.reply_reasons || []).join(" · ") || "-")}</div>
    <h4>Skills you match</h4><div class="chips">${chips(j.matched_skills)}</div>
    <h4>Gaps</h4><div class="chips">${chips(j.missing_skills, "miss")}</div>
    <h4>Notes</h4><textarea id="notes" placeholder="Recruiter name, referral, interview dates…">${esc(j.notes || "")}</textarea>
    <h4>Posting extract</h4><div class="snippet">${esc(j.snippet || "No description stored.")}</div>`;
  $("#notes").addEventListener("change", (e) => save(id, { notes: e.target.value }));
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
}
function closeDrawer() { $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); }

// ---------- events
document.addEventListener("input", (e) => {
  if (e.target.closest(".filters")) { if (e.target.id === "f-fit") $("#f-fit-v").textContent = e.target.value; renderTable(); }
});
document.addEventListener("change", (e) => {
  if (e.target.classList.contains("status-sel")) save(e.target.closest("tr").dataset.id, { status: e.target.value });
});
document.addEventListener("click", (e) => {
  const th = e.target.closest("th[data-sort]");
  if (th) {
    const k = th.dataset.sort;
    sortAsc = sortKey === k ? !sortAsc : ["title", "track", "location"].includes(k);
    sortKey = k;
    document.querySelectorAll("th").forEach((t) => t.classList.remove("sorted", "asc"));
    th.classList.add("sorted"); if (sortAsc) th.classList.add("asc");
    return renderTable();
  }
  const vb = e.target.closest(".views button");
  if (vb) { view = vb.dataset.view; document.querySelectorAll(".views button").forEach((b) => b.classList.toggle("on", b === vb)); return renderTable(); }
  if (e.target.closest(".drawer .close")) return closeDrawer();
  const tr = e.target.closest("tbody tr");
  if (tr && !e.target.closest("select,a")) return openDrawer(tr.dataset.id);
  if (!e.target.closest(".drawer") && $("#drawer").classList.contains("open")) closeDrawer();
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

const tip = $("#tip");
document.addEventListener("mousemove", (e) => {
  const t = e.target.closest("[data-tip]");
  if (t && t.dataset.tip) {
    tip.textContent = t.dataset.tip; tip.classList.add("on");
    const x = Math.min(e.clientX + 12, innerWidth - tip.offsetWidth - 8);
    tip.style.left = x + "px"; tip.style.top = e.clientY + 14 + "px";
  } else tip.classList.remove("on");
});
addEventListener("resize", () => STATS && renderPerDay());

load().catch((err) => { $("#lastrun").textContent = "Could not reach the jobhunt server. Start it with: python -m jobhunt serve"; console.error(err); });
