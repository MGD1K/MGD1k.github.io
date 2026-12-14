/* MGD-1K site — vanilla JS, no build step. */
(() => {
  "use strict";

  /* ------------------------------------------------------------------ config */
  const REPO = "MGD1K/MGD1k", BRANCH = "main", DS = "Expore MGD1k Dataset";
  const DIRS = { ir: "Original Images", mg: "Meibomian Gland Labels", lid: "Eyelid Lebels", grades: "Graded Meiboscore" };
  // the grade files as released (the "grades" ZIP in the download table holds exactly these)
  const GRADE_FILES = ["6 Round Meiboscore by MGD Experts.xlsx", "Images with Meiboscore.csv", "200 test Images used for Meiboscore Classification.txt"];
  const enc = (p) => p.split("/").map(encodeURIComponent).join("/");
  const CDN = (dir, f) => `https://cdn.jsdelivr.net/gh/${REPO}@${BRANCH}/${enc(DS + "/" + dir + "/" + f)}`;
  const RAW = (dir, f) => `https://raw.githubusercontent.com/${REPO}/${BRANCH}/${enc(DS + "/" + dir + "/" + f)}`;
  const GH = (dir, f) => `https://github.com/${REPO}/blob/${BRANCH}/${enc(DS + "/" + dir + "/" + f)}`;
  const AVG_BYTES = { ir: 121789, mg: 25148, lid: 7132 };
  const GRADE = ["#f0996f", "#dc6636", "#ad431d", "#682812"];
  const INK = ["#1d1d1f", "#1d1d1f", "#ffffff", "#ffffff"];
  const EMBER = [255, 122, 69], EMBER_EDGE = [255, 179, 143], VIOLET = [167, 155, 255];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const finePointer = matchMedia("(hover: hover) and (pointer: fine)").matches;
  const narrow = () => innerWidth <= 760;

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const fmt = (n) => n.toLocaleString("en-US");
  const pct = (v) => (v == null ? "n/a" : v.toFixed(1) + "%");
  const thumb = (i, ov) => `assets/thumbs/${i}${ov ? "m" : ""}.webp`;
  const lidName = (l) => (l === "U" ? "Upper" : "Lower");
  const eyeName = (e) => (e === "OD" ? "Right eye (OD)" : "Left eye (OS)");
  const stem = (f) => f.replace(/\.[^.]+$/, "");
  const shortId = (f) => stem(f).replace("DMI_", "").replace("_REFLECTED_IR_", " · ").replace("_", " · ");
  const breakable = (s) => s.replace(/_/g, "_​");

  const tok = (el, name, fb) => (getComputedStyle(el).getPropertyValue(name).trim() || fb);
  let M = [];
  const valid = (o) => o.r.filter((v) => v !== null);
  const spread = (o) => { const v = valid(o); return Math.max(...v) - Math.min(...v); };

  /* ------------------------------------------------------------------ toast + copy */
  const toastEl = $("#toast");
  let toastT;
  function toast(msg) { toastEl.textContent = msg; toastEl.classList.add("is-on"); clearTimeout(toastT); toastT = setTimeout(() => toastEl.classList.remove("is-on"), 1800); }
  async function copy(text, label) { try { await navigator.clipboard.writeText(text); toast(label); } catch { toast("Copy failed. Select the text instead."); } }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-copy]");
    if (b) return copy(b.dataset.copy, b.classList.contains("sha") ? "SHA-256 copied" : "Copied to clipboard");
    const f = e.target.closest("[data-copy-from]");
    if (f) return copy($("#" + f.dataset.copyFrom).innerText.trim(), "BibTeX copied");
    const c = e.target.closest(".copy-code");
    if (c) copy(c.parentElement.querySelector("pre").innerText.trim(), "Code copied");
  });

  /* ------------------------------------------------------------------ nav */
  const nav = $("#nav"), menuBtn = $("#menuBtn");
  const onScroll = () => nav.classList.toggle("is-scrolled", scrollY > 24);
  addEventListener("scroll", onScroll, { passive: true }); onScroll();
  // the bar fills in while a mouse is near it (within 40px below it, and stays filled until 64px, so it does not
  // flicker at the edge), so the links stand out from what is under them
  let near = false, navH = nav.offsetHeight;
  const setNear = (n) => { if (n !== near) { near = n; nav.classList.toggle("is-near", n); } };
  addEventListener("resize", () => { navH = nav.offsetHeight; }, { passive: true });
  addEventListener("pointermove", (e) => setNear(e.pointerType !== "touch" && e.clientY < navH + (near ? 64 : 40)), { passive: true });
  document.addEventListener("mouseout", (e) => { if (!e.relatedTarget) setNear(false); });   // the pointer left the window
  const setMenu = (open) => { nav.classList.toggle("is-open", open); document.body.style.overflow = open ? "hidden" : ""; menuBtn.setAttribute("aria-expanded", String(open)); menuBtn.setAttribute("aria-label", open ? "Close menu" : "Open menu"); };
  menuBtn.addEventListener("click", () => setMenu(!nav.classList.contains("is-open")));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && nav.classList.contains("is-open")) { setMenu(false); menuBtn.focus(); } });
  $$("#navlinks a").forEach((a) => a.addEventListener("click", () => setMenu(false)));
  // a link may land on part of a section (data-spy names the section it stands for)
  const spyLinks = new Map($$("#navlinks a").map((a) => [a.dataset.spy || a.getAttribute("href").slice(1), a]));
  const themed = $$("[data-theme]").filter((el) => el !== nav);
  const navTheme = () => {
    const y = 26; let t = "dark";
    for (const el of themed) { const r = el.getBoundingClientRect(); if (r.top <= y && r.bottom > y) { t = el.dataset.theme; break; } }
    if (nav.dataset.theme !== t) nav.dataset.theme = t;
  };
  addEventListener("scroll", navTheme, { passive: true }); addEventListener("resize", navTheme); navTheme();
  const spy = new IntersectionObserver((ents) => ents.forEach((en) => {
    if (en.isIntersecting) spyLinks.forEach((a, k) => a.classList.toggle("is-active", k === en.target.id));
  }), { rootMargin: "-45% 0px -50% 0px" });
  $$("main > section[id]").forEach((s) => spy.observe(s));

  /* ------------------------------------------------------------------ reveal */
  const revealIO = new IntersectionObserver((ents) => ents.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("is-in"); revealIO.unobserve(en.target); } }), { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
  $$(".reveal").forEach((el) => revealIO.observe(el));

  /* ------------------------------------------------------------------ segmented helper */
  function seg(group, fn) {
    if (!group) return;
    group.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b || !group.contains(b)) return;
      $$("button", group).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      fn(b.dataset.v ?? b.dataset.view, b);
    });
  }

  /* ------------------------------------------------------------------ hero lens */
  (function heroLens() {
    const hero = $(".hero"), glow = $("#wallGlow"), ring = $("#lensRing");
    if (!hero || !glow) return;
    let tx = 0.5, ty = 0.5, x = tx, y = ty, lastMove = -1e9, visible = true, raf = 0;
    const t0 = performance.now();
    const R = () => (narrow() ? 96 : Math.max(150, Math.min(240, innerWidth * 0.15)));
    function place() {
      const r = glow.getBoundingClientRect(), hr = hero.getBoundingClientRect(), rad = R();
      glow.style.setProperty("--mx", (x * 100).toFixed(2) + "%");
      glow.style.setProperty("--my", (y * 100).toFixed(2) + "%");
      glow.style.setProperty("--r", rad + "px");
      ring.style.setProperty("--r", rad + "px");
      ring.style.transform = `translate(${r.left - hr.left + x * r.width}px, ${r.top - hr.top + y * r.height}px) translate(-50%, -50%)`;
      ring.classList.add("is-placed");
    }
    function tick(now) {
      raf = 0; if (!visible) return;
      if (now - lastMove > 2600 && !reduced) {
        const t = (now - t0) / 1000;
        if (narrow()) { tx = 0.5 + 0.3 * Math.sin(t * 0.25); ty = 0.51 + 0.03 * Math.sin(t * 0.41 + 1); }
        else { tx = 0.5 + 0.36 * Math.sin(t * 0.21); ty = 0.6 + 0.05 * Math.sin(t * 0.37 + 1.2); }
      }
      const k = reduced ? 1 : 0.12;
      x += (tx - x) * k; y += (ty - y) * k; place();
      if (!reduced || Math.abs(tx - x) + Math.abs(ty - y) > 0.001) raf = requestAnimationFrame(tick);
    }
    const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };
    hero.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const r = glow.getBoundingClientRect();
      tx = (e.clientX - r.left) / r.width; ty = (e.clientY - r.top) / r.height; lastMove = performance.now(); kick();
    });
    new IntersectionObserver(([en]) => { visible = en.isIntersecting; if (visible) kick(); }).observe(hero);
    addEventListener("resize", () => { place(); kick(); });
    if (narrow()) { tx = 0.5; ty = 0.51; x = tx; y = ty; }
    place(); kick();
  })();

  /* ------------------------------------------------------------------ cohort charts */
  function pyramid() {
    const el = $("#pyramid"); if (!el) return;
    const bins = ["0–9", "10–19", "20–29", "30–39", "40–49", "50–59", "60–69", "70–79", "80–89", "90+"];
    const men = [3, 11, 6, 9, 14, 21, 25, 13, 4, 1], women = [10, 9, 11, 15, 13, 42, 62, 40, 11, 0], max = 62;
    let h = `<div class="pyr"><div class="pyr__head"><span>Men · 107</span><span></span><span>Women · 213</span></div>`;
    for (let i = bins.length - 1; i >= 0; i--) {
      h += `<div class="pyr__row" title="Age ${bins[i]}: ${men[i]} men, ${women[i]} women"><span class="pyr__m"><i style="width:${(men[i] / max) * 86}%"></i>${men[i] >= 20 ? `<b>${men[i]}</b>` : ""}</span><span class="pyr__age">${bins[i]}</span><span class="pyr__w"><i style="width:${(women[i] / max) * 86}%"></i>${women[i] >= 40 ? `<b>${women[i]}</b>` : ""}</span></div>`;
    }
    el.innerHTML = h + "</div>";
  }
  function gradeBars() {
    const el = $("#gradebars"); if (!el) return;
    const c = [0, 0, 0, 0]; M.forEach((o) => c[o.gt]++); const max = Math.max(...c);
    el.innerHTML = c.map((n, g) => `<div class="gb"><b>${fmt(n)}</b><i style="height:${(n / max) * 100}%;background:${GRADE[g]}"></i><span>grade ${g}</span></div>`).join("");
  }
  function scaleStats() {
    $$(".scale-stat").forEach((el) => {
      const g = +el.dataset.grade, items = M.filter((o) => o.gt === g && o.ratio != null);
      const mean = items.reduce((a, o) => a + o.ratio, 0) / items.length;
      el.innerHTML = `Mean MG ratio <b>${mean.toFixed(1)}%</b> · ${fmt(items.length)} images<div class="bar"><i style="width:${(mean / 45) * 100}%"></i></div>`;
    });
  }

  /* ------------------------------------------------------------------ anatomy */
  (function anatomy() {
    const stack = $("#stack"); if (!stack) return;
    new IntersectionObserver(([en], io) => { if (en.isIntersecting) { setTimeout(() => stack.classList.add("is-open"), reduced ? 0 : 200); io.disconnect(); } }, { threshold: 0.3 }).observe(stack);
    const btns = $$("#layers .layer-btn");
    let pinned = null;   // layer chosen by click / Enter; hover and keyboard focus only preview
    const show = (layer) => {
      stack.className = stack.className.replace(/\bis-focus-\w+/g, "").trim();
      if (layer) stack.classList.add("is-focus-" + layer, "is-open");
    };
    btns.forEach((b) => {
      const L = b.dataset.layer;
      b.addEventListener("click", () => {
        pinned = pinned === L ? null : L;
        btns.forEach((x) => x.setAttribute("aria-pressed", String(x.dataset.layer === pinned)));
        show(pinned || (b.matches(":hover") ? L : null));
      });
      b.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") show(L); });
      b.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") show(pinned); });
      b.addEventListener("focus", () => { if (b.matches(":focus-visible")) show(L); });
      b.addEventListener("blur", () => show(pinned));
    });
  })();

  /* ------------------------------------------------------------------ svg helpers */
  const SVGNS = "http://www.w3.org/2000/svg";
  const sv = (tag, attrs = {}, parent) => { const n = document.createElementNS(SVGNS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); if (parent) parent.appendChild(n); return n; };
  const clamp01 = (v) => Math.min(1, Math.max(0, v));
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const seg01 = (p, a, b) => clamp01((p - a) / (b - a));
  const lerp = (a, b, t) => a + (b - a) * t;

  /* ------------------------------------------------------------------ human labels: redraw one tracing, gland by gland */
  (function tracer() {
    const media = $("#traceMedia"), svg = $("#traceSvg"); if (!media || !svg) return;
    const status = $("#traceStatus"), replay = $("#traceReplay");
    let parts = [], pen, raf = 0, t0 = 0, total = 0, ready = false, played = false;
    seg($("#traceMode"), (v) => { media.dataset.mode = v; });
    fetch("assets/data/trace.json").then((r) => r.json()).then((d) => {
      svg.setAttribute("viewBox", `0 0 ${d.w} ${d.h}`);
      const lid = sv("path", { d: d.eyelid.d, class: "tr-lid" }, svg);
      const gF = sv("g", {}, svg), gO = sv("g", {}, svg);
      const fills = d.glands.map((g) => sv("path", { d: g.d, class: "tr-fill" }, gF));
      const outs = d.glands.map((g) => sv("path", { d: g.d, class: "tr-out" }, gO));
      pen = sv("circle", { r: 5, class: "tr-pen" }, svg);
      let t = 0;
      const add = (el, fill, speed, label) => { const len = el.getTotalLength(); parts.push({ el, fill, len, start: t, dur: len / speed, label }); t += len / speed + 0.08; };
      add(lid, lid, 1100, "eyelid");
      outs.forEach((o, i) => add(o, fills[i], 2000, "glands"));
      total = t;
      ready = true; reset(); finish(reduced);
      new IntersectionObserver(([en], io) => { if (en.isIntersecting && !played) { played = true; io.disconnect(); play(); } }, { threshold: 0.45 }).observe(media);
    }).catch(() => { status.textContent = "Human tracing"; });
    const glandLen = () => parts.slice(1).reduce((a, q) => a + q.len, 0);
    function reset() {
      parts.forEach((q) => { q.el.style.strokeDasharray = `${q.len} ${q.len}`; q.el.style.strokeDashoffset = q.len; q.el.classList.remove("on"); q.fill.classList.remove("on"); });
      pen.style.opacity = 0;
    }
    function finish(show) {
      if (!show) return;
      parts.forEach((q) => { q.el.style.strokeDashoffset = 0; q.el.classList.add("on"); q.fill.classList.add("on"); });
      pen.style.opacity = 0; status.textContent = "Human tracing · 1 of 1,000 images";
    }
    function frame(now) {
      raf = 0;
      const t = (now - t0) / 1000, GL = glandLen();
      let active = null, drawnG = 0;
      for (const q of parts) {
        const f = clamp01((t - q.start) / q.dur);
        q.el.style.strokeDashoffset = (q.len * (1 - f)).toFixed(1);
        if (f >= 1 && !q.el.classList.contains("on")) { q.el.classList.add("on"); q.fill.classList.add("on"); }
        if (f > 0 && f < 1) active = { q, f };
        if (q.label === "glands") drawnG += q.len * f;
      }
      if (active) {
        const pt = active.q.el.getPointAtLength(active.q.len * active.f);
        pen.setAttribute("cx", pt.x.toFixed(1)); pen.setAttribute("cy", pt.y.toFixed(1)); pen.style.opacity = 1;
        status.textContent = active.q.label === "eyelid" ? "Tracing the eyelid…" : `Tracing glands · ${Math.round((drawnG / GL) * 100)}%`;
      }
      if (t < total) raf = requestAnimationFrame(frame);
      else finish(true);
    }
    function play() {
      if (!ready) return;
      if (reduced) { finish(true); return; }
      cancelAnimationFrame(raf); reset(); status.textContent = "Tracing the eyelid…";
      t0 = performance.now(); raf = requestAnimationFrame(frame);
    }
    replay.addEventListener("click", () => { played = true; if (media.dataset.mode === "off") { media.dataset.mode = "fill"; $$("#traceMode button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === "fill"))); } play(); });
  })();

  /* ------------------------------------------------------------------ how the labels were produced: flow with bands to scale */
  (function flow() {
    const box = $("#flow"); if (!box) return;
    const prov = box.closest(".provenance");
    let lastW = 0;
    function draw() {
      const W = Math.round(box.clientWidth); if (!W || W === lastW) return; lastW = W;
      const G0 = Math.round(Math.min(64, Math.max(32, W * 0.05)));
      const vert = (W - 4 * G0) / 5 < 156; box.classList.toggle("is-vertical", vert);
      const G = vert ? 12 : G0;
      prov.style.setProperty("--flow-gap", G + "px");
      const k = vert ? Math.min(0.08, ((W / 2 - 6) * 0.62) / 800) : 0.08;
      const th = (n, min = 0) => Math.max(min, n * k);
      // u = along the flow, v = across it
      let U, V, H, P;
      if (!vert) {
        const cw = (W - 4 * G) / 5;
        U = [0, 1, 2, 3, 4].map((i) => [i * (cw + G), i * (cw + G) + cw]);
        V = { a: [40, 132], b: [176, 268], s: [40, 268] }; H = 272; P = (u, v) => [u, v];
      } else {
        const ch = 84, pitch = 24 + ch + 40;
        U = [0, 1, 2, 3, 4].map((i) => [24 + i * pitch, 24 + i * pitch + ch]);
        V = { a: [0, W / 2 - 6], b: [W / 2 + 6, W], s: [0, W] }; H = U[4][1] + 4; P = (u, v) => [v, u];
      }
      const mid = (r) => (r[0] + r[1]) / 2;
      const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, "aria-hidden": "true", focusable: "false" });
      const defs = sv("defs", {}, svg);
      const gr = sv("linearGradient", { id: "flIn", x1: 0, y1: 0, x2: vert ? 0 : 1, y2: vert ? 1 : 0 }, defs);
      sv("stop", { offset: 0, "stop-color": "#ffffff", "stop-opacity": 0.16 }, gr); sv("stop", { offset: 1, "stop-color": "#ff7a45", "stop-opacity": 0.34 }, gr);
      const pat = sv("pattern", { id: "flHatch", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, defs);
      sv("rect", { width: 5, height: 5, fill: "rgba(255,122,69,.12)" }, pat); sv("rect", { width: 2.2, height: 5, fill: "rgba(255,122,69,.75)" }, pat);
      const bands = sv("g", {}, svg), nodes = sv("g", {}, svg);
      const pt = (u, v) => P(u, v).map((n) => n.toFixed(1)).join(" ");
      const ribbon = (uA, a0, a1, uB, b0, b1, fill) => {
        const um = (uA + uB) / 2;
        sv("path", { class: "fl-band", fill, d: `M${pt(uA, a0)} C${pt(um, a0)} ${pt(um, b0)} ${pt(uB, b0)} L${pt(uB, b1)} C${pt(um, b1)} ${pt(um, a1)} ${pt(uA, a1)}Z` }, bands);
      };
      const EMB = "rgba(255,122,69,.30)";
      // lane band positions (centred on each lane)
      const tA = th(800), tB = th(200), cA = mid(V.a), cB = mid(V.b);
      const A0 = cA - tA / 2, B0 = cB - tB / 2;
      // capture -> trace (split 1,000 into 800 + 200)
      const s0 = mid(V.s) - (tA + tB) / 2;
      ribbon(U[0][1], s0, s0 + tA, U[1][0], A0, A0 + tA, "url(#flIn)");
      ribbon(U[0][1], s0 + tA, s0 + tA + tB, U[1][0], B0, B0 + tB, "url(#flIn)");
      // trace -> revise -> grade
      [[1, 2], [2, 3]].forEach(([i, j]) => { ribbon(U[i][1], A0, A0 + tA, U[j][0], A0, A0 + tA, EMB); ribbon(U[i][1], B0, B0 + tB, U[j][0], B0, B0 + tB, EMB); });
      // grade -> split, fully graded + ungradable-at-least-once
      const gA = th(752), uA = th(48, 3), gB = th(189), uB = th(11, 3);
      ribbon(U[3][1], A0, A0 + gA, U[4][0], A0, A0 + gA, EMB); ribbon(U[3][1], A0 + gA, A0 + gA + uA, U[4][0], A0 + gA, A0 + gA + uA, "url(#flHatch)");
      ribbon(U[3][1], B0, B0 + gB, U[4][0], B0, B0 + gB, EMB); ribbon(U[3][1], B0 + gB, B0 + gB + uB, U[4][0], B0 + gB, B0 + gB + uB, "url(#flHatch)");
      // nodes
      const node = (i, lane, human, lines) => {
        const [x0, y0] = P(U[i][0], V[lane][0]), [x1, y1] = P(U[i][1], V[lane][1]);
        const x = Math.min(x0, x1), y = Math.min(y0, y1), w = Math.abs(x1 - x0), h = Math.abs(y1 - y0);
        sv("rect", { x, y, width: w, height: h, rx: 14, class: "fl-node" + (human ? " fl-node--human" : "") }, nodes);
        const block = lines.reduce((a, l) => a + l[2], 0);
        let ty = lane === "s" && !vert ? y + (h - block) / 2 : y + (vert ? 12 : 14);
        lines.forEach(([txt, cls, lh]) => { ty += lh; const t = sv("text", { x: x + 16, y: ty - (lh > 24 ? 6 : 4), class: cls }, nodes); t.textContent = txt; });
      };
      const big = vert ? "fl-num fl-num--sm" : "fl-num";
      node(0, "s", false, vert ? [["1,000", big, 32], ["images · 572 eyes · 320 patients", "fl-sub", 18]] : [["1,000", big, 32], ["images", "fl-sub", 18], ["572 eyes", "fl-sub", 18], ["320 patients", "fl-sub", 18]]);
      node(1, "a", true, [["800", big, 32], ["traced once", "fl-sub", 18]]);
      node(1, "b", true, [["200", big, 32], ["traced twice", "fl-sub", 18]]);
      node(2, "s", true, vert ? [["Revised", big, 32], ["every mask · multi‑pass · MGD specialist", "fl-sub", 18]] : [["Revised", big, 32], ["every mask", "fl-sub", 18], ["multi‑pass", "fl-sub", 18], ["MGD specialist", "fl-sub", 18]]);
      const ug = (n) => (vert ? `+ ${n} ungradable` : `+ ${n} ungradable ≥ once`);
      node(3, "a", true, [["752", big, 32], ["all six readings", "fl-sub", 18], [ug(48), "fl-sub fl-sub--ember", 18]]);
      node(3, "b", true, [["189", big, 32], ["all six readings", "fl-sub", 18], [ug(11), "fl-sub fl-sub--ember", 18]]);
      node(4, "a", false, [["800", big, 32], ["Training", "fl-sub", 18]]);
      node(4, "b", false, [["200", big, 32], ["Validation", "fl-sub", 18]]);
      // step headers
      ["Capture", "Trace", "Revise", "Grade", "Split"].forEach((name, i) => {
        const [x, y] = vert ? [0, U[i][0] - 9] : [U[i][0], 18];
        const t = sv("text", { x, y, class: "fl-head" }, nodes);
        const n = sv("tspan", { class: "n" }, t); n.textContent = "0" + (i + 1) + "  ";
        t.appendChild(document.createTextNode(name));
      });
      box.replaceChildren(svg);
    }
    new ResizeObserver(draw).observe(box);
  })();

  /* ------------------------------------------------------------------ Fig. 13 toggle */
  (function contour() {
    const nums = {
      contour: { atro: "<b>53.1 mm²</b> · ratio 46.9%", norm: "<b>89.3 mm²</b> · ratio 73.9%", call: ["1.68×", "normal‑to‑atrophic gland area when the whole gland field is contoured. In this example the contour narrows the difference between the two lids."] },
      indiv: { atro: "<b>22.9 mm²</b> · ratio 20.2%", norm: "<b>48.5 mm²</b> · ratio 40.2%", call: ["2.12×", "normal‑to‑atrophic gland area with individual tracing, versus 1.68× with a contour (paper, Fig. 13)."] },
    };
    seg($("#contourSel"), (v) => {
      $$("#contour img").forEach((im) => im.classList.toggle("on", im.dataset.v === v));
      const n = nums[v];
      $$("#contour [data-a]").forEach((el) => { el.innerHTML = n ? n[el.dataset.a] : "Original infrared"; });
      const c = $("#contourCallout");
      if (n) { c.style.visibility = ""; c.innerHTML = `<b class="num">${n.call[0]}</b><span>${n.call[1]}</span>`; } else c.style.visibility = "hidden";
    });
  })();

  /* ------------------------------------------------------------------ grade scale */
  $("#scale")?.classList.add("show-overlay");
  seg($("#scaleSel"), (v) => $("#scale").classList.toggle("show-overlay", v === "ov"));

  /* ------------------------------------------------------------------ baselines */
  (function blend() {
    const el = $("#blend"); if (!el) return;
    const caps = {
      U: "<strong>Upper lid:</strong> MG area 37.4 mm² (investigator) vs 37.8 mm² (model); MG ratio 24.5% vs 25.7%. Masks re‑extracted from the paper's Fig. 6; screen blending makes overlap read as white.",
      L: "<strong>Lower lid:</strong> MG area 30.2 mm² (investigator) vs 36.2 mm² (model); MG ratio 32.2% vs 40.0%. Here the model over‑segments, visible as cyan between the traced glands.",
    };
    $("#blendCap").innerHTML = caps.U;
    seg($("#blendLid"), (v) => { $("img.base", el).src = `assets/img/cmp-${v}-ir.webp`; $("img.base", el).alt = `Infrared image of a${v === "U" ? "n upper" : " lower"} eyelid (paper Fig. 6)`; $("img.human", el).src = `assets/img/cmp-${v}-human.webp`; $("img.ai", el).src = `assets/img/cmp-${v}-ai.webp`; $("#blendCap").innerHTML = caps[v]; });
    seg($("#blendShow"), (v) => { el.dataset.show = v; });
  })();
  (function glare() {
    const s = $("#glare"); if (!s) return; const r = $("input", s);
    r.addEventListener("input", () => s.style.setProperty("--pos", r.value + "%"));
    seg($("#glareSel"), (v) => { $("img.before", s).src = `assets/img/glare-${v}A.webp`; $("img.after", s).src = `assets/img/glare-${v}B.webp`; });
  })();
  $("#units") && ($("#units").innerHTML = Array.from({ length: 200 }, (_, i) => `<i class="${i < 167 ? "ai" : ""}"></i>`).join(""));

  /* ------------------------------------------------------------------ code tabs */
  (function tabs() {
    const tl = $("#codeTabs"); if (!tl) return; const tabs = $$("[role=tab]", tl);
    const activate = (t) => tabs.forEach((x) => { const on = x === t; x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1; $("#" + x.getAttribute("aria-controls")).hidden = !on; });
    tl.addEventListener("click", (e) => { const t = e.target.closest("[role=tab]"); if (t) activate(t); });
    tl.addEventListener("keydown", (e) => {
      const i = tabs.indexOf(document.activeElement); if (i < 0) return;
      const n = { ArrowRight: tabs[(i + 1) % tabs.length], ArrowLeft: tabs[(i - 1 + tabs.length) % tabs.length], Home: tabs[0], End: tabs[tabs.length - 1] }[e.key];
      if (n) { activate(n); n.focus(); e.preventDefault(); }
    });
    activate(tabs[0]);
  })();

  /* ------------------------------------------------------------------ kappa + confusion */
  (function agreementStatic() {
    const k = $("#kappa");
    if (k) {
      const names = ["slight", "fair", "moderate", "substantial", "almost perfect"];
      k.innerHTML = [["Expert 1 · own three rounds", 0.71], ["Expert 2 · own three rounds", 0.54], ["Expert 1 vs Expert 2", 0.2]].map(([lab, v]) => {
        const band = Math.max(0, Math.min(4, Math.ceil(v / 0.2) - 1));
        return `<div class="kappa-row"><div class="lab"><span>${lab}</span><b>κ ${v.toFixed(2)} · ${names[band]}</b></div><div class="kappa-scale">${names.map((_, i) => `<span class="${i === band ? "on" : ""}"></span>`).join("")}<i class="mk" style="left:${v * 100}%"></i></div></div>`;
      }).join("");
    }
    const cm = (el, data, rgb) => {
      if (!el) return;
      const bc = tok(el, "--card", "#f5f5f7"), baseRGB = bc.startsWith("#") ? [1, 3, 5].map((i) => parseInt(bc.slice(i, i + 2), 16)) : [245, 245, 247];
      const max = Math.max(...data.flat());
      let h = `<span></span>` + [0, 1, 2, 3].map((g) => `<span class="h">${g}</span>`).join("");
      data.forEach((row, r) => {
        h += `<span class="h">${r}</span>`;
        row.forEach((v, c) => {
          const a = 0.06 + 0.88 * Math.sqrt(v / max), base = baseRGB, col = rgb.split(",").map(Number);
          const mix = col.map((x, k) => x * a + base[k] * (1 - a)).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); });
          const lum = 0.2126 * mix[0] + 0.7152 * mix[1] + 0.0722 * mix[2];
          const ink = (lum + 0.05) / 0.05 > 1.05 / (lum + 0.05) ? "#000" : "#fff";
          h += `<span class="c${r === c ? " diag" : ""}" style="background:rgba(${rgb},${a.toFixed(3)});color:${ink}" title="${v.toFixed(2)}% of images">${v.toFixed(1)}</span>`;
        });
      });
      el.innerHTML = h;
    };
    $("#cmHuman")?.setAttribute("role", "img"); $("#cmHuman")?.setAttribute("aria-label", "Confusion matrix, Expert 2 rows by Expert 1 columns, grades 0 to 3. Exact agreement 53.4 percent; most disagreements are Expert 2 grading 1 where Expert 1 graded 0, and Expert 2 grading 2 where Expert 1 graded 1.");
    $("#cmAI")?.setAttribute("role", "img"); $("#cmAI")?.setAttribute("aria-label", "Confusion matrix, model rows by expert-consensus columns, grades 0 to 3. Exact agreement 73.0 percent; the model predicts grade 1 most often.");
    cm($("#cmHuman"), [[7.94, 0.53, 0, 0], [30.69, 35.98, 1.06, 0], [0.53, 11.64, 5.82, 2.12], [0, 0, 0, 3.7]], "226,88,44");
    cm($("#cmAI"), [[4.76, 5.29, 0, 0], [10.58, 60.32, 8.99, 0], [0, 0.53, 3.17, 0.53], [0, 0, 1.06, 4.76]], "26,163,196");
  })();

  /* ------------------------------------------------------------------ tooltip */
  const tip = $("#tip");
  const cellHTML = (v) => v === null ? `<i style="background:repeating-linear-gradient(45deg,#d2d2d7 0 2px,transparent 2px 4px);color:#6e6e73">–</i>` : `<i style="background:${GRADE[v]};color:${INK[v]}">${v}</i>`;
  function showTip(o, x, y) {
    tip.innerHTML = `<img src="${thumb(o.i, true)}" alt=""><b>${shortId(o.f)}</b><br>${lidName(o.lid)} lid · consensus <b>${o.gt}</b> · MG ratio ${pct(o.ratio)}<div class="row">${o.r.map(cellHTML).join("")}</div>`;
    const w = 236, h = tip.offsetHeight || 200;
    let lx = x + 16, ly = y + 16;
    if (lx + w > innerWidth - 8) lx = x - w - 16;
    if (ly + h > innerHeight - 8) ly = y - h - 16;
    tip.style.left = lx + "px"; tip.style.top = ly + "px"; tip.classList.add("is-on");
  }
  const hideTip = () => tip.classList.remove("is-on");

  /* ------------------------------------------------------------------ stripes */
  let stripeMode = "all";
  function stripes() {
    const cv = $("#stripes"); if (!cv) return;
    const data = M.filter((o) => !o.ug).sort((a, b) => a.gt - b.gt || a.mean - b.mean || a.r[0] - b.r[0] || a.r[3] - b.r[3]);
    const labels = ["Expert 1 · R1", "Expert 1 · R2", "Expert 1 · R3", "Expert 2 · R1", "Expert 2 · R2", "Expert 2 · R3", "Consensus"];
    let hover = -1, geo = null;
    function draw() {
      const dpr = Math.min(2, devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight; if (!W) return;
      cv.width = W * dpr; cv.height = H * dpr;
      const ctx = cv.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const small = W < 560, left = small ? 58 : 104, bottom = 40, gapRow = 3, gapCons = 12;
      const rowH = (H - bottom - gapCons - gapRow * 6) / 7, colW = (W - left) / data.length;
      geo = { left, colW }; ctx.clearRect(0, 0, W, H);
      const cText = tok(cv, "--text", "#1d1d1f"), cText2 = tok(cv, "--text-2", "#6e6e73"), cEmpty = tok(cv, "--chart-empty", "#e8e8ed");
      ctx.font = `${small ? 10.5 : 12}px Geist, system-ui, sans-serif`; ctx.textBaseline = "middle";
      for (let r = 0; r < 7; r++) {
        const y = r * (rowH + gapRow) + (r === 6 ? gapCons : 0);
        ctx.fillStyle = r === 6 ? cText : cText2;
        ctx.fillText(small ? labels[r].replace("Expert ", "E").replace(" · R", "·R").replace("Consensus", "Cons.") : labels[r], 0, y + rowH / 2);
        for (let c = 0; c < data.length; c++) {
          const o = data[c], v = r === 6 ? o.gt : o.r[r];
          ctx.fillStyle = stripeMode === "diff" && r < 6 && v === o.gt ? cEmpty : GRADE[v];
          ctx.fillRect(left + c * colW, y, Math.ceil(colW + 0.5), rowH);
        }
      }
      const counts = [0, 0, 0, 0]; data.forEach((o) => counts[o.gt]++);
      let acc = 0; const yb = H - bottom + 8;
      ctx.strokeStyle = cText2; ctx.lineWidth = 1; ctx.textAlign = "center";
      counts.forEach((n, g) => {
        const x0 = left + acc * colW, x1 = left + (acc + n) * colW;
        ctx.beginPath(); ctx.moveTo(x0 + 1, yb); ctx.lineTo(x1 - 1, yb); ctx.moveTo(x0 + 1, yb - 4); ctx.lineTo(x0 + 1, yb + 4); ctx.moveTo(x1 - 1, yb - 4); ctx.lineTo(x1 - 1, yb + 4); ctx.stroke();
        ctx.fillStyle = cText2; ctx.fillText((x1 - x0) > 74 ? `grade ${g} · ${n}` : `${n}`, (x0 + x1) / 2, yb + 16);
        acc += n;
      });
      ctx.textAlign = "left";
      if (hover >= 0) { ctx.strokeStyle = cText; ctx.lineWidth = 1.5; ctx.strokeRect(left + hover * colW - 1.5, .75, Math.max(colW, 1) + 3, H - bottom - 1.5); }
    }
    const idxAt = (e) => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left; if (!geo || x < geo.left) return -1; return Math.min(data.length - 1, Math.max(0, Math.floor((x - geo.left) / geo.colW))); };
    cv.addEventListener("pointermove", (e) => { const i = idxAt(e); if (i !== hover) { hover = i; draw(); } if (i >= 0 && e.pointerType === "mouse") showTip(data[i], e.clientX, e.clientY); else hideTip(); });
    cv.addEventListener("pointerleave", () => { hover = -1; draw(); hideTip(); });
    cv.tabIndex = -1; cv.addEventListener("click", (e) => { const i = idxAt(e); if (i >= 0) { hideTip(); openViewer(data.map((o) => o.i), i, cv); } });
    seg($("#stripeMode"), (v) => { stripeMode = v; draw(); });
    new ResizeObserver(draw).observe(cv);
  }

  /* ------------------------------------------------------------------ ratio strip plot */
  function ratioPlot() {
    const el = $("#ratio"); if (!el) return;
    const hash = (i) => { const x = Math.sin(i * 12.9898) * 43758.5453; return x - Math.floor(x); };
    let mode = "";
    function draw() {
      const vertical = el.parentElement.clientWidth < 600;
      if ((vertical ? "v" : "h") === mode) return; mode = vertical ? "v" : "h";
      el.style.minWidth = vertical ? "0" : "";
      const cT = tok(el, "--text", "#1d1d1f"), cT2 = tok(el, "--text-2", "#6e6e73"), cG = tok(el, "--chart-grid", "rgba(0,0,0,.07)"), cBg = tok(el, "--card", "#f5f5f7");
      let s;
      if (!vertical) {
        const W = 1000, H = 420, L = 46, R = 12, T = 14, B = 66, ymax = 60;
        const bandW = (W - L - R) / 4, laneW = bandW * 0.34, yS = (v) => T + (H - T - B) * (1 - v / ymax);
        s = `<svg viewBox="0 0 ${W} ${H}">`;
        for (let v = 0; v <= ymax; v += 10) s += `<line x1="${L}" x2="${W - R}" y1="${yS(v)}" y2="${yS(v)}" stroke="${v ? cG : cT2}" stroke-opacity="${v ? 1 : .5}"/><text x="${L - 10}" y="${yS(v) + 4}" text-anchor="end" font-size="12" fill="${cT2}" font-family="SF Mono, Geist Mono, monospace">${v}%</text>`;
        for (let g = 0; g < 4; g++) {
          for (const lid of ["U", "L"]) {
            const items = M.filter((o) => o.gt === g && o.lid === lid && o.ratio != null);
            const cx = L + bandW * g + bandW / 2 + (lid === "U" ? -bandW * .22 : bandW * .22);
            items.forEach((o) => { const x = cx + (hash(o.i) - .5) * laneW, y = yS(o.ratio); s += dot(o, x, y); });
            const mean = items.reduce((a, o) => a + o.ratio, 0) / items.length;
            s += `<line x1="${cx - laneW / 2 - 6}" x2="${cx + laneW / 2 + 6}" y1="${yS(mean)}" y2="${yS(mean)}" stroke="${cT}" stroke-width="2.5" stroke-linecap="round"/><text x="${cx}" y="${yS(mean) - 9}" text-anchor="middle" font-size="12.5" font-weight="600" fill="${cT}" paint-order="stroke" stroke="${cBg}" stroke-width="4">${mean.toFixed(1)}%</text><text x="${cx}" y="${H - B + 16}" text-anchor="middle" font-size="10.5" fill="${cT2}" font-family="SF Mono, Geist Mono, monospace">${lid === "U" ? "upper" : "lower"}</text>`;
          }
          const cx = L + bandW * g + bandW / 2;
          if (g) s += `<line x1="${L + bandW * g}" x2="${L + bandW * g}" y1="${T}" y2="${H - B}" stroke="${cG}"/>`;
          s += `<text x="${cx}" y="${H - B + 40}" text-anchor="middle" font-size="14" font-weight="600" fill="${cT}">Grade ${g}</text><text x="${cx}" y="${H - B + 57}" text-anchor="middle" font-size="12" fill="${cT2}">${M.filter((o) => o.gt === g).length} images</text>`;
        }
      } else {
        const W = 360, L = 58, R = 10, T = 8, laneH = 34, gapG = 26, xmax = 60, H = T + 4 * (2 * laneH + gapG) + 26;
        const xS = (v) => L + (W - L - R) * (v / xmax);
        s = `<svg viewBox="0 0 ${W} ${H}">`;
        for (let v = 0; v <= xmax; v += 20) s += `<line x1="${xS(v)}" x2="${xS(v)}" y1="${T}" y2="${H - 22}" stroke="${v ? cG : cT2}" stroke-opacity="${v ? 1 : .5}"/><text x="${xS(v)}" y="${H - 6}" text-anchor="middle" font-size="11" fill="${cT2}" font-family="SF Mono, Geist Mono, monospace">${v}%</text>`;
        for (let g = 0; g < 4; g++) {
          const y0 = T + g * (2 * laneH + gapG);
          s += `<text x="0" y="${y0 + laneH - 6}" font-size="13" font-weight="600" fill="${cT}">Grade ${g}</text><text x="0" y="${y0 + laneH + 10}" font-size="10.5" fill="${cT2}">${M.filter((o) => o.gt === g).length} images</text>`;
          ["U", "L"].forEach((lid, k) => {
            const items = M.filter((o) => o.gt === g && o.lid === lid && o.ratio != null), cy = y0 + laneH * k + laneH / 2;
            items.forEach((o) => { s += dot(o, xS(o.ratio), cy + (hash(o.i) - .5) * (laneH - 8), 2.6); });
            const mean = items.reduce((a, o) => a + o.ratio, 0) / items.length;
            s += `<line x1="${xS(mean)}" x2="${xS(mean)}" y1="${cy - laneH / 2 + 2}" y2="${cy + laneH / 2 - 2}" stroke="${cT}" stroke-width="2.5" stroke-linecap="round"/><text x="${xS(mean) + 5}" y="${cy - laneH / 2 + 10}" font-size="10.5" font-weight="600" fill="${cT}" paint-order="stroke" stroke="${cBg}" stroke-width="3">${mean.toFixed(1)}%</text>`;
          });
        }
      }
      el.innerHTML = s + "</svg>";
    }
    const dot = (o, x, y, r) => o.lid === "U"
      ? `<circle class="dot" data-i="${o.i}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${r || 4}" fill="#6250d6" fill-opacity=".78" stroke="#fff" stroke-width="1"/>`
      : `<circle class="dot" data-i="${o.i}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(r || 4) - .5}" fill="#c98500" fill-opacity=".16" stroke="#c98500" stroke-width="1.6"/>`;
    draw(); new ResizeObserver(draw).observe(el.parentElement);
    el.addEventListener("pointerover", (e) => { const d = e.target.closest(".dot"); if (d) { d.dataset.r = d.getAttribute("r"); d.setAttribute("r", "7"); } });
    el.addEventListener("pointerout", (e) => { const d = e.target.closest(".dot"); if (d) { d.setAttribute("r", d.dataset.r || "4"); hideTip(); } });
    el.addEventListener("pointermove", (e) => { const d = e.target.closest(".dot"); if (d && e.pointerType === "mouse") showTip(M[+d.dataset.i], e.clientX, e.clientY); });
    el.addEventListener("click", (e) => { const d = e.target.closest(".dot"); if (!d) return; hideTip(); const list = M.filter((o) => o.ratio != null).sort((a, b) => b.ratio - a.ratio).map((o) => o.i); el.tabIndex = -1; openViewer(list, list.indexOf(+d.dataset.i), el); });
  }

  /* ------------------------------------------------------------------ grade it yourself */
  function game() {
    const root = $("#game"); if (!root) return;
    const pool = M.filter((o) => !o.ug);
    let cur = null, n = 0, hits = 0;
    const out = $("#gameOut"), img = $("#gameImg"), ov = $("#gameOv");
    const labels = $("#gameLabels");
    const syncLabels = () => root.classList.toggle("show-labels", labels.checked);
    labels.addEventListener("change", syncLabels); syncLabels();
    function next() {
      cur = pool[Math.floor(Math.random() * pool.length)];
      img.src = thumb(cur.i); ov.src = thumb(cur.i, true);
      img.alt = `${lidName(cur.lid)} lid to grade`;
      root.classList.remove("is-revealed");
      $$(".gbtn", root).forEach((b) => { b.setAttribute("aria-pressed", "false"); b.disabled = false; });
      out.innerHTML = n ? `Your agreement with the consensus so far: <b>${hits} / ${n}</b>.` : "Which grade would you give this lid?";
    }
    $$(".gbtn", root).forEach((b) => b.addEventListener("click", () => {
      if (root.classList.contains("is-revealed")) return;
      const g = +b.dataset.g; root.classList.add("is-revealed");
      $$(".gbtn", root).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      n++; if (g === cur.gt) hits++;
      const m = cur.r.filter((v) => v === g).length;
      const chip = (v) => `<i class="${v === g ? "hit" : ""}" style="background:${GRADE[v]};color:${INK[v]}">${v}</i>`;
      out.innerHTML = `<div class="reads"><span>Expert 1</span>${cur.r.slice(0, 3).map(chip).join("")}<span>Expert 2</span>${cur.r.slice(3).map(chip).join("")}</div>Consensus <b>${cur.gt}</b>. You matched <b>${m} of 6</b> expert readings${g === cur.gt ? " and the consensus" : ""}. So far: <b>${hits} / ${n}</b> with the consensus.`;
    }));
    $("#gameNext").addEventListener("click", next);
    next();
  }

  /* ------------------------------------------------------------------ explorer */
  const state = { lid: "", eye: "", gt: new Set(), agree: "", split: "", sort: "mixed", view: "ov" };
  let filtered = [], shown = 0;
  const firstPage = () => (narrow() ? 8 : 15), PAGE = 30;
  const grid = $("#grid"), more = $("#exMore"), exBar = $("#exBar");
  const mix = (i) => (i * 7919) % 1009;
  function applyFilters() {
    filtered = M.filter((o) => (!state.lid || o.lid === state.lid) && (!state.eye || o.eye === state.eye) && (!state.gt.size || state.gt.has(o.gt)) &&
      (!state.split || (state.split === "test" ? o.test : !o.test)) &&
      (!state.agree || (state.agree === "unanimous" && !o.ug && spread(o) === 0) || (state.agree === "split" && spread(o) >= 2) || (state.agree === "ug" && o.ug)));
    const by = { mixed: (a, b) => mix(a.i) - mix(b.i), id: (a, b) => a.i - b.i, "ratio-desc": (a, b) => b.ratio - a.ratio, "ratio-asc": (a, b) => a.ratio - b.ratio, "grade-desc": (a, b) => b.gt - a.gt || b.mean - a.mean, spread: (a, b) => spread(b) - spread(a) || b.mean - a.mean }[state.sort];
    filtered.sort(by);
  }
  function card(o, pos) {
    const glyph = o.r.map((v) => (v === null ? `<i class="na"></i>` : `<i style="background:${GRADE[v]}"></i>`)).join("");
    const readings = o.r.map((v) => (v === null ? "ungradable" : v)).join(", ");
    const tags = (o.test ? `<span class="tag">VAL</span>` : "") + (o.ug ? `<span class="tag tag--ug">UNGRADABLE ×${o.r.filter((v) => v === null).length}</span>` : "");
    const ov = state.view === "ov";
    return `<li><button class="thumb" type="button" data-pos="${pos}" aria-label="${shortId(o.f)}: ${eyeName(o.eye)}, ${lidName(o.lid).toLowerCase()} lid, consensus meiboscore ${o.gt}; readings ${readings}; MG ratio ${pct(o.ratio)}">
      <span class="ph"><img ${ov ? `data-src="${thumb(o.i)}"` : `src="${thumb(o.i)}"`} alt="" loading="lazy" decoding="async" width="320" height="160"><img class="ov" ${ov ? `src="${thumb(o.i, true)}"` : `data-src="${thumb(o.i, true)}"`} alt="" loading="lazy" decoding="async" width="320" height="160"><span class="tags">${tags}</span></span>
      <span class="info"><span class="name">${shortId(o.f)}</span><span class="glyph" aria-hidden="true">${glyph}</span><span class="sub">Grade ${o.gt} · MG ratio ${pct(o.ratio)}</span></span></button></li>`;
  }
  function renderMore(count) {
    const next = filtered.slice(shown, shown + count);
    grid.insertAdjacentHTML("beforeend", next.map((o, k) => card(o, shown + k)).join(""));
    shown += next.length;
    more.hidden = shown >= filtered.length;
    more.textContent = `Show ${Math.min(PAGE, filtered.length - shown)} more · ${fmt(filtered.length - shown)} left`;
  }
  function render(fromUser) {
    applyFilters(); grid.innerHTML = ""; shown = 0;
    if (!filtered.length) grid.innerHTML = `<li class="ex-empty">No images match these filters.</li>`;
    renderMore(firstPage());
    $("#exCount").innerHTML = `<b>${fmt(filtered.length)}</b> of 1,000 images`;
    grid.classList.toggle("show-overlay", state.view === "ov");
    const active = (state.lid ? 1 : 0) + (state.eye ? 1 : 0) + (state.gt.size ? 1 : 0) + (state.agree ? 1 : 0) + (state.split ? 1 : 0);
    $("#exActive").textContent = active ? ` · ${active}` : "";
    updateBuilder();
    if (fromUser) writeURL();
  }
  const hydrate = (root) => $$("img[data-src]", root).forEach((im) => { im.src = im.dataset.src; im.removeAttribute("data-src"); });
  grid.addEventListener("pointerover", (e) => { const t = e.target.closest(".thumb"); if (t) hydrate(t); });
  grid.addEventListener("focusin", (e) => { const t = e.target.closest(".thumb"); if (t) hydrate(t); });
  more.addEventListener("click", () => renderMore(PAGE));
  grid.addEventListener("click", (e) => { const b = e.target.closest(".thumb"); if (b) openViewer(filtered.map((o) => o.i), +b.dataset.pos, b); });
  $("#exToggle").addEventListener("click", () => { const open = !exBar.classList.contains("is-open"); exBar.classList.toggle("is-open", open); $("#exToggle").setAttribute("aria-expanded", String(open)); });
  function syncControls() {
    $$("[data-filter]").forEach((g) => {
      const k = g.dataset.filter;
      if (g.tagName === "SELECT") { g.value = state[k]; return; }
      $$("button", g).forEach((b) => b.setAttribute("aria-pressed", String(k === "gt" ? state.gt.has(+b.dataset.v) : b.dataset.v === state[k])));
    });
    $("#exSort").value = state.sort;
    $$("#exBar [data-view]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === state.view)));
  }
  $$("[data-filter]").forEach((g) => {
    const k = g.dataset.filter;
    if (g.tagName === "SELECT") { g.addEventListener("change", () => { state[k] = g.value; render(true); }); return; }
    g.addEventListener("click", (e) => {
      const b = e.target.closest("button"); if (!b) return;
      if (k === "gt") { const v = +b.dataset.v; state.gt.has(v) ? state.gt.delete(v) : state.gt.add(v); } else state[k] = b.dataset.v;
      syncControls(); render(true);
    });
  });
  $("#exSort").addEventListener("change", (e) => { state.sort = e.target.value; render(true); });
  $$("#exBar [data-view]").forEach((b) => b.addEventListener("click", () => { state.view = b.dataset.view; syncControls(); grid.classList.toggle("show-overlay", state.view === "ov"); hydrate(grid); writeURL(); }));
  $("#exReset").addEventListener("click", () => { Object.assign(state, { lid: "", eye: "", agree: "", split: "", sort: "mixed", view: "ov" }); state.gt.clear(); syncControls(); render(true); });

  function writeURL(imgIndex) {
    const p = new URLSearchParams();
    if (state.lid) p.set("lid", state.lid);
    if (state.eye) p.set("eye", state.eye);
    if (state.gt.size) p.set("grade", [...state.gt].sort().join(","));
    if (state.agree) p.set("agree", state.agree);
    if (state.split) p.set("split", state.split === "test" ? "val" : "train");
    if (state.sort !== "mixed") p.set("sort", state.sort);
    if (state.view !== "ov") p.set("view", state.view);
    if (imgIndex != null) p.set("img", stem(M[imgIndex].f));
    const q = p.toString();
    history.replaceState(null, "", location.pathname + (q ? "?" + q + "#explore" : location.hash === "#explore" ? "#explore" : location.hash));
  }
  function readURL() {
    const p = new URLSearchParams(location.search);
    state.lid = ["U", "L"].includes(p.get("lid")) ? p.get("lid") : "";
    state.eye = ["OD", "OS"].includes(p.get("eye")) ? p.get("eye") : "";
    state.gt = new Set((p.get("grade") || "").split(",").filter((x) => /^[0-3]$/.test(x)).map(Number));
    state.agree = ["unanimous", "split", "ug"].includes(p.get("agree")) ? p.get("agree") : "";
    state.split = { val: "test", test: "test", train: "train" }[p.get("split")] || "";
    state.sort = ["mixed", "id", "ratio-desc", "ratio-asc", "grade-desc", "spread"].includes(p.get("sort")) ? p.get("sort") : "mixed";
    state.view = p.get("view") === "ir" ? "ir" : "ov";
    return p.get("img");
  }

  /* ------------------------------------------------------------------ viewer */
  const dlg = $("#viewer"), vCanvas = $("#vCanvas"), vZoom = $("#vZoom"), vImg = $("#vImg"), vThumb = $("#vThumb"), vOv = $("#vOverlay");
  const octx = vOv.getContext("2d");
  let vList = [], vPos = 0, vReturn = null, maskCache = new Map(), token = 0;
  const vs = { mg: true, lid: true, style: "fill", op: 0.8 };
  function loadImage(urls) {
    return new Promise((res, rej) => {
      const im = new Image(); im.crossOrigin = "anonymous"; let k = 0;
      im.onload = () => res(im); im.onerror = () => (++k < urls.length ? (im.src = urls[k]) : rej(new Error("load failed")));
      im.src = urls[0];
    });
  }
  function edgeOf(a, w, h, thick) {
    const e = new Uint8Array(w * h);
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = y * w + x; if (a[i] < 128) continue;
      if (a[i - 1] < 128 || a[i + 1] < 128 || a[i - w] < 128 || a[i + w] < 128) e[i] = 1;
    }
    if (!thick) return e;
    const t = new Uint8Array(w * h);
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { const i = y * w + x; if (e[i] || e[i - 1] || e[i + 1] || e[i - w] || e[i + w]) t[i] = 1; }
    return t;
  }
  async function getMasks(o) {
    if (maskCache.has(o.i)) return maskCache.get(o.i);
    const [g, l] = await Promise.all([loadImage([RAW(DIRS.mg, o.m), CDN(DIRS.mg, o.m)]), loadImage([RAW(DIRS.lid, o.l), CDN(DIRS.lid, o.l)])]);
    const W = 1280, H = 640, c = document.createElement("canvas"); c.width = W; c.height = H;
    const cx = c.getContext("2d", { willReadFrequently: true });
    const read = (im) => { cx.clearRect(0, 0, W, H); cx.drawImage(im, 0, 0, W, H); const d = cx.getImageData(0, 0, W, H).data, a = new Uint8Array(W * H); for (let i = 0; i < a.length; i++) a[i] = d[i * 4]; return a; };
    const ga = read(g), la = read(l);
    const m = { ga, la, ge: edgeOf(ga, W, H, false), le: edgeOf(la, W, H, true) };
    maskCache.set(o.i, m); if (maskCache.size > 12) maskCache.delete(maskCache.keys().next().value);
    return m;
  }
  function paintOverlay(m) {
    const W = 1280, H = 640, img = octx.createImageData(W, H), d = img.data, op = vs.op;
    for (let i = 0, n = W * H; i < n; i++) {
      let r = 0, g = 0, b = 0, a = 0;
      const over = (cr, cg, cb, ca) => { if (ca <= 0) return; const na = ca + a * (1 - ca); r = (cr * ca + r * a * (1 - ca)) / na; g = (cg * ca + g * a * (1 - ca)) / na; b = (cb * ca + b * a * (1 - ca)) / na; a = na; };
      if (vs.lid) {
        if (vs.style === "fill" && m.la[i] > 0) over(VIOLET[0], VIOLET[1], VIOLET[2], (m.la[i] / 255) * 0.1 * op);
        if (m.le[i]) over(VIOLET[0], VIOLET[1], VIOLET[2], 0.95 * Math.max(op, 0.35));
      }
      if (vs.mg) {
        if (vs.style === "fill") { if (m.ga[i] > 0) over(EMBER[0], EMBER[1], EMBER[2], (m.ga[i] / 255) * 0.75 * op); if (m.ge[i]) over(EMBER_EDGE[0], EMBER_EDGE[1], EMBER_EDGE[2], 0.6 * op); }
        else { if (m.ga[i] > 0) over(EMBER[0], EMBER[1], EMBER[2], (m.ga[i] / 255) * 0.16 * op); if (m.ge[i]) over(EMBER[0], EMBER[1], EMBER[2], Math.max(op, 0.35)); }
      }
      const j = i * 4; d[j] = r; d[j + 1] = g; d[j + 2] = b; d[j + 3] = a * 255;
    }
    octx.putImageData(img, 0, 0);
    vZoom.style.setProperty("--dim", vs.mg || vs.lid ? "0.72" : "1");
    vImg.style.filter = vThumb.style.filter = vs.mg || vs.lid ? "brightness(.72)" : "none";
  }
  let curMasks = null;
  const repaint = () => { if (curMasks) paintOverlay(curMasks); else octx.clearRect(0, 0, 1280, 640); };

  /* zoom & pan */
  const zs = { z: 1, x: 0, y: 0 };
  function applyZoom() {
    const r = vCanvas.getBoundingClientRect(), W = r.width, H = r.height;
    zs.z = Math.min(6, Math.max(1, zs.z));
    zs.x = Math.min(0, Math.max(W - W * zs.z, zs.x)); zs.y = Math.min(0, Math.max(H - H * zs.z, zs.y));
    vZoom.style.transform = `translate(${zs.x}px, ${zs.y}px) scale(${zs.z})`;
    vCanvas.classList.toggle("is-zoomed", zs.z > 1.01);
    $("#vZoomLab").textContent = (Math.round(zs.z * 10) / 10) + "×";
  }
  function zoomAt(nz, px, py) { const k = Math.min(6, Math.max(1, nz)) / zs.z; zs.x = px - (px - zs.x) * k; zs.y = py - (py - zs.y) * k; zs.z *= k; applyZoom(); }
  const resetZoom = () => { zs.z = 1; zs.x = 0; zs.y = 0; applyZoom(); };
  vCanvas.addEventListener("wheel", (e) => { e.preventDefault(); const r = vCanvas.getBoundingClientRect(); zoomAt(zs.z * Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
  vCanvas.addEventListener("dblclick", (e) => { const r = vCanvas.getBoundingClientRect(); zs.z > 1.01 ? resetZoom() : zoomAt(2.5, e.clientX - r.left, e.clientY - r.top); });
  const ptrs = new Map(); let pinch = null, drag = null;
  vCanvas.addEventListener("pointerdown", (e) => {
    if (e.target.closest(".v-zoomctl")) return;
    vCanvas.setPointerCapture(e.pointerId); ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptrs.size === 2) { const [a, b] = [...ptrs.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), z: zs.z }; drag = null; }
    else drag = { x: e.clientX - zs.x, y: e.clientY - zs.y };
  });
  vCanvas.addEventListener("pointermove", (e) => {
    if (!ptrs.has(e.pointerId)) return; ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const r = vCanvas.getBoundingClientRect();
    if (pinch && ptrs.size === 2) { const [a, b] = [...ptrs.values()]; zoomAt(pinch.z * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top); }
    else if (drag && zs.z > 1.01) { vCanvas.classList.add("is-dragging"); zs.x = e.clientX - drag.x; zs.y = e.clientY - drag.y; applyZoom(); }
  });
  const endPtr = (e) => { ptrs.delete(e.pointerId); if (ptrs.size < 2) pinch = null; if (!ptrs.size) { drag = null; vCanvas.classList.remove("is-dragging"); } };
  vCanvas.addEventListener("pointerup", endPtr); vCanvas.addEventListener("pointercancel", endPtr);
  $("#vZoomIn").addEventListener("click", () => { const r = vCanvas.getBoundingClientRect(); zoomAt(zs.z * 1.5, r.width / 2, r.height / 2); });
  $("#vZoomOut").addEventListener("click", () => { const r = vCanvas.getBoundingClientRect(); zoomAt(zs.z / 1.5, r.width / 2, r.height / 2); });

  function viewerShow() {
    const o = M[vList[vPos]], my = ++token;
    $("#vIndex").textContent = `Image ${vPos + 1} of ${fmt(vList.length)}`;
    $("#vTitle").textContent = breakable(stem(o.f));
    vThumb.src = thumb(o.i); vThumb.alt = `${eyeName(o.eye)}, ${lidName(o.lid).toLowerCase()} lid`;
    vImg.style.opacity = 0; $("#vLoading").hidden = false; $("#vLoading").textContent = "loading full resolution…";
    vImg.onerror = () => { if (vImg.src !== CDN(DIRS.ir, o.f)) vImg.src = CDN(DIRS.ir, o.f); };
    vImg.onload = () => { vImg.style.opacity = 1; };
    vImg.src = RAW(DIRS.ir, o.f);
    curMasks = null; octx.clearRect(0, 0, 1280, 640); resetZoom();
    getMasks(o).then((m) => { if (my !== token) return; curMasks = m; repaint(); $("#vLoading").hidden = true; })
      .catch(() => { if (my === token) $("#vLoading").textContent = "labels could not be loaded"; });
    const v = valid(o), sp = spread(o);
    $("#vKv").innerHTML = `<dt>Eye</dt><dd>${eyeName(o.eye)}</dd><dt>Eyelid</dt><dd>${lidName(o.lid)}</dd>
      <dt>Consensus</dt><dd><b>Grade ${o.gt}</b> <span style="color:var(--text-3)">(mean ${o.mean.toFixed(2)})</span></dd>
      <dt>Agreement</dt><dd>${o.ug ? `${6 - v.length} reading${6 - v.length > 1 ? "s" : ""} marked ungradable` : sp === 0 ? "Unanimous, 6 of 6" : `Readings span ${sp} grade${sp > 1 ? "s" : ""}`}</dd>
      <dt>MG ratio</dt><dd>${pct(o.ratio)} <span style="color:var(--text-3)">(from the masks)</span></dd>
      <dt>Split</dt><dd>${o.test ? "Validation (200)" : "Training (800)"}</dd>`;
    const cell = (x) => (x === null ? `<td><b class="na">n/a</b></td>` : `<td><b style="background:${GRADE[x]};color:${INK[x]}">${x}</b></td>`);
    $("#vGrades").innerHTML = `<thead><tr><th></th><th scope="col">R1</th><th scope="col">R2</th><th scope="col">R3</th></tr></thead><tbody><tr><th scope="row">Expert 1</th>${o.r.slice(0, 3).map(cell).join("")}</tr><tr><th scope="row">Expert 2</th>${o.r.slice(3).map(cell).join("")}</tr></tbody>`;
    $("#vFiles").innerHTML = [["Infrared image", DIRS.ir, o.f, "JPG"], ["Gland mask (human)", DIRS.mg, o.m, "PNG"], ["Eyelid mask (human)", DIRS.lid, o.l, "PNG"]]
      .map(([n, d, f, t]) => `<a href="${RAW(d, f)}" target="_blank" rel="noopener">${n}<span>${t} ↗</span></a>`).join("") + `<a href="${GH(DIRS.ir, o.f)}" target="_blank" rel="noopener">View on GitHub<span>↗</span></a>`;
    const atStart = vPos === 0, atEnd = vPos === vList.length - 1;
    if (atStart && document.activeElement === $("#vPrev")) $("#vNext").focus();
    if (atEnd && document.activeElement === $("#vNext")) $("#vPrev").focus();
    $("#vPrev").disabled = atStart; $("#vNext").disabled = atEnd;
    writeURL(o.i);
    [vPos - 1, vPos + 1].forEach((p) => { if (p >= 0 && p < vList.length) { const im = new Image(); im.src = RAW(DIRS.ir, M[vList[p]].f); } });
  }
  function openViewer(list, pos, returnEl) {
    vList = list; vPos = Math.max(0, pos); vReturn = returnEl || document.activeElement;
    const opening = !dlg.open;
    if (opening) dlg.showModal();
    viewerShow();
    if (opening) $("#vClose").focus();
  }
  $$(".v-tools [data-layer]").forEach((b) => b.addEventListener("click", () => { const k = b.dataset.layer; vs[k] = !vs[k]; b.setAttribute("aria-pressed", String(vs[k])); repaint(); }));
  seg($("#vStyle"), (v) => { vs.style = v; repaint(); });
  let opT; $("#vOp").addEventListener("input", (e) => { vs.op = e.target.value / 100; cancelAnimationFrame(opT); opT = requestAnimationFrame(repaint); });
  const step = (d) => { const n = vPos + d; if (n >= 0 && n < vList.length) { vPos = n; viewerShow(); } };
  $("#vPrev").addEventListener("click", () => step(-1));
  $("#vNext").addEventListener("click", () => step(1));
  $("#vClose").addEventListener("click", () => dlg.close());
  document.addEventListener("keydown", (e) => {
    if (!dlg.open || e.target.matches("input, select, textarea")) return;
    if (e.key === "ArrowLeft") { step(-1); e.preventDefault(); }
    else if (e.key === "ArrowRight") { step(1); e.preventDefault(); }
    else if (e.key === "+" || e.key === "=") $("#vZoomIn").click();
    else if (e.key === "-") $("#vZoomOut").click();
  });
  dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
  dlg.addEventListener("close", () => { token++; writeURL(); const r = vReturn && vReturn.isConnected ? vReturn : $("#explore-title"); if (r) { if (!r.hasAttribute("tabindex") && !r.matches("a,button,input,select,canvas,[tabindex]")) r.tabIndex = -1; r.focus({ preventScroll: true }); } });
  addEventListener("resize", () => { if (dlg.open) applyZoom(); });

  /* ------------------------------------------------------------------ ZIP builder (lives in the explorer: builds the filtered images) */
  const builder = $("#builder"), exDl = $("#exDl");
  const builderSel = () => $$("#builder .opts input:checked").map((x) => x.value);
  const mb = (bytes) => (bytes > 1e6 ? (bytes / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(bytes / 1e3)) + " KB");
  function updateBuilder() {
    const n = filtered.length, dlN = $("#exDlN");
    if (dlN) dlN.textContent = fmt(n);
    if (!builder) return;
    const bytes = n * builderSel().reduce((a, k) => a + (AVG_BYTES[k] || 0), 0);
    $("#buildSum").innerHTML = `<b>${n === 1000 ? "All 1,000 images" : fmt(n) + (n === 1 ? " image" : " images")}</b> match your filters · about <b>${mb(bytes)}</b>`;
  }
  $$("#builder .opts input").forEach((x) => x.addEventListener("change", updateBuilder));
  const setBuilder = (open) => {
    if (!builder) return;
    builder.hidden = !open; exDl.setAttribute("aria-expanded", String(open));
    if (open) { updateBuilder(); builder.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "nearest" }); $("#buildBtn").focus({ preventScroll: true }); }
    else exDl.focus();
  };
  exDl?.addEventListener("click", () => setBuilder(builder.hidden));
  $("#builderClose")?.addEventListener("click", () => setBuilder(false));
  function loadFflate() {
    if (window.fflate) return Promise.resolve(window.fflate);
    return new Promise((res, rej) => { const s = document.createElement("script"); s.src = "https://cdn.jsdelivr.net/npm/fflate@0.8.2/umd/index.js"; s.onload = () => res(window.fflate); s.onerror = () => rej(new Error("could not load the ZIP library")); document.head.appendChild(s); });
  }
  async function fetchBytes(dir, f) {
    for (const u of [RAW(dir, f), CDN(dir, f)]) { try { const r = await fetch(u); if (r.ok) return new Uint8Array(await r.arrayBuffer()); } catch (e) { /* next */ } }
    throw new Error("failed to fetch " + f);
  }
  async function buildZip(btn, set, sel, prog) {
    const label = btn.lastChild, idle = btn.dataset.idle || (btn.dataset.idle = label.textContent);
    if (!sel.length || !set.length) { toast("Nothing selected"); return; }
    const est = set.length * sel.reduce((a, k) => a + (AVG_BYTES[k] || 0), 0);
    if (est > 50e6 && btn.dataset.confirm !== "1") {
      btn.dataset.confirm = "1"; label.textContent = ` Confirm ≈ ${(est / 1e6).toFixed(0)} MB`;
      toast("Large build: click again to confirm, or use the full‑dataset ZIP");
      setTimeout(() => { if (btn.dataset.confirm === "1") { btn.dataset.confirm = ""; label.textContent = idle; } }, 6000);
      return;
    }
    btn.dataset.confirm = "";
    const bar = prog ? $("i", prog) : null;
    btn.disabled = true; prog?.classList.add("is-on");
    try {
      const fflate = await loadFflate(), chunks = [];
      const zip = new fflate.Zip((err, dat) => { if (err) throw err; chunks.push(dat); });
      const add = (path, bytes) => { const f = new fflate.ZipPassThrough(path); zip.add(f); f.push(bytes, true); };
      const PART = { ir: "images", mg: "gland-masks", lid: "eyelid-masks", grades: "meiboscores" };   // one component of all 1,000 (download table)
      const root = "MGD-1K" + (set.length < 1000 ? `-subset-${set.length}` : sel.length === 1 && PART[sel[0]] ? "-" + PART[sel[0]] : "") + "/";
      if (sel.includes("csv")) {
        const head = "file,eye,lid,expert1_round1,expert1_round2,expert1_round3,expert2_round1,expert2_round2,expert2_round3,consensus,mean,mg_ratio_pct,split\n";
        const rows = set.map((o) => [o.f, o.eye, lidName(o.lid).toLowerCase(), ...o.r.map((v) => (v === null ? "" : v)), o.gt, o.mean, o.ratio, o.test ? "validation" : "train"].join(","));
        add(root + "grades.csv", new TextEncoder().encode(head + rows.join("\n") + "\n"));
      }
      const jobs = []; set.forEach((o) => sel.forEach((k) => { if (k !== "csv" && k !== "grades") jobs.push([k, o]); }));
      if (sel.includes("grades")) GRADE_FILES.forEach((f) => jobs.push(["grades", { g: f }]));
      let done = 0, next = 0; const total = jobs.length || 1, missing = [];
      const worker = async () => {
        while (next < jobs.length) {
          const [k, o] = jobs[next++], f = k === "ir" ? o.f : k === "mg" ? o.m : k === "grades" ? o.g : o.l;
          try { add(root + DIRS[k] + "/" + f, await fetchBytes(DIRS[k], f)); } catch (e) { missing.push(DIRS[k] + "/" + f); }
          done++; if (bar) { bar.style.width = (done / total * 100).toFixed(1) + "%"; prog.setAttribute("aria-valuenow", String(Math.round(done / total * 100))); } label.textContent = ` ${done} / ${total}`;
        }
      };
      await Promise.all(Array.from({ length: 6 }, worker));
      if (missing.length) add(root + "MISSING_FILES.txt", new TextEncoder().encode("These files could not be fetched; download them from GitHub:\n" + missing.join("\n") + "\n"));
      zip.end();
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(chunks, { type: "application/zip" })); a.download = root.slice(0, -1) + ".zip";
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      toast(missing.length ? `ZIP ready (${missing.length} file(s) missing, listed inside)` : "ZIP ready");
    } catch (err) { console.error(err); toast("Build failed: " + err.message); }
    finally { btn.disabled = false; label.textContent = idle; if (bar) bar.style.width = "0"; prog?.classList.remove("is-on"); }
  }
  $("#buildBtn")?.addEventListener("click", (ev) => buildZip(ev.currentTarget, filtered.slice(), builderSel(), $("#buildProg")));
  // "ZIP built in browser" buttons in the download table build that component for all 1,000 images, right there
  $$("[data-build]").forEach((b) => b.addEventListener("click", () => buildZip(b, M.slice(), [b.dataset.build], null)));

  /* ------------------------------------------------------------------ 00 primer: the animated explainer, previewed in place
     Where a pointer can hover (and motion is welcome) the film is the real animation, in a preview frame
     (lab/story.html?embed) that plays only while the pointer, or keyboard focus, is on the film and eases to a
     stop when it leaves. The frame is created once the film is half on screen and the page has stopped scrolling
     for a moment, under the poster, so its start-up work and first drawing happen during a pause in reading and
     the first hover starts at once. Until then, and on touch screens, the film is a poster. A click opens the full
     animation at the scene the preview has reached. The frame never takes input, so wheel scrolling over the film
     scrolls this page. */
  (() => {
    const film = $("#film");
    if (!film) return;
    const box = $("#filmBox"), screen = $("#filmScreen"), how = $("#filmHow"), say = $("#filmSay"), chs = $$("#chapters li");
    const STORY = "lab/story.html";
    const hover = matchMedia("(hover: hover) and (pointer: fine)").matches;
    const live = hover && !reduced && !(navigator.connection && navigator.connection.saveData);
    const HOW = "40‑second animation · ";
    how.textContent = HOW + (live ? "hover to play" : hover ? "click to watch" : "tap to watch");
    if (!live) return;

    // chapter c starts where its caption starts to fade in, 0.36 into the shot before it (scene units; lab/story.js CAP)
    const C0 = [0, 0.36, 1.36, 2.36, 3.36, 4.36], C1 = [0.36, 1.36, 2.36, 3.36, 4.36, 8];
    const ORIGIN = location.origin === "null" ? "*" : location.origin;
    let frame = null, ready = false, failed = false, sent = false, hovered = false, focused = false, inView = false, seen = false;
    let leaveT = 0, swapT = 0, stillT = 0, failT = 0, shown = 0, scene = 0, P = 0;

    const fail = () => {
      failed = true; ready = false; clearTimeout(failT);
      if (frame) { frame.remove(); frame = null; }
      film.classList.remove("is-waiting", "is-playing", "is-ready");
      how.textContent = HOW + "click to watch";
    };
    const load = () => {
      if (frame || failed) return;
      frame = document.createElement("iframe");
      frame.className = "film__frame";
      frame.title = "Animation preview";
      frame.tabIndex = -1;
      frame.setAttribute("aria-hidden", "true");
      // no word from the film well after its page has loaded: leave the poster as it is
      frame.addEventListener("load", () => { failT = setTimeout(() => { if (!ready) fail(); }, 15000); }, { once: true });
      frame.src = STORY + "?embed";
      box.prepend(frame);
    };
    const sync = () => {
      if (failed) return;
      const on = (hovered || focused) && inView && !document.hidden;
      if (on) load();
      film.classList.toggle("is-waiting", on && !ready);
      film.classList.toggle("is-playing", on && ready);
      how.textContent = on || P === 0 ? HOW + "hover to play" : "Paused · hover to continue";
      if (ready && on !== sent) { sent = on; frame.contentWindow.postMessage({ type: "mgd-story", cmd: on ? "play" : "pause" }, ORIGIN); }
    };
    const setSay = (c) => {
      shown = c; clearTimeout(swapT);
      say.classList.add("is-swapping");
      swapT = setTimeout(() => {
        const t = $(".ch__t", chs[c]).textContent, b = document.createElement("b");
        b.textContent = /[.?!]$/.test(t) ? t : t + ".";
        say.replaceChildren(b, " " + chs[c].dataset.say);
        say.classList.remove("is-swapping");
      }, 200);
    };

    addEventListener("message", (e) => {
      if (!frame || e.source !== frame.contentWindow || !e.data || e.data.type !== "mgd-story") return;
      const d = e.data;
      if (d.ev === "fail") return fail();
      if (d.ev === "ready") { ready = true; clearTimeout(failT); film.classList.add("is-ready"); sync(); return; }
      if (d.ev !== "state") return;
      P = d.P;
      let cur = 0;
      chs.forEach((li, c) => {
        li.style.setProperty("--f", Math.min(1, Math.max(0, (P - C0[c]) / (C1[c] - C0[c]))).toFixed(3));
        if (P >= C0[c]) cur = c;
      });
      chs.forEach((li, c) => li.classList.toggle("is-on", c === cur));
      if (cur !== shown) setSay(cur);
      // a click continues in the full animation from the scene whose caption is showing
      const k = Math.max(0, Math.min(8, Math.floor(P + 0.64)));
      if (k !== scene) { scene = k; screen.href = STORY + (k > 0 ? `?scene=${k}&play` : "?play"); }
    });

    // create the frame once the film is half on screen and scrolling has paused (or at once on a hover or focus)
    const idle = window.requestIdleCallback || ((f) => setTimeout(f, 300));
    const arm = () => { clearTimeout(stillT); stillT = setTimeout(() => { if (seen && !frame) idle(load, { timeout: 1500 }); }, 300); };
    addEventListener("scroll", () => { if (seen && !frame) arm(); }, { passive: true });
    new IntersectionObserver(([en]) => {
      inView = en.intersectionRatio >= 0.2; seen = en.intersectionRatio >= 0.5;
      if (seen && !frame) arm();
      sync();
    }, { threshold: [0, 0.2, 0.5] }).observe(box);

    // hover anywhere on the film, its chapters or its caption; a short grace stops a flicker at the edges.
    // pointermove also counts, for a pointer that was already over the film (coming back from the full animation).
    const enter = (e) => { if (e.pointerType === "touch") return; clearTimeout(leaveT); if (!hovered) { hovered = true; sync(); } };
    film.addEventListener("pointerenter", enter);
    film.addEventListener("pointermove", enter, { passive: true });
    film.addEventListener("pointerleave", (e) => { if (e.pointerType === "touch") return; clearTimeout(leaveT); leaveT = setTimeout(() => { hovered = false; sync(); }, 140); });
    // keyboard focus plays it too (a mouse click navigates away, so only visible focus counts)
    const focusSync = () => { focused = !!$(":focus-visible", film); sync(); };
    film.addEventListener("focusin", focusSync);
    film.addEventListener("focusout", () => setTimeout(focusSync));
    document.addEventListener("visibilitychange", sync);
    // leaving for the full animation and coming back (back/forward cache)
    addEventListener("pagehide", () => { hovered = focused = false; sync(); });
    addEventListener("pageshow", (e) => { if (e.persisted) { hovered = film.matches(":hover"); focusSync(); } });
  })();

  /* ------------------------------------------------------------------ boot */
  $("#year").textContent = new Date().getFullYear();
  pyramid();
  fetch("assets/data/manifest.json").then((r) => r.json()).then((data) => {
    M = data;
    gradeBars(); scaleStats();
    const img = readURL(); syncControls(); render(false);
    stripes(); ratioPlot(); game();
    if (img) {
      const o = M.find((x) => stem(x.f) === img);
      if (o) { const pos = filtered.findIndex((x) => x.i === o.i); openViewer(pos < 0 ? [o.i] : filtered.map((x) => x.i), Math.max(0, pos)); }
    }
  }).catch((e) => { console.error(e); grid.innerHTML = `<li class="ex-empty">Could not load the image index. If you opened this file from disk, serve the folder over HTTP (for example <code>python -m http.server</code>).</li>`; });
})();
