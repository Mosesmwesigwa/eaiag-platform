/* EAIAG motion layer: a live market-network hero, scroll reveals and counters.
   No external libraries, about 6 KB. Everything still works and reads well
   without JavaScript, and motion stops for readers who ask for reduced motion. */
(function () {
  "use strict";
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- Hero network: African and world business hubs, linked by flowing signals ---------- */
  // [name, longitude, latitude, isAfrica]
  var HUBS = [
    ["Kampala", 32.58, 0.35, 1], ["Nairobi", 36.82, -1.29, 1], ["Kigali", 30.06, -1.95, 1],
    ["Dar es Salaam", 39.28, -6.79, 1], ["Addis Ababa", 38.75, 9.03, 1], ["Lagos", 3.38, 6.52, 1],
    ["Accra", -0.19, 5.6, 1], ["Dakar", -17.45, 14.69, 1], ["Abidjan", -4.01, 5.35, 1],
    ["Johannesburg", 28.05, -26.2, 1], ["Cape Town", 18.42, -33.92, 1], ["Lusaka", 28.32, -15.39, 1],
    ["Cairo", 31.24, 30.04, 1], ["Casablanca", -7.59, 33.57, 1], ["Kinshasa", 15.27, -4.44, 1],
    ["Luanda", 13.23, -8.84, 1], ["Maputo", 32.57, -25.97, 1],
    ["London", -0.13, 51.5, 0], ["Paris", 2.35, 48.86, 0], ["Frankfurt", 8.68, 50.11, 0],
    ["Dubai", 55.27, 25.2, 0], ["Mumbai", 72.88, 19.08, 0], ["Singapore", 103.82, 1.35, 0],
    ["Beijing", 116.4, 39.9, 0], ["Tokyo", 139.69, 35.69, 0], ["New York", -74.0, 40.71, 0],
    ["Washington", -77.04, 38.9, 0], ["São Paulo", -46.63, -23.55, 0], ["Toronto", -79.38, 43.65, 0],
    ["Riyadh", 46.68, 24.71, 0], ["Istanbul", 28.98, 41.01, 0], ["Sydney", 151.21, -33.87, 0]
  ];
  // A coarse outline of the African continent [longitude, latitude], filled with dots.
  var AFRICA = [[-17.1,21],[-13,27.5],[-9.8,30],[-6,35.8],[10,37.2],[11.5,33],[20,32],[25,31.6],[32.3,31.3],
    [34.5,28],[37.5,22],[39,16],[43.3,12.5],[51.2,11.8],[51,10.5],[44,1],[40.5,-2.5],[39.3,-7.5],[40.5,-11],
    [40.8,-15],[35.3,-22],[32.9,-26],[30,-31],[25.5,-34],[20,-34.8],[18.3,-31.8],[15,-27],[11.8,-17.5],
    [13.5,-11],[12,-5],[9.5,-1],[9.5,3.5],[8,4.5],[4.5,6.3],[-2,4.7],[-7.5,4.4],[-12.5,7.5],[-15,10.9],
    [-17.1,14.7],[-16.5,19.5]];
  var MADAGASCAR = [[49.3,-12],[50.5,-15.5],[47.2,-25],[44,-24.5],[43.3,-21.5],[44.4,-16.2]];

  function inside(poly, lon, lat) {
    var c = false;
    for (var i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      var a = poly[i], b = poly[j];
      if ((a[1] > lat) !== (b[1] > lat) && lon < (b[0] - a[0]) * (lat - a[1]) / (b[1] - a[1]) + a[0]) c = !c;
    }
    return c;
  }

  function initHero(canvas) {
    var ctx = canvas.getContext("2d");
    if (!ctx) return;
    var W = 0, H = 0, dpr = 1, pts = [], links = [], pulses = [], grid = null, t0 = 0, running = true, raf = 0;

    function project(lon, lat) {
      // Equirectangular view with equal scale on both axes, centred on Africa. Hubs further away
      // fall off the edges, so their links read as lines running out to the wider world.
      var v = view();
      return [v.cx + (lon - 20) * v.k, v.cy + (1 - lat) * v.k];
    }

    var mapView = null;
    function measureView() {
      // Keep the map clear of the headline and intro text: place it in the space to the right
      // of the text column. If that space is too narrow (phones, small laptops), the map
      // becomes a faint full-width background behind a white veil instead.
      var host = canvas.parentNode, cr = canvas.getBoundingClientRect(), right = 0;
      host.querySelectorAll("h1, .hero-sub, .ihero-sub, .ticker, .stats, .istats").forEach(function (el) {
        var r = el.getBoundingClientRect();
        if (r.width) right = Math.max(right, r.right - cr.left);
      });
      var free = W - right - 32, kH = H * 0.82 / 74, side = free >= 300;
      host.classList.toggle("map-side", side);
      if (side) {
        var k = Math.min(kH, free / 72);
        mapView = { k: k, cx: right + 32 + (20 + 18) * k, cy: H * 0.5 };
      } else {
        mapView = { k: Math.min(kH, W * 1.05 / 74), cx: W * 0.62, cy: H * 0.5 };
      }
    }
    function view() { return mapView || { k: 1, cx: 0, cy: 0 }; }

    function unproject(x, y) {
      var v = view();
      return [20 + (x - v.cx) / v.k, 1 - (y - v.cy) / v.k];
    }

    function build() {
      var r = canvas.getBoundingClientRect();
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = Math.max(1, r.width); H = Math.max(1, r.height);
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      measureView();
      pts = HUBS.map(function (h) { var p = project(h[1], h[2]); return { x: p[0], y: p[1], af: !!h[3], name: h[0], ph: Math.random() * 6.28 }; });
      links = [];
      var af = [], world = [];
      pts.forEach(function (p, i) { (p.af ? af : world).push(i); });
      // Every African hub links to two neighbours in Africa and one hub elsewhere.
      af.forEach(function (i, k) {
        links.push([i, af[(k + 1) % af.length]]);
        links.push([i, af[(k + 5) % af.length]]);
        links.push([i, world[(k * 3) % world.length]]);
      });
      // Static layer: a faint dotted grid, drawn once.
      grid = document.createElement("canvas");
      grid.width = canvas.width; grid.height = canvas.height;
      var g = grid.getContext("2d");
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      var step = W < 640 ? 9 : 10;
      for (var x = step / 2; x < W; x += step) for (var y = step / 2; y < H; y += step) {
        var lon = unproject(x, y);
        var land = inside(AFRICA, lon[0], lon[1]) || inside(MADAGASCAR, lon[0], lon[1]);
        if (land) { g.fillStyle = "rgba(219,0,17,.30)"; g.fillRect(x - 1, y - 1, 2.4, 2.4); }
        else if ((x / step | 0) % 2 === 0 && (y / step | 0) % 2 === 0) { g.fillStyle = "rgba(29,29,27,.09)"; g.fillRect(x, y, 1.2, 1.2); }
      }
      pulses = [];
      for (var n = 0; n < Math.min(40, links.length); n++) pulses.push(newPulse(Math.random()));
    }

    function newPulse(start) {
      var l = links[(Math.random() * links.length) | 0];
      return { l: l, t: start || 0, v: 0.0025 + Math.random() * 0.004, rev: Math.random() < 0.5 };
    }

    function curve(a, b) {
      var mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, dx = b.x - a.x, dy = b.y - a.y;
      var lift = Math.min(90, Math.sqrt(dx * dx + dy * dy) * 0.22);
      return [mx - dy / Math.max(1, Math.hypot(dx, dy)) * lift, my + dx / Math.max(1, Math.hypot(dx, dy)) * lift];
    }

    function at(a, c, b, t) {
      var u = 1 - t;
      return [u * u * a.x + 2 * u * t * c[0] + t * t * b.x, u * u * a.y + 2 * u * t * c[1] + t * t * b.y];
    }

    function frame(now) {
      if (!t0) t0 = now;
      var time = (now - t0) / 1000;
      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(grid, 0, 0, W, H);
      // Links
      ctx.lineWidth = 1;
      links.forEach(function (l) {
        var a = pts[l[0]], b = pts[l[1]], c = curve(a, b);
        ctx.strokeStyle = a.af && b.af ? "rgba(219,0,17,.28)" : "rgba(29,29,27,.18)";
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.quadraticCurveTo(c[0], c[1], b.x, b.y); ctx.stroke();
      });
      // Signals travelling along links
      pulses.forEach(function (p, i) {
        if (running) p.t += p.v;
        if (p.t >= 1) { pulses[i] = newPulse(0); return; }
        var a = pts[p.l[p.rev ? 1 : 0]], b = pts[p.l[p.rev ? 0 : 1]], c = curve(pts[p.l[0]], pts[p.l[1]]);
        var tt = p.rev ? 1 - p.t : p.t, q = at(pts[p.l[0]], c, pts[p.l[1]], tt);
        for (var k = 1; k <= 6; k++) {
          var tk = p.rev ? Math.min(1, tt + k * 0.012) : Math.max(0, tt - k * 0.012), qk = at(pts[p.l[0]], c, pts[p.l[1]], tk);
          ctx.fillStyle = "rgba(219,0,17," + (0.35 - k * 0.05) + ")";
          ctx.fillRect(qk[0] - 1, qk[1] - 1, 2, 2);
        }
        ctx.fillStyle = "#db0011";
        ctx.beginPath(); ctx.arc(q[0], q[1], 2.4, 0, 6.283); ctx.fill();
        void a; void b;
      });
      // Hubs
      pts.forEach(function (p) {
        var pulse = (Math.sin(time * 1.6 + p.ph) + 1) / 2;
        if (p.af) {
          ctx.strokeStyle = "rgba(219,0,17," + (0.45 - pulse * 0.4) + ")";
          ctx.beginPath(); ctx.arc(p.x, p.y, 4 + pulse * 9, 0, 6.283); ctx.stroke();
        }
        ctx.fillStyle = p.af ? "#db0011" : "#1d1d1b";
        ctx.fillRect(p.x - 3, p.y - 3, 6, 6);
      });
      if (running && !reduce) raf = requestAnimationFrame(frame);
    }

    build();
    if (reduce) { running = false; frame(performance.now()); }
    else raf = requestAnimationFrame(frame);
    // Web fonts change the width of the text column, so measure again once they have loaded.
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { build(); if (reduce) frame(performance.now()); });

    var resizeTimer, lastW = W, lastH = H;
    function rebuild() {
      var r = canvas.getBoundingClientRect();
      if (Math.abs(r.width - lastW) < 2 && Math.abs(r.height - lastH) < 2) return;
      lastW = r.width; lastH = r.height;
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () { build(); if (reduce) frame(performance.now()); }, 120);
    }
    if ("ResizeObserver" in window) new ResizeObserver(rebuild).observe(canvas);
    else window.addEventListener("resize", rebuild);
    // Pause when the hero is off screen or the tab is hidden, to save battery and data.
    function setRunning(on) {
      if (reduce) return;
      if (on && !running) { running = true; raf = requestAnimationFrame(frame); }
      if (!on && running) { running = false; cancelAnimationFrame(raf); }
    }
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (e) { setRunning(e[0].isIntersecting && !document.hidden); }).observe(canvas);
    }
    document.addEventListener("visibilitychange", function () { setRunning(!document.hidden); });
  }

  /* ---------- AI pipeline ticker: shows the real cycle, step by step ---------- */
  function initTicker(el) {
    var steps = (el.getAttribute("data-steps") || "").split("|").filter(Boolean);
    if (!steps.length) return;
    var i = 0, out = el.querySelector("[data-ticker-text]");
    if (!out) return;
    if (reduce) { out.textContent = steps.join("  ·  "); return; }
    function type(text, n) {
      out.textContent = text.slice(0, n);
      if (n < text.length) setTimeout(function () { type(text, n + 1); }, 24);
      else setTimeout(function () { i = (i + 1) % steps.length; type(steps[i], 0); }, 1800);
    }
    type(steps[0], 0);
  }

  /* ---------- Count-up figures ---------- */
  function countUp(el) {
    var end = parseFloat(el.getAttribute("data-count")) || 0;
    if (reduce || end === 0) { el.textContent = end.toLocaleString(); return; }
    var start = performance.now(), dur = 1100;
    (function tick(now) {
      var k = Math.min(1, (now - start) / dur), e = 1 - Math.pow(1 - k, 3);
      el.textContent = Math.round(end * e).toLocaleString();
      if (k < 1) requestAnimationFrame(tick);
    })(start);
  }

  /* ---------- Scroll reveals ---------- */
  function initReveals() {
    var els = document.querySelectorAll("[data-reveal], [data-count]");
    if (!("IntersectionObserver" in window) || reduce) {
      els.forEach(function (el) { el.classList.add("in"); if (el.hasAttribute("data-count")) countUp(el); });
      return;
    }
    document.documentElement.classList.add("motion");
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        e.target.classList.add("in");
        if (e.target.hasAttribute("data-count")) countUp(e.target);
        io.unobserve(e.target);
      });
    }, { rootMargin: "0px 0px -8% 0px" });
    els.forEach(function (el, n) { el.style.setProperty("--d", (n % 6) * 60 + "ms"); io.observe(el); });
  }

  /* ---------- Sector reels: play only while visible, never under reduced motion ---------- */
  function initReels() {
    var vids = document.querySelectorAll("video[data-reel]");
    if (!vids.length || reduce || !("IntersectionObserver" in window)) return;
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        var v = e.target;
        if (e.isIntersecting) { var p = v.play(); if (p && p.catch) p.catch(function () {}); }
        else v.pause();
      });
    }, { threshold: 0.35 });
    vids.forEach(function (v) { io.observe(v); });
  }

  /* ---------- Scroll-linked motion: elements ease with the scroll position instead of popping in.
     Each [data-scroll] element (and the hero text) gets --p from 0 to 1 as it crosses the screen. ---------- */
  function initScroll() {
    if (reduce) return;
    var els = [].slice.call(document.querySelectorAll("[data-scroll], .hero-in"));
    if (!els.length) return;
    var ticking = false;
    function update() {
      ticking = false;
      var vh = window.innerHeight || 1;
      els.forEach(function (el) {
        var r = el.getBoundingClientRect();
        if (r.bottom < -vh || r.top > 2 * vh) return;
        var p = el.classList.contains("hero-in")
          ? Math.min(1, Math.max(0, -r.top / Math.max(r.height, 1)))   // 0 at the top, 1 once scrolled past
          : Math.min(1, Math.max(0, (vh - r.top) / (vh * 0.75)));       // 0 entering, 1 well inside
        el.style.setProperty("--p", p.toFixed(3));
      });
    }
    function onScroll() { if (!ticking) { ticking = true; requestAnimationFrame(update); } }
    document.documentElement.classList.add("scroll-motion");
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    update();
  }

  /* ---------- Country tiles: three.js, loaded only when near the screen and only where it is welcome ---------- */
  function initTiles() {
    var host = document.querySelector("[data-tiles]");
    if (!host || reduce || !("IntersectionObserver" in window)) return;
    var conn = navigator.connection;
    if (conn && (conn.saveData || /2g/.test(conn.effectiveType || ""))) return;
    try {
      var t = document.createElement("canvas");
      if (!(t.getContext("webgl2") || t.getContext("webgl"))) return;
    } catch (e) { return; }
    var io = new IntersectionObserver(function (entries) {
      if (!entries[0].isIntersecting) return;
      io.disconnect();
      import("/static/tiles.js").then(function (m) { m.mount(host); }).catch(function () {});
    }, { rootMargin: "300px 0px" });
    io.observe(host);
  }

  function start() {
    var c = document.getElementById("hero-net");
    if (c) initHero(c);
    document.querySelectorAll("[data-ticker]").forEach(initTicker);
    initReveals();
    initReels();
    initScroll();
    initTiles();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
