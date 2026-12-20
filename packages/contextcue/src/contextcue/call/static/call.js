// The call page. Plain browser APIs, no libraries, so it works offline.
// The microphone is open only while a call is on; audio is never stored.
"use strict";

const TEXT = {
  en: {
    start: "Start call", tapToTalk: "Tap to talk", listening: "Listening", hearing: "Listening", thinking: "Thinking",
    speaking: "Speaking", muted: "Muted", connecting: "Connecting", settings: "Settings", language: "Language",
    captions: "Show captions", typeTitle: "Type instead", typeHere: "Type a message", send: "Send",
    clips: "Test clips", clipsNote: "Play a recorded sentence as if you had said it. No microphone needed.",
    lastReply: "Last reply", noReply: "Nothing yet. Start a call, type, or play a test clip.",
    helped: "That helped", notNow: "Not now", robot: "Robot, for this call",
    robotNote: "Changes apply to this call only; the robot's graph is not changed.",
    states: "State", asGraph: "As in the graph", interests: "Interests", about: "About this demo",
    console: "Open the operator console", llm: "Language model", recognition: "Speech recognition", voice: "Voice",
    scripted: "scripted (offline demo)", simulated: "simulated", none: "none", demo: "Offline demo",
    chose: "Decided", chatOnly: "Small talk: nothing to decide.", status: "Stopped early",
    by: { llm: "chosen by the language model among the safe options", engine: "the engine's first choice" },
    excluded: "Ruled out", why: "Why", saved: "Saved",
    noMic: "No microphone found. Open Settings to type or play a test clip.",
    denied: "The microphone is blocked. Allow it in the browser, or open Settings to type.",
    secure: "The microphone needs a secure page: open it at 127.0.0.1 or over HTTPS.",
    lost: "Connection lost. Reload the page to talk again.",
    privacy: "The microphone is on only during a call. Nothing you say is recorded or saved; the robot remembers " +
      "the last few exchanges until you end the call.",
    hosted: " What you say is sent as text to the language model's provider.",
  },
  it: {
    start: "Inizia la chiamata", tapToTalk: "Tocchi per parlare", listening: "In ascolto", hearing: "In ascolto",
    thinking: "Ci penso", speaking: "Sto parlando", muted: "Microfono spento", connecting: "Connessione",
    settings: "Impostazioni", language: "Lingua", captions: "Mostra i sottotitoli", typeTitle: "Oppure scriva",
    typeHere: "Scriva un messaggio", send: "Invia", clips: "Registrazioni di prova",
    clipsNote: "Riproduce una frase registrata come se l'avesse detta Lei. Senza microfono.",
    lastReply: "Ultima risposta", noReply: "Ancora nulla. Inizi una chiamata, scriva o usi una registrazione.",
    helped: "Mi è stato utile", notNow: "Non ora", robot: "Il robot, per questa chiamata",
    robotNote: "Valgono solo per questa chiamata; il grafo del robot non cambia.",
    states: "Stato", asGraph: "Come nel grafo", interests: "Interessi", about: "Questa demo",
    console: "Apri la console dell'operatore", llm: "Modello linguistico", recognition: "Riconoscimento vocale",
    voice: "Voce", scripted: "preimpostato (demo offline)", simulated: "simulato", none: "nessuno",
    demo: "Demo offline", chose: "Deciso", chatOnly: "Due chiacchiere: niente da decidere.", status: "Interrotto",
    by: { llm: "scelto dal modello linguistico tra le opzioni sicure", engine: "la prima scelta del motore" },
    excluded: "Escluso", why: "Perché", saved: "Salvato",
    noMic: "Nessun microfono trovato. Apra le Impostazioni per scrivere o usare una registrazione.",
    denied: "Il microfono è bloccato. Lo consenta nel browser, oppure apra le Impostazioni per scrivere.",
    secure: "Il microfono richiede una pagina sicura: la apra su 127.0.0.1 o in HTTPS.",
    lost: "Connessione persa. Ricarichi la pagina per parlare di nuovo.",
    privacy: "Il microfono è acceso solo durante la chiamata. Nulla di ciò che dice viene registrato o salvato; " +
      "il robot ricorda gli ultimi scambi finché non termina la chiamata.",
    hosted: " Ciò che dice viene inviato come testo al fornitore del modello linguistico.",
  },
};

