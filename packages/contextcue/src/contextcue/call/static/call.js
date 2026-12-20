// The call page. Plain browser APIs, no libraries, so it works offline.
// The microphone is open only while a call is on; audio is never stored.
"use strict";

const TEXT = {
  en: {
    start: "Start conversation", end: "End conversation", idle: "Tap the circle or Start to talk with Aria",
    listening: "Listening", hearing: "Go on, I'm listening", thinking: "Thinking", speaking: "Speaking",
    typeHere: "Or type here…", send: "Send", clips: "Test clips", why: "Why this reply", hideWhy: "Hide",
    helped: "That helped", notNow: "Not now", noMic: "No microphone found. You can type, or play a test clip.",
    denied: "The microphone was blocked. Allow it in the browser, or type, or play a test clip.",
    secure: "The microphone needs a secure page: open it at 127.0.0.1 or over HTTPS.",
    lost: "Connection lost. Reload the page to talk again.",
    privacy: "The microphone is on only during a conversation. Nothing you say is recorded or saved; " +
      "the robot remembers the last few exchanges until you end the conversation.",
    hosted: " What you say is sent as text to the language model's provider.",
    scripted: "Offline demo: scripted replies (three situations and small talk)",
    simStt: "Simulated recognition: test clips only", simTts: "Simulated voice (chime)",
    voice: "Voice", hearingBy: "Recognition", chose: "What Aria decided", chatOnly: "Small talk: nothing to decide.",
    by: { llm: "chosen by the language model among the safe options", engine: "the engine's first choice" },
    excluded: "Ruled out", why2: "Why", status: "Stopped early",
  },
  it: {
    start: "Inizia a parlare", end: "Termina", idle: "Tocchi il cerchio o Inizia per parlare con Aria",
    listening: "In ascolto", hearing: "Dica pure, La ascolto", thinking: "Ci penso", speaking: "Sto parlando",
    typeHere: "Oppure scriva qui…", send: "Invia", clips: "Registrazioni di prova", why: "Perché questa risposta",
    hideWhy: "Nascondi", helped: "Mi è stato utile", notNow: "Non ora",
    noMic: "Nessun microfono trovato. Può scrivere, o ascoltare una registrazione di prova.",
    denied: "Il microfono è bloccato. Lo consenta nel browser, oppure scriva o usi una registrazione di prova.",
    secure: "Il microfono richiede una pagina sicura: la apra su 127.0.0.1 o in HTTPS.",
    lost: "Connessione persa. Ricarichi la pagina per parlare di nuovo.",
    privacy: "Il microfono è acceso solo durante la conversazione. Nulla di ciò che dice viene registrato o " +
      "salvato; il robot ricorda gli ultimi scambi finché non termina la conversazione.",
    hosted: " Ciò che dice viene inviato come testo al fornitore del modello linguistico.",
    scripted: "Demo offline: risposte preimpostate (tre situazioni e due chiacchiere)",
    simStt: "Riconoscimento simulato: solo registrazioni di prova", simTts: "Voce simulata (suono)",
    voice: "Voce", hearingBy: "Riconoscimento", chose: "Cosa ha deciso Aria",
    chatOnly: "Due chiacchiere: niente da decidere.",
    by: { llm: "scelto dal modello linguistico tra le opzioni sicure", engine: "la prima scelta del motore" },
    excluded: "Escluso", why2: "Perché", status: "Interrotto",
  },
};

const COLORS = {
  idle: "#b9b0a4", listening: "#5e8f72", hearing: "#3f7a58", thinking: "#c7913f", speaking: "#c0644a",
};

const $ = (id) => document.getElementById(id);
const state = {
  lang: "en", phase: "idle", live: false, info: null, ws: null, ctx: null, out: null, analyser: null,
  stream: null, node: null, sources: [], playEnd: 0, replyDone: true, dropping: false, gen: 0,
  decode: Promise.resolve(), level: 0, detail: null, vadPausedUntil: 0,
  pending: null,  // the utterance sent and not answered yet: a pause mid-sentence must not lose it
};
const t = (key) => TEXT[state.lang][key];

// ------------------------------------------------------------------ labels and text

function render() {
  document.documentElement.lang = state.lang;
  for (const b of document.querySelectorAll(".lang button")) b.classList.toggle("on", b.dataset.lang === state.lang);
  $("call-button").textContent = state.live ? t("end") : t("start");
  $("call-button").classList.toggle("live", state.live);
  $("orb-button").setAttribute("aria-label", state.live ? t("end") : t("start"));
  $("type-input").placeholder = t("typeHere");
  $("type-send").textContent = t("send");
  $("clips-label").textContent = t("clips");
  $("why-button").textContent = $("details").hidden ? t("why") : t("hideWhy");
  $("why-button").hidden = !state.detail;
  $("fb-yes").textContent = t("helped");
  $("fb-no").textContent = t("notNow");
  $("privacy").textContent = t("privacy") + (state.info && state.info.llm_hosted ? t("hosted") : "");
  setPhase(state.phase);
  renderLabels();
  renderDetail();
}

