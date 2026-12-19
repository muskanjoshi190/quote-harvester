(() => {
  const $ = (s) => document.querySelector(s);
  const S = { quotes: [], stats: null, q: "", author: "", tag: "", sort: "default",
              shown: 12, since: 0, status: "idle", lastCount: -1, timer: null, spot: null };
  const PAGE_SIZE = 12;

  /* ---------- helpers ---------- */
  const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const initials = (name) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  const regexEsc = (t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

  function toast(msg, kind = "") {
    const el = document.createElement("div");
    el.className = "toast " + kind;
    el.textContent = msg;
    $("#toasts").appendChild(el);
    setTimeout(() => el.remove(), 3200);
  }

  function highlight(text, query) {
    if (!query) return esc(text);
    const re = new RegExp(`(${regexEsc(query)})`, "ig");
    return text.split(re).map((part, i) => (i % 2 ? `<mark>${esc(part)}</mark>` : esc(part))).join("");
  }

  function countUp(el, to) {
    const from = parseInt(el.textContent.replace(/\D/g, "")) || 0;
    if (from === to || matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = to; return; }
    const t0 = performance.now(), dur = 600;
    const step = (now) => {
      const p = Math.min(1, (now - t0) / dur);
      el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  async function api(path, opts) {
    const res = await fetch(path, opts);
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || res.statusText);
    return res.json();
  }

  /* ---------- status + terminal ---------- */
  const STATUS_TEXT = { idle: "Ready", running: "Scraping", done: "Finished", stopped: "Stopped", error: "Error" };

  function setStatus(st) {
    S.status = st.status;
    const pill = $("#statusPill");
    pill.dataset.state = st.status;
    $("#statusText").textContent = STATUS_TEXT[st.status] || st.status;
    const running = st.status === "running";
    $("#startBtn").disabled = running;
    $("#stopBtn").disabled = !running;
    $("#pages").disabled = running;
    $("#delay").disabled = running;

    const bar = $("#bar");
    const est = st.max_pages || 10;
    bar.classList.toggle("indeterminate", running && st.page === 0);
    if (running && st.page > 0) bar.style.width = Math.min(95, (st.page / est) * 100) + "%";
    else if (!running) bar.style.width = st.count > 0 && st.status !== "error" ? "100%" : "0%";

    let label = "Waiting to start";
    if (running) label = st.page ? `Page ${st.page}${st.max_pages ? " of " + st.max_pages : ""}` : "Connecting";
    else if (st.status === "done") label = "Finished";
    else if (st.status === "stopped") label = "Stopped early, partial results kept";
    else if (st.status === "error") label = st.error || "Something went wrong";
    $("#progressText").textContent = label;
    $("#progressCount").textContent = plural(st.count, "quote");
  }

  function addLogs(logs) {
    if (!logs.length) return;
    const term = $("#terminal");
    if (S.since === 0) term.innerHTML = "";
    for (const l of logs) {
      const div = document.createElement("div");
      div.className = "line" + (/^Error|^Unexpected/.test(l.m) ? " err" : /^Saved|Finished/.test(l.m) ? " ok" : "");
      div.innerHTML = `<time>${esc(l.t)}</time>${esc(l.m)}`;
      term.appendChild(div);
      S.since = l.i;
    }
    term.scrollTop = term.scrollHeight;
  }

  async function poll() {
    try {
      const st = await api("/api/status?since=" + S.since);
      addLogs(st.logs);
      setStatus(st);
      if (st.count !== S.lastCount) { S.lastCount = st.count; await loadQuotes(); }
      if (st.status !== "running") {
        clearInterval(S.timer); S.timer = null;
        if (st.status === "done") toast(`Done. ${plural(st.count, "quote")} saved.`, "ok");
        if (st.status === "stopped") toast("Scraping stopped. Partial results kept.");
        if (st.status === "error") toast(st.error || "Scraping failed", "err");
      }
    } catch (e) { /* server busy, try again on next tick */ }
  }

  function startPolling() { if (!S.timer) S.timer = setInterval(poll, 800); }

  async function start() {
    const pages = $("#pages").value;
    try {
      await api("/api/start", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pages: pages === "all" ? null : Number(pages), delay: Number($("#delay").value) }) });
    } catch (e) { toast(e.message, "err"); return; }
    S.since = 0; S.lastCount = -1; S.q = ""; S.author = ""; S.tag = ""; $("#search").value = "";
    $("#terminal").innerHTML = '<div class="line dim">Starting...</div>';
    startPolling(); poll();
  }

  /* ---------- data + rendering ---------- */
  async function loadQuotes() {
    const data = await api("/api/quotes");
    S.quotes = data.quotes; S.stats = data.stats;
    renderAll();
  }

  function renderAll() {
    renderStats(); renderInsights(); renderAuthorSelect(); renderSpotlight(false); renderGrid();
    document.querySelectorAll("[data-export]").forEach((a) => a.setAttribute("aria-disabled", S.quotes.length ? "false" : "true"));
    $("#shuffleBtn").disabled = !S.quotes.length;
  }

  function renderStats() {
    const s = S.stats || { total: 0, unique_authors: 0, unique_tags: 0, top_author: null };
    countUp($("#sTotal"), s.total); countUp($("#sAuthors"), s.unique_authors); countUp($("#sTags"), s.unique_tags);
    $("#sTop").textContent = s.top_author ? s.top_author[0] : "None yet";
    $("#sTopLabel").textContent = s.top_author ? `Most quoted author, ${plural(s.top_author[1], "quote")}` : "Most quoted author";
  }

  function renderInsights() {
    const s = S.stats;
    const bars = $("#authorBars"), cloud = $("#tagCloud");
    if (!s || !s.total) {
      bars.innerHTML = '<p class="empty-note">Author rankings appear after your first scrape.</p>';
      cloud.innerHTML = '<p class="empty-note">Tags appear after your first scrape.</p>';
      return;
    }
    const max = s.top_authors[0][1];
    bars.innerHTML = s.top_authors.map(([name, n]) => `
      <button class="bar-row" data-author="${esc(name)}" title="Show quotes by ${esc(name)}">
        <span class="bar-name">${esc(name)}</span>
        <span class="bar-track"><span class="bar-fill" data-w="${(n / max) * 100}"></span></span>
        <span class="bar-num">${n}</span>
      </button>`).join("");
    requestAnimationFrame(() => bars.querySelectorAll(".bar-fill").forEach((b) => (b.style.width = b.dataset.w + "%")));
    cloud.innerHTML = s.top_tags.map(([t, n]) =>
      `<button class="tag ${S.tag === t ? "on" : ""}" data-tag="${esc(t)}">${esc(t)}<small>${n}</small></button>`).join("");
  }

  function renderAuthorSelect() {
    const sel = $("#authorSel");
    const counts = {};
    S.quotes.forEach((q) => (counts[q.author] = (counts[q.author] || 0) + 1));
    const names = Object.keys(counts).sort((a, b) => a.localeCompare(b));
    sel.innerHTML = '<option value="">All authors</option>' +
      names.map((n) => `<option value="${esc(n)}">${esc(n)} (${counts[n]})</option>`).join("");
    sel.value = names.includes(S.author) ? S.author : "";
  }

  function renderSpotlight(shuffle) {
    const body = $("#spotBody"), meta = $("#spotMeta");
    if (!S.quotes.length) {
      S.spot = null;
      body.innerHTML = '<p class="spot-empty">Your quotes will show up here, one at a time. Press Start scraping to collect them.</p>';
      meta.textContent = "";
      return;
    }
    if (shuffle || !S.spot || !S.quotes.includes(S.spot)) {
      let q;
      do { q = S.quotes[Math.floor(Math.random() * S.quotes.length)]; } while (q === S.spot && S.quotes.length > 1);
      S.spot = q;
    } else return;
    const q = S.spot;
    body.className = "spot-body fade";
    body.innerHTML = `<blockquote class="spot-quote">${esc(q.text)}</blockquote>
      <div class="spot-author"><span class="avatar">${esc(initials(q.author))}</span>
      <div>${esc(q.author)}<small>${q.tags.slice(0, 3).map(esc).join(", ")}</small></div></div>`;
    meta.textContent = `From page ${q.page}`;
    void body.offsetWidth;
  }

  function filtered() {
    let list = S.quotes.slice();
    const q = S.q.trim().toLowerCase();
    if (q) list = list.filter((x) => x.text.toLowerCase().includes(q) || x.author.toLowerCase().includes(q));
    if (S.author) list = list.filter((x) => x.author === S.author);
    if (S.tag) list = list.filter((x) => x.tags.includes(S.tag));
    if (S.sort === "author") list.sort((a, b) => a.author.localeCompare(b.author));
    if (S.sort === "short") list.sort((a, b) => a.text.length - b.text.length);
    if (S.sort === "long") list.sort((a, b) => b.text.length - a.text.length);
    return list;
  }

  function renderFilters() {
    const out = [];
    if (S.author) out.push(`<button class="chip" data-clear="author">Author: ${esc(S.author)} <span>&times;</span></button>`);
    if (S.tag) out.push(`<button class="chip" data-clear="tag">Tag: ${esc(S.tag)} <span>&times;</span></button>`);
    $("#activeFilters").innerHTML = out.join("");
  }

  function renderGrid() {
    const grid = $("#grid"), list = filtered();
    renderFilters();
    $("#resultCount").textContent = S.quotes.length ? `${list.length} of ${S.quotes.length}` : "";
    if (!S.quotes.length) {
      grid.innerHTML = `<div class="state"><h3>No quotes yet</h3>
        <p>Start a scrape and the quotes will appear here, ready to search and filter.</p>
        <button class="btn primary" id="emptyStart">Start scraping</button></div>`;
      $("#moreBtn").hidden = true; return;
    }
    if (!list.length) {
      grid.innerHTML = `<div class="state"><h3>No quotes match</h3><p>Try a different word or remove a filter.</p>
        <button class="btn ghost" id="resetFilters">Clear all filters</button></div>`;
      $("#moreBtn").hidden = true; return;
    }
    grid.innerHTML = list.slice(0, S.shown).map((q, i) => `
      <article class="card">
        <q>${highlight(q.text, S.q.trim())}</q>
        <div class="card-tags">${q.tags.map((t) => `<button class="tag ${S.tag === t ? "on" : ""}" data-tag="${esc(t)}">${esc(t)}</button>`).join("")}</div>
        <div class="card-foot">
          <span class="avatar">${esc(initials(q.author))}</span>
          <div class="who">
            ${q.author_url ? `<a href="${esc(q.author_url)}" target="_blank" rel="noopener" data-author="${esc(q.author)}">${highlight(q.author, S.q.trim())}</a>` : `<span>${highlight(q.author, S.q.trim())}</span>`}
          </div>
          <button class="copy" data-copy="${S.quotes.indexOf(q)}" aria-label="Copy quote" title="Copy quote">
            <svg viewBox="0 0 20 20" width="15" height="15"><path d="M7 3h8a2 2 0 012 2v8h-1.500V5a.5.5 0 00-.5-.5H7V3zM4 6h8a2 2 0 012 2v8a2 2 0 01-2 2H4a2 2 0 01-2-2V8a2 2 0 012-2zm0 1.500a.5.5 0 00-.5.5v8a.5.5 0 00.5.5h8a.5.5 0 00.5-.5V8a.5.5 0 00-.5-.5H4z" fill="currentColor"/></svg>
          </button>
        </div>
      </article>`).join("");
    const more = $("#moreBtn");
    more.hidden = list.length <= S.shown;
    more.textContent = `Show more quotes (${list.length - S.shown} left)`;
  }

  function resetShown() { S.shown = PAGE_SIZE; }
  function goExplorer() { $("#explorer").scrollIntoView({ behavior: "smooth", block: "start" }); }

  /* ---------- events ---------- */
  document.addEventListener("click", async (e) => {
    const t = e.target.closest("button, a");
    if (!t) return;
    if (t.matches("[data-export]") && t.getAttribute("aria-disabled") === "true") {
      e.preventDefault(); toast("Nothing to download yet. Run a scrape first.", "err"); return;
    }
    if (t.dataset.tag !== undefined) {
      S.tag = S.tag === t.dataset.tag ? "" : t.dataset.tag; resetShown(); renderInsights(); renderGrid();
      if (S.tag && !t.closest("#grid")) goExplorer();
    } else if (t.matches(".bar-row")) {
      S.author = t.dataset.author; $("#authorSel").value = S.author; resetShown(); renderGrid(); goExplorer();
    } else if (t.dataset.clear) {
      S[t.dataset.clear] = ""; if (t.dataset.clear === "author") $("#authorSel").value = "";
      resetShown(); renderInsights(); renderGrid();
    } else if (t.dataset.copy !== undefined) {
      const q = S.quotes[Number(t.dataset.copy)];
      const text = `\u201c${q.text}\u201d - ${q.author}`;
      try { await navigator.clipboard.writeText(text); toast("Quote copied", "ok"); }
      catch { const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); toast("Quote copied", "ok"); }
    } else if (t.id === "emptyStart") { start(); }
    else if (t.id === "resetFilters") {
      S.q = S.author = S.tag = ""; $("#search").value = ""; $("#authorSel").value = ""; resetShown(); renderInsights(); renderGrid();
    }
  });

  $("#startBtn").addEventListener("click", start);
  $("#stopBtn").addEventListener("click", async () => { await api("/api/stop", { method: "POST" }); toast("Stopping after the current page..."); });
  $("#shuffleBtn").addEventListener("click", () => renderSpotlight(true));
  $("#moreBtn").addEventListener("click", () => { S.shown += PAGE_SIZE; renderGrid(); });
  $("#delay").addEventListener("input", (e) => ($("#delayVal").textContent = Number(e.target.value).toFixed(1) + "s"));
  $("#authorSel").addEventListener("change", (e) => { S.author = e.target.value; resetShown(); renderGrid(); });
  $("#sortSel").addEventListener("change", (e) => { S.sort = e.target.value; resetShown(); renderGrid(); });
  let debounce;
  $("#search").addEventListener("input", (e) => {
    clearTimeout(debounce);
    debounce = setTimeout(() => { S.q = e.target.value; resetShown(); renderGrid(); }, 150);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); $("#search").focus(); }
  });

  /* ---------- boot ---------- */
  (async function init() {
    renderAll();
    try {
      const st = await api("/api/status");
      S.lastCount = st.count; addLogs(st.logs); setStatus(st);
      await loadQuotes();
      if (st.status === "running") startPolling();
      else if (st.count > 0) $("#terminal").innerHTML = '<div class="line ok">Loaded your previously saved quotes.</div>';
    } catch (e) { toast("Cannot reach the server. Is app.py still running?", "err"); }
  })();
})();