// One flat colour per state; the orb moves between them.
const COLORS = {
  idle: [205, 196, 182], listening: [143, 179, 154], hearing: [94, 154, 115], thinking: [214, 165, 92],
  speaking: [222, 128, 96],
};

const $ = (id) => document.getElementById(id);
const state = {
  lang: "en", phase: "idle", live: false, muted: false, info: null, ws: null, ctx: null, out: null, analyser: null,
  stream: null, node: null, sources: [], playEnd: 0, replyDone: true, dropping: false, gen: 0,
  decode: Promise.resolve(), level: 0, detail: null, vadPausedUntil: 0, pending: null, captions: false,
  started: 0, states: null, preset: "graph", you: "", robot: "", notice: "",
};
const t = (key) => TEXT[state.lang][key];
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

// ------------------------------------------------------------------ rendering

function render() {
  document.documentElement.lang = state.lang;
  document.body.classList.toggle("live", state.live);
  document.body.classList.toggle("idle", !state.live);
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = t(el.dataset.t);
  for (const b of document.querySelectorAll("#lang-switch button")) b.classList.toggle("on", b.dataset.lang === state.lang);
  $("start-label").textContent = t("start");
  $("start-button").hidden = state.live;
  $("controls").hidden = !state.live;
  $("timer").hidden = !state.live;
  $("orb-button").setAttribute("aria-label", state.live ? t("listening") : t("start"));
  $("open-settings").setAttribute("aria-label", t("settings"));
  $("settings-title").textContent = t("settings");
  $("type-input").placeholder = t("typeHere");
  $("mute-button").setAttribute("aria-pressed", String(state.muted));
  $("captions-toggle").checked = state.captions;
  $("demo-tag").textContent = t("demo");
  $("demo-tag").hidden = !(state.info && state.info.llm_scripted);
  renderSub();
  renderCaption();
  renderInfo();
  renderReply();
  renderRobot();
}

function renderSub() {
  let text = state.notice;
  if (!text) {
    if (!state.live) text = ["thinking", "speaking"].includes(state.phase) ? t(state.phase) : t("tapToTalk");
    else if (state.muted && ["listening", "hearing"].includes(state.phase)) text = t("muted");
    else text = t(state.phase) || "";
  }
  $("sub").textContent = text;
}

function setPhase(phase) {
  state.phase = phase;
  state.notice = "";
  renderSub();
}

function notice(text) {
  state.notice = text;
  renderSub();
}

function renderCaption() {
  const el = $("caption");
  el.hidden = !state.captions;
  el.replaceChildren();
  if (state.you) {
    const you = document.createElement("span");
    you.className = "you";
    you.textContent = `“${state.you}”`;
    el.append(you);
  }
  if (state.robot) el.append(document.createTextNode(state.robot));
}

function renderInfo() {
  const info = state.info;
  const list = $("facts");
  list.replaceChildren();
  if (!info) return;
  const row = (label, value, sim) => {
    const li = document.createElement("li");
    const a = document.createElement("span");
    a.textContent = label;
    const b = document.createElement("span");
    b.textContent = value;
    if (sim) b.className = "sim";
    li.append(a, b);
    list.append(li);
  };
  row(t("llm"), info.llm_scripted ? t("scripted") : info.llm || t("none"), info.llm_scripted);
  row(t("recognition"), info.stt_simulated ? `${t("simulated")} (${info.stt})` : info.stt || t("none"), info.stt_simulated);
  row(t("voice"), info.tts_simulated ? `${t("simulated")} (${info.tts})` : info.tts || t("none"), info.tts_simulated);
  $("privacy").textContent = t("privacy") + (info.llm_hosted ? t("hosted") : "");
  $("console-link").hidden = !info.console;
  const clips = $("clip-list");
  clips.replaceChildren();
  for (const s of info.samples) {
    const b = document.createElement("button");
    b.type = "button";
    const tag = document.createElement("span");
    tag.className = "lang-tag";
    tag.textContent = s.language;
    b.append(tag, document.createTextNode(s.text));
    b.addEventListener("click", () => { closeSettings(); playSample(s.key); });
    clips.append(b);
  }
}

