/* EAIAG country tiles: a light three.js touch on the home page. Tiles drop, bounce and settle,
   lift on hover and open the country page on click. Loaded only when the section comes near the
   screen, never for reduced motion, data saver or devices without WebGL (motion.js decides).
   Build: see docs/motion.md. three.js is MIT licensed. */
import {
  AmbientLight, BoxGeometry, CanvasTexture, Color, DirectionalLight, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  PerspectiveCamera, Raycaster, Scene, SRGBColorSpace, Vector2, WebGLRenderer,
} from "three";

const RED = "#db0011", INK = "#1d1d1b", MUTE = "#5f5f5c";
const W = 1.9, H = 0.72, D = 0.3, GAP = 0.14, G = -22, BOUNCE = 0.32;

function faceTexture(name, count, renderer) {
  const c = document.createElement("canvas");
  c.width = 512; c.height = 194;
  const x = c.getContext("2d");
  x.fillStyle = "#ffffff"; x.fillRect(0, 0, c.width, c.height);
  x.fillStyle = RED; x.fillRect(0, 0, 10, c.height);
  x.fillStyle = INK; x.font = "600 54px 'Inter Tight', Inter, Arial, sans-serif"; x.textBaseline = "middle";
  let size = 54;
  while (x.measureText(name).width > 440 && size > 30) { size -= 2; x.font = `600 ${size}px 'Inter Tight', Inter, Arial, sans-serif`; }
  x.fillText(name, 40, count ? 78 : 97);
  if (count) { x.fillStyle = MUTE; x.font = "400 30px Inter, Arial, sans-serif"; x.fillText(count, 40, 140); }
  const t = new CanvasTexture(c);
  t.colorSpace = SRGBColorSpace;
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return t;
}

export function mount(host) {
  const items = [...host.querySelectorAll("a[data-tile]")].map((a) => ({ href: a.href, name: a.dataset.name, count: a.dataset.count }));
  if (!items.length) return;
  const canvas = document.createElement("canvas");
  canvas.className = "tiles-canvas";
  canvas.setAttribute("aria-hidden", "true");
  host.appendChild(canvas);
  host.classList.add("tiles-live");  // sizes the stage before the first layout
  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0xffffff, 1);
  const scene = new Scene();
  const camera = new PerspectiveCamera(30, 1, 0.1, 100);
  scene.add(new AmbientLight(0xffffff, 1.6));
  const sun = new DirectionalLight(0xffffff, 1.4); sun.position.set(-3, 6, 8); scene.add(sun);
  const geo = new BoxGeometry(W, H, D);
  const side = new MeshStandardMaterial({ color: new Color(INK), roughness: 0.7 });
  const top = new MeshStandardMaterial({ color: new Color(RED), roughness: 0.6 });

  let cols = 4, tiles = [];
  function layout() {
    const w = host.clientWidth, h = host.clientHeight;
    cols = w < 520 ? 2 : w < 820 ? 3 : 4;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const rows = Math.ceil(items.length / cols);
    const spanX = cols * (W + GAP), spanY = rows * (H + GAP);
    const dist = Math.max(spanY / (2 * Math.tan((camera.fov * Math.PI) / 360)), spanX / (2 * Math.tan((camera.fov * Math.PI) / 360) * camera.aspect)) * 1.15;
    camera.position.set(0, spanY / 2, dist);
    camera.lookAt(0, spanY / 2 - 0.15, 0);
    camera.updateProjectionMatrix();
    tiles.forEach((t, i) => {
      const col = i % cols, row = Math.floor(i / cols);
      t.x = (col - (cols - 1) / 2) * (W + GAP);
      t.floor = (Math.ceil(items.length / cols) - 1 - row) * (H + GAP) + H / 2;
      t.mesh.position.x = t.x;
    });
  }
  tiles = items.map((it, i) => {
    const front = new MeshBasicMaterial({ map: faceTexture(it.name, it.count, renderer) });
    const mesh = new Mesh(geo, [side, side, top, side, front, side]);
    scene.add(mesh);
    return { mesh, href: it.href, y: 0, vy: 0, rot: (Math.random() - 0.5) * 1.2, vr: 0, lift: 0, hover: false,
             delay: i * 0.09 + Math.random() * 0.08, landed: false, x: 0, floor: 0 };
  });
  layout();
  tiles.forEach((t) => { t.y = t.floor + 6 + Math.random() * 2; t.mesh.visible = false; });

  let last = 0, clock = 0, raf = 0, visible = true, hovered = null;
  function step(now) {
    const dt = Math.min((now - (last || now)) / 1000, 1 / 30);
    last = now; clock += dt;
    let moving = false;
    for (const t of tiles) {
      if (clock < t.delay) { moving = true; continue; }
      t.mesh.visible = true;
      t.vy += G * dt; t.y += t.vy * dt;
      if (t.y < t.floor) {
        t.y = t.floor;
        if (Math.abs(t.vy) > 1.2) { t.vy = -t.vy * BOUNCE; t.vr += -t.rot * 9; } else { t.vy = 0; t.landed = true; }
      }
      // A damped spring settles the tilt once the tile has touched down.
      const k = t.landed || t.y <= t.floor + 0.01 ? 60 : 4;
      t.vr += (-k * t.rot - 7 * t.vr) * dt; t.rot += t.vr * dt;
      const goal = t.hover ? 0.18 : 0;
      t.lift += (goal - t.lift) * Math.min(dt * 12, 1);
      t.mesh.position.set(t.x, t.y + t.lift, t.hover ? 0.25 : 0);
      t.mesh.rotation.z = t.rot;
      t.mesh.rotation.x = t.hover ? -0.12 : 0;
      if (!t.landed || Math.abs(t.rot) > 0.002 || Math.abs(t.lift - goal) > 0.002) moving = true;
    }
    renderer.render(scene, camera);
    raf = moving && visible ? requestAnimationFrame(step) : 0;
    if (!raf) last = 0;
  }
  function kick() { if (!raf && visible) raf = requestAnimationFrame(step); }

  const ray = new Raycaster(), p = new Vector2();
  function pick(e) {
    const r = canvas.getBoundingClientRect();
    p.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(p, camera);
    const hit = ray.intersectObjects(tiles.map((t) => t.mesh))[0];
    return hit ? tiles.find((t) => t.mesh === hit.object) : null;
  }
  canvas.addEventListener("pointermove", (e) => {
    const t = pick(e);
    if (t !== hovered) { if (hovered) hovered.hover = false; hovered = t; if (t) t.hover = true; canvas.style.cursor = t ? "pointer" : ""; kick(); }
  });
  canvas.addEventListener("pointerleave", () => { if (hovered) { hovered.hover = false; hovered = null; kick(); } });
  canvas.addEventListener("click", (e) => { const t = pick(e); if (t) window.location.href = t.href; });
  new IntersectionObserver((e) => { visible = e[0].isIntersecting; kick(); }).observe(canvas);
  let timer;
  new ResizeObserver(() => { clearTimeout(timer); timer = setTimeout(() => { layout(); kick(); }, 120); }).observe(host);
  kick();
}
