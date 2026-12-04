/* Ruta Crítica (CPM) — interfaz. Los cálculos y el diagrama los hace Python en /api/cpm. */
(() => {
  "use strict";

  const API = "/api/cpm";
  const STORE_KEY = "cpm-tabla-v1";
  const COLS = ["id", "desc", "preds", "dur"];

  const EXAMPLES = [
    { unit: "semanas", rows: [
      ["A", "Investigación de mercado", "", 1],
      ["B", "Desarrollo del diseño", "A", 3],
      ["C", "Ingeniería básica y de detalle", "A", 7],
      ["D", "Construcción y prueba del prototipo", "B", 5],
      ["E", "Pruebas de mercado y publicidad", "B", 8],
      ["F", "Determinación de costos y pronósticos", "C, D", 4],
      ["G", "Reporte final", "E, F", 1],
    ]},
    { unit: "semanas", rows: [
      ["A", "Preparar planos arquitectónicos", "", 5],
      ["B", "Identificar nuevos arrendatarios potenciales", "", 6],
      ["C", "Elaborar folletos informativos para los arrendatarios", "A", 4],
      ["D", "Seleccionar contratista", "A", 3],
      ["E", "Preparar permisos de construcción", "A", 1],
      ["F", "Obtener aprobación para los permisos de construcción", "E", 4],
      ["G", "Realizar la construcción", "D, F", 14],
      ["H", "Finalizar contratos con arrendatarios", "B, C", 12],
      ["I", "Mudanza de los arrendatarios", "G, H", 2],
    ]},
    { unit: "días", rows: [
      ["A", "Diseño", "", 2],
      ["B", "Compra de material", "", 3],
      ["C", "Planos eléctricos", "A", 2],
      ["D", "Armado de estructura", "A, B", 4],
      ["E", "Instalación", "C, D", 1],
      ["F", "Pintura", "A, B", 4],
    ]},
  ];

  // ───────────── estado ─────────────
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  let rows = [];
  let unit = "semanas";
  let lastResult = null;
  let selectedPath = null;
  let solveTimer = null;
  let reqId = 0;

  const tbody = $("#tblInput tbody");
  const unitSel = $("#unit");

  function fmt(x) {
    if (x === null || x === undefined || Number.isNaN(x)) return "";
    if (Math.abs(x - Math.round(x)) < 1e-9) return String(Math.round(x));
    return String(parseFloat(x.toFixed(2)));
  }
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const blank = () => ({ id: "", desc: "", preds: "", dur: "" });

  function save() {
    try { localStorage.setItem(STORE_KEY, JSON.stringify({ rows, unit })); } catch (_) { /* sin storage */ }
  }
  function load() {
    try {
      const d = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
      if (d && Array.isArray(d.rows) && d.rows.length) { rows = d.rows; unit = d.unit || unit; return true; }
    } catch (_) { /* nada */ }
    return false;
  }

  // ───────────── tabla de captura ─────────────
  function renderTable(focus) {
    tbody.innerHTML = "";
    rows.forEach((r, i) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><input data-r="${i}" data-c="id" value="${esc(r.id)}" placeholder="A" maxlength="12" autocomplete="off"></td>
        <td><input data-r="${i}" data-c="desc" value="${esc(r.desc)}" placeholder="Descripción de la actividad" autocomplete="off"></td>
        <td><input data-r="${i}" data-c="preds" value="${esc(r.preds)}" placeholder="—" autocomplete="off"></td>
        <td><input data-r="${i}" data-c="dur" value="${esc(r.dur)}" placeholder="0" inputmode="decimal" autocomplete="off"></td>
        <td><button class="del" data-del="${i}" title="Eliminar renglón" aria-label="Eliminar">✕</button></td>`;
      tbody.appendChild(tr);
    });
    unitSel.value = unit;
    if (focus) {
      const el = $(`input[data-r="${focus[0]}"][data-c="${focus[1]}"]`, tbody);
      if (el) { el.focus(); el.select(); }
    }
    validateLocal();
  }

  function nextLetter() {
    const used = new Set(rows.map((r) => String(r.id).trim().toUpperCase()));
    for (let i = 0; i < 26 * 27; i++) {
      const s = i < 26 ? String.fromCharCode(65 + i) : String.fromCharCode(64 + Math.floor(i / 26)) + String.fromCharCode(65 + (i % 26));
      if (!used.has(s)) return s;
    }
    return "";
  }

  function addRow(focusCol = "desc") {
    rows.push({ ...blank(), id: nextLetter() });
    renderTable([rows.length - 1, focusCol]);
    save();
  }

  function validateLocal() {
    const ids = new Set();
    const dup = new Set();
    rows.forEach((r) => { const id = String(r.id).trim().toUpperCase(); if (id) { if (ids.has(id)) dup.add(id); ids.add(id); } });
    $$("input", tbody).forEach((inp) => {
      const r = rows[+inp.dataset.r]; const c = inp.dataset.c; let bad = false;
      if (c === "id") bad = dup.has(String(r.id).trim().toUpperCase());
      if (c === "dur" && String(r.dur).trim() !== "") bad = !(Number(String(r.dur).replace(",", ".")) >= 0);
      if (c === "preds") {
        const toks = String(r.preds).split(/[,;\s]+/).map((t) => t.trim().toUpperCase()).filter((t) => t && !["-", "—", "–", "/"].includes(t));
        bad = toks.some((t) => !ids.has(t) || t === String(r.id).trim().toUpperCase());
      }
      inp.classList.toggle("bad", bad);
    });
  }

  tbody.addEventListener("input", (e) => {
    const inp = e.target; if (!inp.dataset.c) return;
    let v = inp.value;
    if (inp.dataset.c === "id") { v = v.toUpperCase().replace(/\s+/g, ""); if (v !== inp.value) inp.value = v; }
    if (inp.dataset.c === "preds") { const up = v.toUpperCase(); if (up !== v) { const p = inp.selectionStart; inp.value = up; inp.setSelectionRange(p, p); v = up; } }
    rows[+inp.dataset.r][inp.dataset.c] = v;
    validateLocal(); save(); scheduleSolve();
  });

  tbody.addEventListener("click", (e) => {
    const b = e.target.closest("[data-del]"); if (!b) return;
    rows.splice(+b.dataset.del, 1);
    if (!rows.length) rows.push({ ...blank(), id: "A" });
    renderTable(); save(); scheduleSolve();
  });

  tbody.addEventListener("keydown", (e) => {
    const inp = e.target; if (!inp.dataset.c) return;
    const r = +inp.dataset.r, c = inp.dataset.c;
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); solve(); return; }
    if (e.key === "Enter") {
      e.preventDefault();
      if (r === rows.length - 1) addRow(c === "id" ? "desc" : c);
      else { const n = $(`input[data-r="${r + 1}"][data-c="${c}"]`, tbody); n && (n.focus(), n.select()); }
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      const n = $(`input[data-r="${r + (e.key === "ArrowDown" ? 1 : -1)}"][data-c="${c}"]`, tbody);
      if (n) { e.preventDefault(); n.focus(); n.select(); }
    }
  });

  // pegar desde Excel / Sheets (varias celdas)
  tbody.addEventListener("paste", (e) => {
    const inp = e.target; if (!inp.dataset.c) return;
    const text = (e.clipboardData || window.clipboardData).getData("text");
    if (!/[\t\n]/.test(text.trim())) return;
    e.preventDefault();
    let grid = text.replace(/\r/g, "").split("\n").filter((l) => l.trim() !== "").map((l) => l.split("\t"));
    if (grid.length && /activ/i.test(grid[0][0] || "")) grid = grid.slice(1);
    const r0 = +inp.dataset.r, c0 = COLS.indexOf(inp.dataset.c);
    grid.forEach((cells, k) => {
      const ri = r0 + k; while (rows.length <= ri) rows.push(blank());
      cells.forEach((val, j) => { const col = COLS[c0 + j]; if (col) rows[ri][col] = col === "id" ? val.trim().toUpperCase() : val.trim(); });
    });
    renderTable(); save(); scheduleSolve();
  });

  unitSel.addEventListener("change", () => { unit = unitSel.value; save(); if (lastResult) solve(); });
  $("#btnAdd").addEventListener("click", () => addRow("desc"));
  $("#btnClear").addEventListener("click", () => {
    if (!confirm("¿Borrar toda la tabla?")) return;
    rows = [{ ...blank(), id: "A" }]; renderTable([0, "desc"]); save(); showResults(null); $("#msgs").innerHTML = "";
  });
  $("#btnSolve").addEventListener("click", () => solve());
  document.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); solve(); } });

  // ejemplos
  const exMenu = $("#examplesMenu");
  $("#btnExamples").addEventListener("click", (e) => { e.stopPropagation(); exMenu.hidden = !exMenu.hidden; });
  document.addEventListener("click", () => { exMenu.hidden = true; });
  exMenu.addEventListener("click", (e) => {
    const b = e.target.closest("[data-ex]"); if (!b) return;
    const ex = EXAMPLES[+b.dataset.ex];
    rows = ex.rows.map(([id, desc, preds, dur]) => ({ id, desc, preds, dur: String(dur) }));
    unit = ex.unit; renderTable(); save(); solve();
  });

  // CSV
  function csvCell(v) { v = String(v ?? ""); return /[",\n;]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; }
  $("#btnExport").addEventListener("click", () => {
    const lines = [["Actividad", "Descripción", "Predecesora", "Tiempo"].join(",")]
      .concat(rows.filter((r) => r.id).map((r) => [r.id, r.desc, r.preds, r.dur].map(csvCell).join(",")));
    download(new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" }), "ruta_critica.csv");
  });
  $("#btnImport").addEventListener("click", () => $("#fileCsv").click());
  $("#fileCsv").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    const text = (await f.text()).replace(/^﻿/, "");
    const first = text.split(/\r?\n/)[0] || "";
    const delim = first.includes("\t") ? "\t" : (first.split(";").length > first.split(",").length ? ";" : ",");
    let grid = parseCSV(text, delim).filter((r) => r.some((c) => c.trim() !== ""));
    if (grid.length && /activ/i.test(grid[0][0] || "")) grid = grid.slice(1);
    if (!grid.length) return;
    rows = grid.map((c) => ({ id: (c[0] || "").trim().toUpperCase(), desc: (c[1] || "").trim(), preds: (c[2] || "").trim(), dur: (c[3] || "").trim() }));
    renderTable(); save(); solve(); e.target.value = "";
  });
  function parseCSV(text, d) {
    const out = []; let row = [], cell = "", q = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (q) { if (ch === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += ch; }
      else if (ch === '"') q = true;
      else if (ch === d) { row.push(cell); cell = ""; }
      else if (ch === "\n") { row.push(cell); out.push(row); row = []; cell = ""; }
      else if (ch !== "\r") cell += ch;
    }
    row.push(cell); out.push(row); return out;
  }

  // ───────────── resolver ─────────────
  function scheduleSolve() {
    if (!$("#autoSolve").checked) return;
    clearTimeout(solveTimer);
    solveTimer = setTimeout(() => solve(true), 450);
  }

  async function solve(silent = false) {
    const payload = { unit, activities: rows.map((r) => ({ id: r.id, desc: r.desc, preds: r.preds, dur: r.dur })) };
    const my = ++reqId;
    const btn = $("#btnSolve");
    btn.disabled = true; btn.textContent = "Resolviendo…";
    try {
      const res = await fetch(API, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      let data;
      try { data = await res.json(); } catch (_) { throw new Error("El servidor no respondió con JSON."); }
      if (my !== reqId) return;
      if (!data.ok) {
        showMsgs(data.errors || ["No se pudo resolver."], "err");
        if (!silent) showResults(null);
        else markStale();
        return;
      }
      showMsgs(data.warnings || [], "warn");
      showResults(data);
    } catch (err) {
      if (my !== reqId) return;
      showMsgs([location.protocol === "file:"
        ? "Abriste el archivo directo. Corre «python3 scripts/dev_server.py» y entra a http://localhost:8000"
        : `No se pudo conectar con el servidor de Python (${err.message}).`], "err");
    } finally {
      if (my === reqId) { btn.disabled = false; btn.textContent = "Resolver ruta crítica"; }
    }
  }

  function showMsgs(list, kind) {
    $("#msgs").innerHTML = list.map((m) => `<div class="msg ${kind}">${kind === "err" ? "⚠ " : "ℹ "}${esc(m)}</div>`).join("");
  }
  function markStale() { const r = $("#results"); if (!r.hidden) r.style.opacity = ".45"; }

  // ───────────── resultados ─────────────
  function showResults(d) {
    lastResult = d; selectedPath = null;
    const box = $("#results");
    box.style.opacity = "";
    $("#emptyState").hidden = !!d;
    box.hidden = !d;
    if (!d) return;
    const u = d.unit;
    const crit = d.critical_paths;
    const critTxt = crit.map((c) => `${esc(c.label)} <small>${esc(c.sum)} = ${fmt(c.total)} ${esc(u)}</small>`).join("");
    const nCritActs = d.activities.filter((a) => a.critical).length;
    $("#summary").innerHTML = `
      <div class="kpi main"><div class="k">Duración del proyecto</div><div class="v">${fmt(d.duration)} ${esc(u)}</div></div>
      <div class="kpi route-k"><div class="k">Ruta${crit.length > 1 ? "s" : ""} crítica${crit.length > 1 ? "s" : ""}</div><div class="v r">${critTxt || "—"}</div></div>
      <div class="kpi"><div class="k">Rutas posibles</div><div class="v">${d.paths.length}${d.paths_truncated ? "+" : ""}</div></div>
      <div class="kpi"><div class="k">Actividades críticas</div><div class="v">${nCritActs} / ${d.activities.length}</div></div>`;

    renderDiagram(d);
    renderPaths(d);
    renderSteps(d);
    renderActs(d);
  }

  function stepHTML(t) {
    let h = esc(t)
      .replace(/D_\{(\d+),(\d+)\}/g, (_, a, b) => `D<sub>${a.length > 1 || b.length > 1 ? a + "," + b : a + b}</sub>`)
      .replace(/(TIP|TTT)_(\d+)/g, "<b>$1</b><sub>$2</sub>");
    const k = h.lastIndexOf("= ");
    if (k >= 0) h = h.slice(0, k + 2) + `<span class="res">${h.slice(k + 2)}</span>`;
    return h;
  }
  function renderSteps(d) {
    const critNodes = new Set(d.nodes.filter((n) => n.critical).map((n) => n.num));
    $("#stepsFwd").innerHTML = d.steps.forward.map((s) => `<li class="${critNodes.has(s.node) ? "crit" : ""}">${stepHTML(s.text)}</li>`).join("");
    $("#stepsBwd").innerHTML = d.steps.backward.map((s) => `<li class="${critNodes.has(s.node) ? "crit" : ""}">${stepHTML(s.text)}</li>`).join("");
  }

  function renderPaths(d) {
    const tb = $("#tblPaths tbody");
    tb.innerHTML = d.paths.map((p, i) => `
      <tr data-p="${i}" class="${p.critical ? "crit" : ""}">
        <td>${p.n}</td>
        <td class="route">${esc(p.label)}</td>
        <td>${esc(p.sum)}</td>
        <td><b>${fmt(p.total)}</b> ${esc(d.unit)}</td>
        <td>${fmt(p.slack)}</td>
        <td>${p.critical ? '<span class="badge crit">CRÍTICA</span>' : '<span class="badge ok">no crítica</span>'}</td>
      </tr>`).join("");
  }
  $("#tblPaths tbody").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-p]"); if (!tr || !lastResult) return;
    const i = +tr.dataset.p;
    selectedPath = selectedPath === i ? null : i;
    $$("#tblPaths tbody tr").forEach((r) => r.classList.toggle("sel", +r.dataset.p === selectedPath));
    if (selectedPath === null) clearFocus();
    else { const p = lastResult.paths[i]; focusOn(p.arcs, p.nodes); }
  });

  function renderActs(d) {
    $("#tblActs tbody").innerHTML = d.activities.map((a) => `
      <tr data-arc="${a.arc}" class="${a.critical ? "crit" : ""}">
        <td><b>${esc(a.id)}</b></td><td>(${a.i}, ${a.j})</td><td>${fmt(a.dur)}</td>
        <td>${fmt(a.ip)}</td><td>${fmt(a.tp)}</td><td>${fmt(a.it)}</td><td>${fmt(a.tt)}</td>
        <td><b>${fmt(a.ht)}</b></td><td>${fmt(a.hl)}</td>
        <td>${a.critical ? '<span class="badge crit">crítica</span>' : ""}</td>
      </tr>`).join("");
  }
  $("#tblActs tbody").addEventListener("mouseover", (e) => {
    const tr = e.target.closest("tr[data-arc]"); if (!tr) return;
    $$("svg.cpm .arc.hov").forEach((g) => g.classList.remove("hov"));
    const g = $(`svg.cpm .arc[data-arc="${tr.dataset.arc}"]`); g && g.classList.add("hov");
  });
  $("#tblActs tbody").addEventListener("mouseleave", () => $$("svg.cpm .arc.hov").forEach((g) => g.classList.remove("hov")));

  // ───────────── diagrama: zoom, pan, tooltip ─────────────
  const diag = $("#diagram");
  const tip = $("#tooltip");
  let svg = null, vb0 = null, vb = null;

  function renderDiagram(d) {
    $$("svg", diag).forEach((s) => s.remove());
    diag.insertAdjacentHTML("afterbegin", d.svg);
    svg = $("svg.cpm", diag);
    svg.removeAttribute("width"); svg.removeAttribute("height");
    const [x, y, w, h] = svg.getAttribute("viewBox").split(/\s+/).map(Number);
    vb0 = { x, y, w, h }; vb = { ...vb0 };
    applyToggles();
  }
  function setVB() { if (svg) svg.setAttribute("viewBox", `${vb.x} ${vb.y} ${vb.w} ${vb.h}`); }
  function zoom(f, cx, cy) {
    if (!svg) return;
    if (cx === undefined) { cx = vb.x + vb.w / 2; cy = vb.y + vb.h / 2; }
    const nw = Math.min(vb0.w * 6, Math.max(vb0.w / 8, vb.w * f));
    const k = nw / vb.w;
    vb = { x: cx - (cx - vb.x) * k, y: cy - (cy - vb.y) * k, w: vb.w * k, h: vb.h * k };
    setVB();
  }
  function toSvg(ev) {
    const pt = svg.createSVGPoint(); pt.x = ev.clientX; pt.y = ev.clientY;
    return pt.matrixTransform(svg.getScreenCTM().inverse());
  }
  $("#zoomIn").addEventListener("click", () => zoom(1 / 1.25));
  $("#zoomOut").addEventListener("click", () => zoom(1.25));
  $("#zoomFit").addEventListener("click", () => { if (vb0) { vb = { ...vb0 }; setVB(); } });
  diag.addEventListener("wheel", (e) => {
    if (!svg) return; e.preventDefault();
    const p = toSvg(e); zoom(e.deltaY > 0 ? 1.12 : 1 / 1.12, p.x, p.y);
  }, { passive: false });

  let drag = null;
  diag.addEventListener("pointerdown", (e) => {
    if (!svg || e.button !== 0) return;
    drag = { x: e.clientX, y: e.clientY, vb: { ...vb }, moved: false };
    diag.setPointerCapture(e.pointerId);
  });
  diag.addEventListener("pointermove", (e) => {
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (Math.abs(dx) + Math.abs(dy) > 3) { drag.moved = true; diag.classList.add("grabbing"); tip.hidden = true; }
      const s = Math.max(vb.w / diag.clientWidth, vb.h / diag.clientHeight);
      vb.x = drag.vb.x - dx * s; vb.y = drag.vb.y - dy * s; setVB();
      return;
    }
    hover(e);
  });
  const endDrag = (e) => {
    if (drag && !drag.moved && e.type === "pointerup") {
      // clic sin arrastrar sobre el fondo limpia el resaltado
      if (!e.target.closest(".arc")) { selectedPath = null; clearFocus(); $$("#tblPaths tbody tr").forEach((r) => r.classList.remove("sel")); }
    }
    drag = null; diag.classList.remove("grabbing");
  };
  diag.addEventListener("pointerup", endDrag);
  diag.addEventListener("pointercancel", endDrag);
  diag.addEventListener("pointerleave", () => { tip.hidden = true; $$("svg.cpm .arc.hov").forEach((g) => g.classList.remove("hov")); });

  function hover(e) {
    if (!lastResult) return;
    // con pointer capture e.target puede ser el contenedor: usamos elementFromPoint
    const el = document.elementFromPoint(e.clientX, e.clientY);
    const g = el && el.closest && el.closest("svg.cpm .arc");
    $$("svg.cpm .arc.hov").forEach((x) => x !== g && x.classList.remove("hov"));
    const node = el && el.closest && el.closest("svg.cpm .node");
    if (g) {
      g.classList.add("hov");
      const act = g.dataset.act;
      const r = diag.getBoundingClientRect();
      if (act) {
        const a = lastResult.activities.find((x) => x.id === act);
        tip.innerHTML = `<h4>${esc(a.id)} <span class="muted">· ${fmt(a.dur)} ${esc(lastResult.unit)}</span></h4>
          ${a.desc ? `<div class="tt-desc">${esc(a.desc)}</div>` : ""}
          <table><tr><td>Nodos</td><td>(${a.i}, ${a.j})</td></tr>
          <tr><td>IP / TP</td><td>${fmt(a.ip)} / ${fmt(a.tp)}</td></tr>
          <tr><td>IT / TT</td><td>${fmt(a.it)} / ${fmt(a.tt)}</td></tr>
          <tr><td>Holgura total</td><td>${fmt(a.ht)}</td></tr>
          <tr><td>Holgura libre</td><td>${fmt(a.hl)}</td></tr></table>
          ${a.critical ? '<div class="crit">● Actividad crítica</div>' : ""}`;
      } else {
        tip.innerHTML = `<h4>Ficticia (${g.dataset.from} → ${g.dataset.to})</h4><div class="tt-desc">Duración 0. Solo representa precedencia.</div>`;
      }
      tip.hidden = false;
      const x = e.clientX - r.left + 16, y = e.clientY - r.top + 14;
      tip.style.left = Math.min(x, r.width - tip.offsetWidth - 8) + "px";
      tip.style.top = Math.min(y, r.height - tip.offsetHeight - 8) + "px";
    } else if (node) {
      const n = lastResult.nodes.find((x) => x.num === +node.dataset.node);
      const r = diag.getBoundingClientRect();
      tip.innerHTML = `<h4>Nodo ${n.num}</h4><table><tr><td>TIP</td><td>${fmt(n.tip)}</td></tr><tr><td>TTT</td><td>${fmt(n.ttt)}</td></tr>
        <tr><td>Holgura del evento</td><td>${fmt(n.ttt - n.tip)}</td></tr></table>`;
      tip.hidden = false;
      tip.style.left = Math.min(e.clientX - r.left + 16, r.width - tip.offsetWidth - 8) + "px";
      tip.style.top = Math.min(e.clientY - r.top + 14, r.height - tip.offsetHeight - 8) + "px";
    } else tip.hidden = true;
  }

  function focusOn(arcs, nodes) {
    if (!svg) return;
    svg.classList.add("focus");
    $$(".arc", svg).forEach((g) => g.classList.toggle("hl", arcs.includes(+g.dataset.arc)));
    $$(".node", svg).forEach((g) => g.classList.toggle("hl", nodes.includes(+g.dataset.node)));
  }
  function clearFocus() { if (!svg) return; svg.classList.remove("focus"); $$(".hl", svg).forEach((g) => g.classList.remove("hl")); }

  function applyToggles() {
    if (!svg) return;
    svg.classList.toggle("noquad", !$("#tglQuad").checked);
    const dark = $("#tglDark").checked;
    svg.classList.toggle("dark", dark);
    diag.classList.toggle("dark", dark);
  }
  $("#tglQuad").addEventListener("change", applyToggles);
  $("#tglDark").addEventListener("change", applyToggles);

  // ───────────── descargas ─────────────
  function download(blob, name) {
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  function exportSvgString() {
    const c = svg.cloneNode(true);
    c.setAttribute("viewBox", `${vb0.x} ${vb0.y} ${vb0.w} ${vb0.h}`);
    c.setAttribute("width", vb0.w); c.setAttribute("height", vb0.h);
    c.classList.remove("focus"); $$(".hl,.hov", c).forEach((g) => g.classList.remove("hl", "hov"));
    $$(".flow", c).forEach((f) => f.remove());
    return new XMLSerializer().serializeToString(c);
  }
  $("#dlSvg").addEventListener("click", () => { if (svg) download(new Blob([exportSvgString()], { type: "image/svg+xml" }), "ruta_critica.svg"); });
  $("#dlPng").addEventListener("click", () => {
    if (!svg) return;
    const scale = 2;
    const img = new Image();
    const url = URL.createObjectURL(new Blob([exportSvgString()], { type: "image/svg+xml;charset=utf-8" }));
    img.onload = () => {
      const cv = document.createElement("canvas"); cv.width = vb0.w * scale; cv.height = vb0.h * scale;
      const ctx = cv.getContext("2d"); ctx.drawImage(img, 0, 0, cv.width, cv.height);
      URL.revokeObjectURL(url);
      cv.toBlob((b) => download(b, "ruta_critica.png"), "image/png");
    };
    img.src = url;
  });
  $("#btnPrint").addEventListener("click", () => { if (vb0) { vb = { ...vb0 }; setVB(); } window.print(); });
  window.addEventListener("beforeprint", () => { if (vb0) { vb = { ...vb0 }; setVB(); } });

  // ───────────── inicio ─────────────
  if (!load()) {
    const ex = EXAMPLES[0];
    rows = ex.rows.map(([id, desc, preds, dur]) => ({ id, desc, preds, dur: String(dur) }));
    unit = ex.unit;
  }
  renderTable();
  solve(true);
})();