function renderReply() {
  const box = $("last-reply");
  const d = state.detail;
  box.replaceChildren();
  $("feedback").hidden = !(d && d.kind === "decision" && d.strategy);
  const p = (text, cls) => { const el = document.createElement("p"); el.textContent = text; if (cls) el.className = cls;
    box.append(el); };
  if (!d) { p(t("noReply"), "muted"); return; }
  if (state.robot) p(state.robot);
  if (d.kind === "small_talk") { p(t("chatOnly"), "muted"); return; }
  if (d.kind === "status") { p(t("status"), "muted"); return; }
  if (d.description) p(`${t("chose")}: ${d.description}, ${t("by")[d.chosen_by] || d.chosen_by}.`, "muted");
  if (d.explanation) p(`${t("why")}: ${d.explanation}`, "muted");
  if (d.excluded && d.excluded.length) {
    p(`${t("excluded")}:`, "muted");
    const ul = document.createElement("ul");
    for (const x of d.excluded) { const li = document.createElement("li"); li.textContent = `${x.description}: ${x.why}`;
      ul.append(li); }
    box.append(ul);
  }
}

function chip(label, pressed, onClick) {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = label;
  b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", onClick);
  return b;
}

function renderRobot() {
  const info = state.info;
  const states = $("state-chips");
  const presets = $("preset-chips");
  states.replaceChildren();
  presets.replaceChildren();
  if (!info) return;
  const current = state.states;
  states.append(chip(t("asGraph"), current === null, () => applySettings({ states: null })));
  for (const s of info.states) {
    const on = current !== null && current.includes(s.id);
    states.append(chip(cap(s[state.lang]), on, () => {
      const base = current === null ? [] : [...current];
      const next = on ? base.filter((x) => x !== s.id) : [...base.filter((x) => x !== s.id), s.id];
      applySettings({ states: next });
    }));
  }
  for (const p of info.presets) {
    presets.append(chip(p[state.lang], state.preset === p.id, () => applySettings({ preset: p.id })));
  }
}

// ------------------------------------------------------------------ connection

async function loadInfo() {
  try { state.info = await (await fetch("api/info")).json(); } catch { state.info = null; }
  render();
}

function ensureAudio() {
  if (state.ctx) return state.ctx;
  const ctx = new AudioContext();
  const out = ctx.createGain();
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 512;
  out.connect(analyser);
  analyser.connect(ctx.destination);
  Object.assign(state, { ctx, out, analyser });
  return ctx;
}

function connect() {
  if (state.ws && state.ws.readyState <= 1) return state.ws;
  const url = new URL("ws", location.href);
  url.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(url);
  ws.binaryType = "arraybuffer";
  ws.addEventListener("open", () => {
    ws.send(JSON.stringify({ type: "hello", language: state.lang }));
    if (state.states !== null || state.preset !== "graph") {
      ws.send(JSON.stringify({ type: "settings", states: state.states, preset: state.preset }));
    }
  });
  ws.addEventListener("message", onMessage);
  ws.addEventListener("close", () => { if (state.live) endCall(); notice(t("lost")); });
  state.ws = ws;
  return ws;
}

function send(obj) {
  const ws = connect();
  const go = () => ws.send(obj instanceof ArrayBuffer ? obj : JSON.stringify(obj));
  if (ws.readyState === 1) go(); else ws.addEventListener("open", go, { once: true });
}

function applySettings(change) {
  if ("states" in change) state.states = change.states;
  if ("preset" in change) state.preset = change.preset;
  renderRobot();
  if (state.ws && state.ws.readyState <= 1) send({ type: "settings", states: state.states, preset: state.preset });
}

function onMessage(ev) {
  if (ev.data instanceof ArrayBuffer) {
    if (state.dropping) return;
    const gen = state.gen;
    const data = ev.data;
    state.decode = state.decode.then(() => schedule(data, gen)).catch(() => {});
    return;
  }
  const msg = JSON.parse(ev.data);
  if (["state", "ignored", "user"].includes(msg.type)) state.dropping = false;
  if (state.dropping && ["robot", "done"].includes(msg.type)) return;
  if (["robot", "ignored"].includes(msg.type)) state.pending = null;  // answered, or nothing to answer
  switch (msg.type) {
    case "state": setPhase(msg.state); break;
    case "ignored": setPhase(state.live ? "listening" : "idle"); break;
    case "user": state.you = msg.text; state.robot = ""; renderCaption(); break;
    case "robot":
      state.replyDone = false;
      state.robot = msg.text;
      state.detail = msg.detail;
      renderCaption();
      renderReply();
      break;
    case "done":
      state.decode = state.decode.then(() => { state.replyDone = true; maybeBackToListening(); });
      break;
    case "settings":
      state.states = state.states === null ? null : msg.states;
      state.preset = msg.preset;
      renderRobot();
      break;
    case "notice": {
      const note = document.createElement("p");
      note.className = "note";
      note.textContent = `${t("saved")}. ${msg.text}`;
      $("feedback").hidden = true;  // shown again with the next decision
      $("last-reply").append(note);
      break;
    }
  }
}