function renderLabels() {
  const info = state.info;
  const box = $("labels");
  box.replaceChildren();
  if (!info) return;
  const add = (text, sim) => {
    const span = document.createElement("span");
    span.className = "label" + (sim ? " sim" : "");
    span.textContent = text;
    box.append(span);
  };
  if (info.llm_scripted) add(t("scripted"), true);
  if (info.stt_simulated) add(t("simStt"), true);
  else if (info.stt) add(`${t("hearingBy")}: ${info.stt}`);
  if (info.tts_simulated) add(t("simTts"), true);
  else if (info.tts) add(`${t("voice")}: ${info.tts}`);
}

function setPhase(phase) {
  state.phase = phase;
  const hint = { idle: t("idle"), listening: t("listening"), hearing: t("hearing"), thinking: t("thinking"),
    speaking: "" }[phase];
  $("hint").textContent = hint || "";
  $("status").textContent = "";
}

function showLine(id, text) {
  const el = $(id);
  el.style.opacity = "0";
  setTimeout(() => { el.textContent = text; el.style.opacity = "1"; }, 120);
}

function renderDetail() {
  const body = $("details-body");
  body.replaceChildren();
  const d = state.detail;
  $("feedback").hidden = !(d && d.kind === "decision" && d.strategy);
  if (!d) return;
  const h = document.createElement("h3");
  h.textContent = t("chose");
  body.append(h);
  const p = (text, cls) => { const el = document.createElement("p"); el.textContent = text; if (cls) el.className = cls;
    el.style.margin = "4px 0"; body.append(el); };
  if (d.kind === "small_talk") { p(t("chatOnly"), "muted"); return; }
  if (d.kind === "status") { p(t("status"), "muted"); return; }
  if (d.description) p(`${d.description} (${t("by")[d.chosen_by] || d.chosen_by})`);
  if (d.explanation) p(`${t("why2")}: ${d.explanation}`, "muted");
  if (d.excluded && d.excluded.length) {
    const h2 = document.createElement("h3");
    h2.textContent = t("excluded");
    h2.style.marginTop = "10px";
    const ul = document.createElement("ul");
    for (const x of d.excluded) { const li = document.createElement("li"); li.textContent = `${x.description} — ${x.why}`;
      ul.append(li); }
    body.append(h2, ul);
  }
}

// ------------------------------------------------------------------ connection

async function loadInfo() {
  try {
    state.info = await (await fetch("api/info")).json();
  } catch { state.info = null; }
  $("console-link").hidden = !(state.info && state.info.console);
  const list = $("clip-list");
  list.replaceChildren();
  for (const s of (state.info ? state.info.samples : [])) {
    const b = document.createElement("button");
    b.type = "button";
    const tag = document.createElement("span");
    tag.className = "lang-tag";
    tag.textContent = s.language;
    b.append(tag, document.createTextNode(s.text));
    b.addEventListener("click", () => { b.closest("details").open = false; playSample(s.key); });
    list.append(b);
  }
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
  ws.addEventListener("open", () => ws.send(JSON.stringify({ type: "hello", language: state.lang })));
  ws.addEventListener("message", onMessage);
  ws.addEventListener("close", () => { if (state.live) { endCall(); } showLine("robot-line", t("lost")); });
  state.ws = ws;
  return ws;
}

