// ---- edit these when the coin is live (or: python build.py --ca <mint>) ----
const CONFIG = {
  ca: "", // $FINGER mint address. empty = "coming soon", copy disabled, buy/chart links hidden
  x: "", // full https:// urls. empty = hidden everywhere
  pump: "",
  dex: "",
  telegram: "",
};

// ---------------------------------------------------------------------------------------------
const DATA = Object.assign({ brand: {}, memes: [] }, window.FINGER || {});
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
const pick = (a) => a[Math.floor(Math.random() * a.length)];
const store = {
  get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode: still works, just not saved */ } },
};

let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 1800);
}

// ------------------------------------------------------------------ config -> page
const url = (k) => (typeof CONFIG[k] === "string" && /^https:\/\//.test(CONFIG[k].trim()) ? CONFIG[k].trim() : "");
const CA = (CONFIG.ca || "").trim();

function applyConfig() {
  for (const n of $$("[data-needs]")) n.hidden = !url(n.dataset.needs);
  for (const a of $$("a[data-link]")) {
    const u = url(a.dataset.link);
    if (u) a.href = u;
    else a.removeAttribute("href");
  }
  const code = $("#ca");
  const copy = $("#copy-ca");
  code.textContent = CA || "coming soon";
  code.classList.toggle("empty", !CA);
  copy.disabled = !CA;
  for (const n of $$("[data-when-no-ca]")) n.hidden = !!CA;
  const chip = $("#ca-chip");
  chip.hidden = !CA;
  if (CA) $(".cc-v", chip).textContent = `${CA.slice(0, 4)}…${CA.slice(-4)}`;
}

async function copyCa() {
  if (!CA) return;
  try {
    await navigator.clipboard.writeText(CA);
  } catch {
    const r = document.createRange();
    r.selectNodeContents($("#ca"));
    const s = getSelection();
    s.removeAllRanges();
    s.addRange(r);
    document.execCommand("copy");
    s.removeAllRanges();
  }
  for (const b of [$("#copy-ca"), $("#ca-chip b")]) {
    b.textContent = "copied ☝";
    setTimeout(() => (b.textContent = "copy"), 1400);
  }
  toast("ca copied. press it.");
}

// ------------------------------------------------------------------ sound (webaudio, no files)
let actx = null;
let soundOn = store.get("fatfinger.sound", "1") === "1";
let noiseBuf = null;

function audio() {
  if (!soundOn) return null;
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return null;
  if (!actx) {
    actx = new AC();
    noiseBuf = actx.createBuffer(1, actx.sampleRate * 0.5, actx.sampleRate);
    const d = noiseBuf.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  }
  if (actx.state === "suspended") actx.resume();
  return actx;
}

function env(ctx, t, peak, attack, decay) {
  const g = ctx.createGain();
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(peak, t + attack);
  g.gain.exponentialRampToValueAtTime(0.0001, t + attack + decay);
  return g;
}

function tone(ctx, out, t, type, f0, f1, dur, peak) {
  const o = ctx.createOscillator();
  o.type = type;
  o.frequency.setValueAtTime(f0, t);
  o.frequency.exponentialRampToValueAtTime(f1, t + dur);
  const g = env(ctx, t, peak, 0.003, dur);
  o.connect(g).connect(out);
  o.start(t);
  o.stop(t + dur + 0.05);
}

function noise(ctx, out, t, type, freq, q, dur, peak) {
  const s = ctx.createBufferSource();
  s.buffer = noiseBuf;
  const f = ctx.createBiquadFilter();
  f.type = type;
  f.frequency.value = freq;
  f.Q.value = q;
  const g = env(ctx, t, peak, 0.002, dur);
  s.connect(f).connect(g).connect(out);
  s.start(t, Math.random() * 0.3);
  s.stop(t + dur + 0.05);
}

function sound(kind) {
  const ctx = audio();
  if (!ctx) return;
  const t = ctx.currentTime + 0.005;
  const out = ctx.createGain();
  out.gain.value = 0.9;
  const comp = ctx.createDynamicsCompressor();
  out.connect(comp).connect(ctx.destination);
  const p = 1 + (Math.random() - 0.5) * 0.08; // a little pitch wobble so a hundred presses don't drone
  if (kind === "down") {
    tone(ctx, out, t, "sine", 150 * p, 42, 0.16, 0.95); // the thump
    tone(ctx, out, t, "triangle", 920 * p, 260, 0.045, 0.22); // plastic clack
    noise(ctx, out, t, "bandpass", 3200 * p, 1.4, 0.035, 0.7); // the click
    noise(ctx, out, t, "lowpass", 600, 0.7, 0.07, 0.35); // body
  } else if (kind === "up") {
    tone(ctx, out, t, "triangle", 1500 * p, 700, 0.03, 0.12);
    noise(ctx, out, t, "highpass", 4200, 0.8, 0.025, 0.28);
  } else if (kind === "stamp") {
    tone(ctx, out, t, "sine", 95, 30, 0.32, 1);
    tone(ctx, out, t + 0.01, "square", 180, 60, 0.08, 0.18);
    noise(ctx, out, t, "lowpass", 900, 0.6, 0.18, 0.8);
    noise(ctx, out, t, "bandpass", 2400, 1, 0.05, 0.4);
  }
}

function setSound(on) {
  soundOn = on;
  store.set("fatfinger.sound", on ? "1" : "0");
  const b = $("#snd");
  b.setAttribute("aria-pressed", String(on));
  b.setAttribute("aria-label", on ? "sound on" : "sound off");
  b.title = on ? "sound: on" : "sound: off";
}

// ------------------------------------------------------------------ the button
const KEY = "fatfinger.presses";
const STAMP_EVERY = 10;
const POPS = ["press it.", "the finger knows.", "one finger. one press.", "finger on the button", "it was always the finger.", "only points up.", "☝"];
const btn = $("#buy-btn");
const finger = $("#finger");
const hero = $(".hero-in");
const countEl = $("#count");
let presses = Math.max(0, parseInt(store.get(KEY, "0"), 10) || 0);
let isDown = false;
let lastPress = -1e9;

const fmt = (n) => (n > 999999 ? String(n) : String(n).padStart(6, "0"));
countEl.textContent = fmt(presses);

function down() {
  if (isDown) return;
  isDown = true;
  lastPress = performance.now();
  btn.classList.add("down");
  presses += 1;
  store.set(KEY, String(presses));
  countEl.textContent = fmt(presses);
  const lcd = countEl.parentElement;
  lcd.classList.remove("bump");
  void lcd.offsetWidth;
  lcd.classList.add("bump");
  sound("down");
  slam();
  if (presses % STAMP_EVERY === 0) setTimeout(stamp, 140);
  else pop();
  if (navigator.vibrate) navigator.vibrate(12);
}

function up() {
  if (!isDown) return;
  isDown = false;
  btn.classList.remove("down");
  sound("up");
}

function slam() {
  finger.animate(
    [
      { transform: "perspective(900px) translateY(0) rotateX(0deg) scale(1, 1)" },
      { transform: "perspective(900px) translateY(7%) rotateX(16deg) scale(1.05, .86)", offset: 0.28 },
      { transform: "perspective(900px) translateY(-2.5%) rotateX(-3deg) scale(.97, 1.04)", offset: 0.62 },
      { transform: "perspective(900px) translateY(0) rotateX(0deg) scale(1, 1)" },
    ],
    { duration: 360, easing: "cubic-bezier(.2,.8,.3,1)" },
  );
  if (REDUCED) return;
  const k = 7;
  hero.animate(
    [0, 1, 2, 3, 4, 5].map((i) => ({ transform: i === 5 ? "none" : `translate(${(Math.random() - 0.5) * k * (1 - i / 5) * 2}px, ${(Math.random() - 0.2) * k * (1 - i / 5) * 2}px)` })),
    { duration: 230, easing: "linear" },
  );
}

function pop() {
  const layer = $("#pops");
  if (layer.childElementCount > 6) layer.firstElementChild.remove();
  const b = btn.getBoundingClientRect();
  const h = layer.getBoundingClientRect();
  const s = document.createElement("span");
  s.className = "pop";
  s.textContent = pick(POPS);
  layer.append(s);
  const x = b.left - h.left + b.width / 2;
  const y = b.top - h.top + b.height * 0.25;
  const dx = (Math.random() - 0.5) * Math.min(520, h.width * 0.8);
  const rot = (Math.random() - 0.5) * 22;
  s.style.left = `${x}px`;
  s.style.top = `${y}px`;
  const a = s.animate(
    [
      { transform: `translate(-50%, 0) scale(.4) rotate(${rot}deg)`, opacity: 0 },
      { transform: `translate(calc(-50% + ${dx * 0.55}px), -90px) scale(1.12) rotate(${rot}deg)`, opacity: 1, offset: 0.25 },
      { transform: `translate(calc(-50% + ${dx}px), -220px) scale(1) rotate(${rot * 1.4}deg)`, opacity: 0 },
    ],
    { duration: REDUCED ? 700 : 1100, easing: "cubic-bezier(.2,.7,.3,1)" },
  );
  a.onfinish = () => s.remove();
}

let stampAnim = null;
function stamp() {
  const st = $("#stamp");
  sound("stamp");
  $("#say").textContent = "fat fingered.";
  if (stampAnim) stampAnim.cancel();
  stampAnim = st.animate(
    [
      { opacity: 0, transform: "scale(2.6)" },
      { opacity: 1, transform: "scale(.94)", offset: 0.12 },
      { opacity: 1, transform: "scale(1)", offset: 0.2 },
      { opacity: 1, transform: "scale(1)", offset: 0.78 },
      { opacity: 0, transform: "scale(1.04)" },
    ],
    { duration: 1500, easing: "ease-out" },
  );
  if (!REDUCED) {
    document.body.animate(
      [{ transform: "translate(0,0)" }, { transform: "translate(-6px,5px)" }, { transform: "translate(5px,-4px)" }, { transform: "translate(-3px,2px)" }, { transform: "none" }],
      { duration: 260, delay: 150 },
    );
  }
}

btn.addEventListener("pointerdown", (e) => {
  if (e.button !== 0) return;
  e.preventDefault();
  try { btn.setPointerCapture(e.pointerId); } catch { /* fine */ }
  down();
});
btn.addEventListener("pointerup", up);
addEventListener("pointerup", up); // released off the button / capture lost: never leave it stuck down
btn.addEventListener("pointercancel", up);
btn.addEventListener("lostpointercapture", up);
btn.addEventListener("contextmenu", (e) => e.preventDefault());
btn.addEventListener("click", (e) => {
  // pointer + keyboard presses are handled on down/up; this catches screen-reader activation (no pointer, no key)
  if (e.detail === 0 && performance.now() - lastPress > 400) {
    down();
    setTimeout(up, 90);
  }
});

// space anywhere while the button is on screen (not while typing or on another control), enter/space on the button
let keyHeld = false;
document.addEventListener("keydown", (e) => {
  if (e.key !== " " && e.key !== "Enter") return;
  const t = e.target;
  const onBtn = t === btn;
  const free = t === document.body || t === document.documentElement || t === null;
  if (!(onBtn || (free && e.key === " " && heroOnScreen()))) return;
  e.preventDefault();
  if (e.repeat) return;
  keyHeld = true;
  down();
});
document.addEventListener("keyup", (e) => {
  if ((e.key === " " || e.key === "Enter") && keyHeld) {
    e.preventDefault();
    keyHeld = false;
    up();
  }
});
window.addEventListener("blur", () => { keyHeld = false; up(); });

function heroOnScreen() {
  const r = btn.getBoundingClientRect();
  return r.bottom > 0 && r.top < innerHeight;
}

// ------------------------------------------------------------------ poses + memes
function poses() {
  const p = (DATA.brand && DATA.brand.poses) || {};
  for (const f of $$("[data-pose]")) {
    const [name, alt] = (f.dataset.pose.split(";").map((s) => s.split("=")).find(([n]) => p[n]) || []);
    const src = name && p[name];
    if (src) $("img", f).alt = alt || "";
    if (!src) continue;
    $("img", f).src = src;
    f.hidden = false;
  }
}

let memeIdx = 0;
function memes() {
  const list = Array.isArray(DATA.memes) ? DATA.memes.filter((m) => m && m.src) : [];
  const sec = $("#memes");
  if (!list.length) return;
  const ul = $("#gallery");
  const FIRST = 12;
  list.forEach((m, i) => {
    const li = document.createElement("li");
    li.hidden = i >= FIRST;
    const b = document.createElement("button");
    b.type = "button";
    b.setAttribute("aria-label", `open meme: ${m.title || m.file}`);
    const img = document.createElement("img");
    img.src = m.thumb || m.src;
    img.alt = m.alt || m.title || "";
    img.loading = "lazy";
    img.decoding = "async";
    img.width = m.w || 1080;
    img.height = m.h || 1080;
    b.append(img);
    b.addEventListener("click", () => openMeme(list, i));
    li.append(b);
    ul.append(li);
  });
  if (list.length > FIRST) {
    const more = document.createElement("p");
    more.className = "more";
    const mb = document.createElement("button");
    mb.type = "button";
    mb.className = "btn";
    mb.textContent = `show all ${list.length}`;
    mb.addEventListener("click", () => {
      for (const li of ul.children) li.hidden = false;
      more.remove();
    });
    more.append(mb);
    ul.after(more);
  }
  sec.hidden = false;
  const v = $("#viewer");
  v.addEventListener("click", (e) => {
    if (e.target === v || e.target.closest("[data-close]")) v.close();
    const s = e.target.closest("[data-step]");
    if (s) openMeme(list, (memeIdx + Number(s.dataset.step) + list.length) % list.length);
  });
  v.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") openMeme(list, (memeIdx + 1) % list.length);
    if (e.key === "ArrowLeft") openMeme(list, (memeIdx - 1 + list.length) % list.length);
  });
}

function openMeme(list, i) {
  memeIdx = i;
  const m = list[i];
  const img = $("#v-img");
  img.src = m.view || m.src;
  img.alt = m.alt || m.title || "";
  const dl = $("#v-dl");
  dl.href = m.src;
  dl.setAttribute("download", m.file || "fat-finger.png");
  const v = $("#viewer");
  if (!v.open) v.showModal();
}

// ------------------------------------------------------------------ boot
applyConfig();
poses();
memes();
setSound(soundOn);
$("#snd").addEventListener("click", () => {
  setSound(!soundOn);
  if (soundOn) sound("up");
});
for (const b of $$("#copy-ca, #ca-chip")) b.addEventListener("click", copyCa);
const nav = $(".nav");
const onScroll = () => nav.classList.toggle("solid", scrollY > 30);
addEventListener("scroll", onScroll, { passive: true });
onScroll();