// ------------------------------------------------------------------ playback

async function schedule(data, gen) {
  const ctx = ensureAudio();
  const buf = await ctx.decodeAudioData(data);
  if (gen !== state.gen) return;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(state.out);
  const at = Math.max(ctx.currentTime + 0.04, state.playEnd);
  src.start(at);
  state.playEnd = at + buf.duration;
  state.sources.push(src);
  src.addEventListener("ended", () => {
    state.sources = state.sources.filter((s) => s !== src);
    maybeBackToListening();
  });
  setPhase("speaking");
}

function maybeBackToListening() {
  if (state.sources.length || !state.replyDone || state.phase === "hearing") return;
  setPhase(state.live ? "listening" : "idle");
}

function stopPlayback() {
  state.gen += 1;
  for (const s of state.sources) { try { s.stop(); } catch { /* already stopped */ } }
  state.sources = [];
  state.playEnd = 0;
  state.replyDone = true;
}

function interrupt() {
  stopPlayback();
  state.dropping = true;
  send({ type: "interrupt" });
}

async function playSample(key) {
  const ctx = ensureAudio();
  await ctx.resume();
  if (["speaking", "thinking"].includes(state.phase)) interrupt();
  const data = await (await fetch(`api/samples/${key}.wav`)).arrayBuffer();
  const buf = await ctx.decodeAudioData(data);
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(ctx.destination);  // the "user" speaks: not the robot's level
  const at = ctx.currentTime + 0.05;
  src.start(at);
  state.playEnd = at + buf.duration;
  state.vadPausedUntil = performance.now() + (buf.duration + 0.4) * 1000;  // do not hear the clip as speech
  state.dropping = false;
  state.pending = null;
  send({ type: "sample", key });
  setPhase("thinking");
}

function typed(text) {
  ensureAudio().resume();
  if (["speaking", "thinking"].includes(state.phase)) interrupt();
  state.dropping = false;
  state.pending = null;
  state.you = text;
  state.robot = "";
  renderCaption();
  send({ type: "text", text });
  setPhase("thinking");
}

// ------------------------------------------------------------------ the microphone and turn-taking

const WORKLET = `class Capture extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("capture", Capture);`;

const vad = { floor: 0.004, speaking: false, above: 0, below: 0, pre: [], buf: [], block: [], blockLen: 0, voiced: 0 };

async function startCall() {
  if (state.live) return;
  if (!window.isSecureContext) { notice(t("secure")); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { notice(t("noMic")); return; }
  const ctx = ensureAudio();
  await ctx.resume();
  notice(t("connecting"));
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  } catch (err) {
    notice(err && err.name === "NotAllowedError" ? t("denied") : t("noMic"));
    return;
  }
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await ctx.audioWorklet.addModule(url);
  const node = new AudioWorkletNode(ctx, "capture");
  ctx.createMediaStreamSource(stream).connect(node);
  node.port.onmessage = (e) => onSamples(e.data);
  Object.assign(state, { stream, node, live: true, muted: false, started: performance.now() });
  Object.assign(vad, { speaking: false, above: 0, below: 0, pre: [], buf: [], block: [], blockLen: 0 });
  connect();
  render();
  setPhase(state.sources.length ? "speaking" : "listening");
}

function endCall() {
  if (state.stream) for (const tr of state.stream.getTracks()) tr.stop();
  if (state.node) state.node.disconnect();
  Object.assign(state, { stream: null, node: null, live: false, muted: false, pending: null });
  if (["speaking", "thinking"].includes(state.phase)) interrupt();
  vad.speaking = false;
  render();
  setPhase("idle");
}

function toggleMute() {
  state.muted = !state.muted;
  if (state.stream) for (const tr of state.stream.getAudioTracks()) tr.enabled = !state.muted;
  if (state.muted && vad.speaking) { vad.speaking = false; vad.buf = []; setPhase("listening"); }
  render();
}