function send(obj) {
  const ws = connect();
  const go = () => ws.send(typeof obj === "string" || obj instanceof ArrayBuffer ? obj : JSON.stringify(obj));
  if (ws.readyState === 1) go(); else ws.addEventListener("open", go, { once: true });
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
  if (["robot", "ignored"].includes(msg.type)) state.pending = null;  // answered (or nothing to answer)
  switch (msg.type) {
    case "state": setPhase(msg.state); break;
    case "ignored": setPhase(state.live ? "listening" : "idle"); break;
    case "user": showLine("you-line", `“${msg.text}”`); break;
    case "robot":
      state.replyDone = false;
      showLine("robot-line", msg.text);
      state.detail = msg.detail;
      render();
      break;
    case "done":
      state.decode = state.decode.then(() => { state.replyDone = true; maybeBackToListening(); });
      break;
    case "notice": $("hint").textContent = msg.text; break;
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
  showLine("you-line", "");
  state.dropping = false;
  state.pending = null;
  send({ type: "sample", key });
  setPhase("thinking");
}

// ------------------------------------------------------------------ the microphone and turn-taking

const WORKLET = `class Capture extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("capture", Capture);`;

const vad = { floor: 0.004, speaking: false, above: 0, below: 0, pre: [], buf: [], block: [], blockLen: 0, voiced: 0 };

async function startCall() {
  if (!window.isSecureContext) { showLine("robot-line", t("secure")); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { showLine("robot-line", t("noMic")); return; }
  const ctx = ensureAudio();
  await ctx.resume();
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
  } catch (err) {
    showLine("robot-line", err && err.name === "NotAllowedError" ? t("denied") : t("noMic"));
    return;
  }
  const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
  await ctx.audioWorklet.addModule(url);
  const node = new AudioWorkletNode(ctx, "capture");
  ctx.createMediaStreamSource(stream).connect(node);
  node.port.onmessage = (e) => onSamples(e.data);
  Object.assign(state, { stream, node, live: true });
  Object.assign(vad, { speaking: false, above: 0, below: 0, pre: [], buf: [], block: [], blockLen: 0 });
  connect();
  setPhase(state.sources.length ? "speaking" : "listening");
  render();
}

function endCall() {
  if (state.stream) for (const tr of state.stream.getTracks()) tr.stop();
  if (state.node) state.node.disconnect();
  Object.assign(state, { stream: null, node: null, live: false });
  if (["speaking", "thinking"].includes(state.phase)) interrupt();
  vad.speaking = false;
  setPhase("idle");
  render();
}

function onSamples(frame) {
  // 20 ms blocks at the context's rate
  vad.block.push(frame);
  vad.blockLen += frame.length;
  const size = Math.round(state.ctx.sampleRate * 0.02);
  if (vad.blockLen < size) return;
  const block = new Float32Array(vad.blockLen);
  let o = 0;
  for (const f of vad.block) { block.set(f, o); o += f.length; }
  vad.block = []; vad.blockLen = 0;
  onBlock(block);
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

// ------------------------------------------------------------------ the orb

const orb = $("orb");
const g = orb.getContext("2d");
const shown = { r: 0, color: COLORS.idle };
const outBuf = new Uint8Array(256);

function outputLevel() {
  if (!state.analyser) return 0;
  state.analyser.getByteTimeDomainData(outBuf);
  let s = 0;
  for (const v of outBuf) { const x = (v - 128) / 128; s += x * x; }
  return Math.sqrt(s / outBuf.length);
}

function draw(now) {
  const size = orb.width;
  const base = size * 0.3;
  let target = base;
  const phase = state.phase;
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduce) {
    if (phase === "hearing") target = base * (1.04 + Math.min(state.level * 6, 0.22));
    else if (phase === "speaking") target = base * (1.02 + Math.min(outputLevel() * 3.2, 0.2));
    else if (phase === "thinking") target = base * (1.0 + 0.035 * Math.sin(now / 380));
    else if (phase === "listening") target = base * (1.0 + 0.015 * Math.sin(now / 900));
  }
  shown.r += (target - shown.r) * 0.25;
  g.clearRect(0, 0, size, size);
  const color = COLORS[phase] || COLORS.idle;
  g.fillStyle = color;
  g.globalAlpha = 0.16;
  g.beginPath(); g.arc(size / 2, size / 2, shown.r * 1.28, 0, Math.PI * 2); g.fill();
  g.globalAlpha = 1;
  g.beginPath(); g.arc(size / 2, size / 2, shown.r, 0, Math.PI * 2); g.fill();
  if (phase === "thinking" && !reduce) {
    g.strokeStyle = "#fbf9f4";
    g.lineWidth = size * 0.012;
    g.lineCap = "round";
    g.beginPath();
    const a = now / 300;
    g.arc(size / 2, size / 2, shown.r * 0.55, a, a + Math.PI * 0.6);
    g.stroke();
  }
  requestAnimationFrame(draw);
}

// ------------------------------------------------------------------ wiring

$("call-button").addEventListener("click", () => (state.live ? endCall() : startCall()));
$("orb-button").addEventListener("click", () => {
  if (!state.live) startCall();
  else if (["speaking", "thinking"].includes(state.phase)) { interrupt(); setPhase("listening"); }
});
$("type-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("type-input").value.trim();
  if (!text) return;
  ensureAudio().resume();
  if (["speaking", "thinking"].includes(state.phase)) interrupt();
  state.dropping = false;
  state.pending = null;
  $("type-input").value = "";
  showLine("you-line", `“${text}”`);
  send({ type: "text", text });
  setPhase("thinking");
});
$("why-button").addEventListener("click", () => {
  $("details").hidden = !$("details").hidden;
  document.body.classList.toggle("why", !$("details").hidden);
  $("why-button").setAttribute("aria-expanded", String(!$("details").hidden));
  render();
});
for (const b of document.querySelectorAll(".feedback button")) {
  b.addEventListener("click", () => send({ type: "feedback", outcome: b.dataset.outcome }));
}
for (const b of document.querySelectorAll(".lang button")) {
  b.addEventListener("click", () => {
    state.lang = b.dataset.lang;
    if (state.ws && state.ws.readyState === 1) send({ type: "hello", language: state.lang });
    render();
  });
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && ["speaking", "thinking"].includes(state.phase)) { interrupt(); setPhase(state.live ? "listening" : "idle"); }
});

state.lang = (navigator.language || "en").toLowerCase().startsWith("it") ? "it" : "en";
render();
loadInfo();
requestAnimationFrame(draw);