function onSamples(frame) {
  vad.block.push(frame);
  vad.blockLen += frame.length;
  const size = Math.round(state.ctx.sampleRate * 0.02);  // 20 ms blocks
  if (vad.blockLen < size) return;
  const block = new Float32Array(vad.blockLen);
  let o = 0;
  for (const f of vad.block) { block.set(f, o); o += f.length; }
  vad.block = []; vad.blockLen = 0;
  if (!state.muted) onBlock(block);
}

function rms(a) { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * a[i]; return Math.sqrt(s / a.length); }

function onBlock(block) {
  const r = rms(block);
  const robotBusy = state.phase === "speaking";
  if (!robotBusy) state.level = r;
  if (performance.now() < state.vadPausedUntil) return;
  // Louder and longer to interrupt the robot, so its own voice (after echo cancellation) does not.
  const threshold = Math.max(vad.floor * (robotBusy ? 6 : 3.5), robotBusy ? 0.035 : 0.012);
  if (!vad.speaking) {
    vad.pre.push(block);
    if (vad.pre.length > 15) vad.pre.shift();  // 300 ms before the start
    if (r > threshold) {
      vad.above += 1;
      if (vad.above >= (robotBusy ? 10 : 4)) beginUtterance();
    } else {
      vad.above = 0;
      vad.floor = 0.97 * vad.floor + 0.03 * Math.min(r, 0.03);
    }
    return;
  }
  vad.buf.push(block);
  if (r > threshold * 0.6) { vad.below = 0; vad.voiced += 1; } else { vad.below += 1; }
  const seconds = (vad.buf.length * block.length) / state.ctx.sampleRate;
  if (vad.below >= 38 || seconds > 20) endUtterance();  // 760 ms of quiet ends the turn
}

function beginUtterance() {
  if (["speaking", "thinking"].includes(state.phase) || state.sources.length) interrupt();
  vad.speaking = true;
  vad.buf = vad.pre.slice();
  vad.pre = [];
  vad.below = 0;
  vad.voiced = vad.above;
  vad.above = 0;
  setPhase("hearing");
}

function endUtterance() {
  vad.speaking = false;
  const blocks = vad.buf;
  vad.buf = [];
  if (vad.voiced < 12) { setPhase(state.live ? "listening" : "idle"); return; }  // under ~250 ms of voice
  const n = blocks.reduce((k, b) => k + b.length, 0);
  const all = new Float32Array(n);
  let o = 0;
  for (const b of blocks) { all.set(b, o); o += b.length; }
  state.dropping = false;
  let pcm = new Int16Array(toPcm16k(all, state.ctx.sampleRate));
  if (state.pending) {  // the user paused, then went on before the robot answered: send both parts together
    const joined = new Int16Array(state.pending.length + 4800 + pcm.length);  // with 0.3 s between them
    joined.set(state.pending, 0);
    joined.set(pcm, state.pending.length + 4800);
    pcm = joined;
  }
  state.pending = pcm;
  send(pcm.buffer);
  setPhase("thinking");
}

function toPcm16k(input, rate) {
  const ratio = rate / 16000;
  const out = new Int16Array(Math.floor(input.length / ratio));
  for (let i = 0; i < out.length; i++) {
    const x = i * ratio;
    const j = Math.floor(x);
    const v = input[j] + ((input[j + 1] ?? input[j]) - input[j]) * (x - j);
    out[i] = Math.max(-32768, Math.min(32767, Math.round(v * 32767)));
  }
  return out.buffer;
}

// ------------------------------------------------------------------ the orb: a living blob, flat colours

const orb = $("orb");
const g = orb.getContext("2d");
const look = { color: [...COLORS.idle], amp: 0.012, speed: 1, scale: 1, energy: 0 };
const outBuf = new Uint8Array(256);
const WAVES = [[2, 0.9, 1.0], [3, 0.6, -1.3], [5, 0.35, 1.7], [7, 0.18, -2.3]];  // [lobes, weight, speed]

function outputLevel() {
  if (!state.analyser) return 0;
  state.analyser.getByteTimeDomainData(outBuf);
  let s = 0;
  for (const v of outBuf) { const x = (v - 128) / 128; s += x * x; }
  return Math.sqrt(s / outBuf.length);
}

function blob(cx, cy, r, amp, time, offset) {
  g.beginPath();
  const steps = 120;
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    let d = 0;
    for (const [k, w, sp] of WAVES) d += w * Math.sin(k * a + time * sp + offset * k);
    const rr = r * (1 + amp * d);
    const x = cx + rr * Math.cos(a);
    const y = cy + rr * Math.sin(a);
    if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
  }
  g.closePath();
  g.fill();
}

let clock = 0;
let last = performance.now();
function draw(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const phase = state.phase;
  const out = phase === "speaking" ? outputLevel() : 0;
  const mic = phase === "hearing" ? state.level : 0;
  const energy = Math.min(1, out * 4 + mic * 10);
  look.energy += (energy - look.energy) * 0.18;
  const target = {
    idle: [0.014, 0.35, 1.0], listening: [0.022, 0.55, 1.0], hearing: [0.035, 1.0, 1.04],
    thinking: [0.028, 2.2, 0.97], speaking: [0.03, 1.2, 1.02],
  }[phase] || [0.014, 0.35, 1];
  const muted = state.live && state.muted;
  look.amp += ((muted ? 0.006 : target[0] + look.energy * 0.09) - look.amp) * 0.08;
  look.speed += (target[1] - look.speed) * 0.05;
  look.scale += ((target[2] + look.energy * 0.06) - look.scale) * 0.12;
  const goal = muted ? COLORS.idle : COLORS[phase] || COLORS.idle;
  for (let i = 0; i < 3; i++) look.color[i] += (goal[i] - look.color[i]) * 0.06;
  if (!reduce) clock += dt * look.speed;

  const size = orb.width;
  const c = size / 2;
  const r = size * 0.3 * look.scale;
  const [R, G, B] = look.color.map(Math.round);
  g.clearRect(0, 0, size, size);
  g.fillStyle = `rgb(${R}, ${G}, ${B})`;
  g.globalAlpha = 0.1;
  blob(c, c, r * 1.42, look.amp * 1.6, clock * 0.8, 2.1);
  g.globalAlpha = 0.18;
  blob(c, c, r * 1.2, look.amp * 1.3, clock * 0.9, 1.1);
  g.globalAlpha = 1;
  blob(c, c, r, look.amp, clock, 0);

  if (state.live) {
    const s = Math.floor((now - state.started) / 1000);
    $("timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }
  requestAnimationFrame(draw);
}

// ------------------------------------------------------------------ settings sheet

let lastFocus = null;
function openSettings() {
  lastFocus = document.activeElement;
  $("settings").hidden = false;
  $("scrim").hidden = false;
  $("close-settings").focus();
}
function closeSettings() {
  $("settings").hidden = true;
  $("scrim").hidden = true;
  if (lastFocus) lastFocus.focus();
}

// ------------------------------------------------------------------ wiring

$("start-button").addEventListener("click", startCall);
$("end-button").addEventListener("click", endCall);
$("mute-button").addEventListener("click", toggleMute);
$("orb-button").addEventListener("click", () => {
  if (!state.live) startCall();
  else if (["speaking", "thinking"].includes(state.phase)) { interrupt(); setPhase("listening"); }
});
$("open-settings").addEventListener("click", openSettings);
$("close-settings").addEventListener("click", closeSettings);
$("scrim").addEventListener("click", closeSettings);
$("captions-toggle").addEventListener("change", (e) => { state.captions = e.target.checked; renderCaption(); });
$("type-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("type-input").value.trim();
  if (!text) return;
  $("type-input").value = "";
  typed(text);
});
for (const b of document.querySelectorAll("#feedback button")) {
  b.addEventListener("click", () => send({ type: "feedback", outcome: b.dataset.outcome }));
}
for (const b of document.querySelectorAll("#lang-switch button")) {
  b.addEventListener("click", () => {
    state.lang = b.dataset.lang;
    if (state.ws && state.ws.readyState === 1) send({ type: "hello", language: state.lang });
    render();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!$("settings").hidden) closeSettings();
  else if (["speaking", "thinking"].includes(state.phase)) { interrupt(); setPhase(state.live ? "listening" : "idle"); }
});

state.lang = (navigator.language || "en").toLowerCase().startsWith("it") ? "it" : "en";
render();
loadInfo();
requestAnimationFrame(draw);
