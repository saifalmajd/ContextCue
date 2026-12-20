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
    mute: "Mute", unmute: "Unmute", end: "End call", tabGeneral: "General", tabReply: "Reply",
    tabRobot: "Robot", tabAbout: "About", captionsNote: "Show what you and Aria say", privacyTitle: "Privacy",
    footnote: "Aria can get things wrong. The robot's own rules always have the last word.",
    said: "Aria said", you: "You said", tabModel: "Model",
    modelNote: "Who writes Aria's words. The robot's rules decide what she may suggest, whichever model you pick.",
    modelTitle: "Model", localOnly: "Nothing you say leaves this computer.",
    sentTo: (who) => `What you say is sent as text to ${who}.`, unavailable: "Not set up",
    providers: {
      demo: ["Offline demo", "Scripted replies for three situations and small talk."],
      claude: ["Claude, with your Claude Code login", "Uses your Claude subscription through the claude command."],
      anthropic: ["Claude API", "Billed to your API key or ant login."],
      gemini: ["Gemini", "Google's API, with your key."],
      groq: ["Groq", "Open models on Groq, with your key."],
      openrouter: ["OpenRouter", "Models on OpenRouter, with your key."],
      ollama: ["Ollama", "A model running on this computer."],
    },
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
    mute: "Silenzia", unmute: "Riattiva", end: "Termina", tabGeneral: "Generale", tabReply: "Risposta",
    tabRobot: "Robot", tabAbout: "Info", captionsNote: "Mostra ciò che dite Lei e Aria", privacyTitle: "Privacy",
    footnote: "Aria può sbagliare. Le regole del robot hanno sempre l'ultima parola.",
    said: "Aria ha detto", you: "Lei ha detto", tabModel: "Modello",
    modelNote: "Chi scrive le parole di Aria. Le regole del robot decidono cosa può proporre, con qualunque modello.",
    modelTitle: "Modello", localOnly: "Nulla di ciò che dice lascia questo computer.",
    sentTo: (who) => `Ciò che dice viene inviato come testo a ${who}.`, unavailable: "Non configurato",
    providers: {
      demo: ["Demo offline", "Risposte preimpostate per tre situazioni e due chiacchiere."],
      claude: ["Claude, con l'accesso di Claude Code", "Usa il Suo abbonamento Claude tramite il comando claude."],
      anthropic: ["Claude API", "Addebitato alla Sua chiave API o all'accesso ant."],
      gemini: ["Gemini", "L'API di Google, con la Sua chiave."],
      groq: ["Groq", "Modelli aperti su Groq, con la Sua chiave."],
      openrouter: ["OpenRouter", "Modelli su OpenRouter, con la Sua chiave."],
      ollama: ["Ollama", "Un modello in esecuzione su questo computer."],
    },
  },
};

const $ = (id) => document.getElementById(id);
const state = {
  lang: "en", phase: "idle", live: false, muted: false, info: null, ws: null, ctx: null, out: null, analyser: null,
  stream: null, node: null, sources: [], playEnd: 0, replyDone: true, dropping: false, gen: 0,
  decode: Promise.resolve(), level: 0, detail: null, vadPausedUntil: 0, pending: null, captions: false,
  started: 0, states: null, preset: "graph", you: "", robot: "", notice: "", tab: "general", saved: "",
  model: localStorage.getItem("contextcue.model"), flags: null,
};
const COMPANY = { claude: "Anthropic", anthropic: "Anthropic", gemini: "Google", groq: "Groq", openrouter: "OpenRouter" };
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
  $("mute-button").hidden = !state.live;
  $("end-button").hidden = !state.live;
  $("mute-label").textContent = state.muted ? t("unmute") : t("mute");
  $("end-label").textContent = t("end");
  $("orb-button").setAttribute("aria-label", state.live ? t("listening") : t("start"));
  $("settings-title").textContent = t("settings");
  $("type-input").placeholder = t("typeHere");
  $("type-send").setAttribute("aria-label", t("send"));
  $("mute-button").setAttribute("aria-pressed", String(state.muted));
  $("captions-toggle").checked = state.captions;
  $("demo-tag").textContent = t("demo");
  $("demo-tag").hidden = !flags().scripted;
  $("footnote").textContent = t("footnote");
  renderTabs();
  renderSub();
  renderCaption();
  renderInfo();
  renderReply();
  renderRobot();
  renderModels();
}

// The model this call uses, and what that means for the page: scripted replies, words leaving the computer.
function flags() {
  if (state.flags) return state.flags;
  const info = state.info || {};
  return { model: info.model, name: info.llm_name, scripted: Boolean(info.llm_scripted), hosted: Boolean(info.llm_hosted) };
}

function providerOf(spec) { return spec ? String(spec).split(":")[0] : ""; }

function modelLabel(m) { return m === "scripted" ? "Scripted" : (/^[a-z]+$/.test(m) ? cap(m) : m); }

function privacyLine() {
  const f = flags();
  const who = COMPANY[providerOf(f.model)];
  if (!f.hosted) return t("localOnly");
  return who ? t("sentTo")(who) : t("hosted").trim();  // a provider chain from the environment: no single company
}

function renderModels() {
  const info = state.info;
  const list = $("provider-list");
  const chips = $("model-chips");
  list.replaceChildren();
  chips.replaceChildren();
  if (!info || !info.providers) return;
  const current = flags().model || "";
  const active = providerOf(current);
  for (const p of info.providers) {
    const [title, sub] = t("providers")[p.id] || [p.id, ""];
    const b = document.createElement("button");
    b.type = "button";
    b.className = "option";
    b.disabled = !p.available;
    b.setAttribute("aria-pressed", String(p.id === active));
    const dot = document.createElement("span");
    dot.className = "dot";
    const text = document.createElement("span");
    text.className = "stack";
    const strong = document.createElement("span");
    strong.textContent = title;
    const small = document.createElement("small");
    small.textContent = p.available ? sub : `${t("unavailable")}: ${p.needs}`;
    text.append(strong, small);
    b.append(dot, text);
    b.addEventListener("click", () => {
      if (p.id === active) return;
      applySettings({ model: p.id === "demo" ? "demo" : `${p.id}:${p.models[0]}` });
    });
    list.append(b);
  }
  const chosen = info.providers.find((p) => p.id === active);
  $("model-chips").previousElementSibling.hidden = !chosen || chosen.models.length < 2;
  if (chosen && chosen.models.length > 1) {
    for (const m of chosen.models) {
      const spec = `${chosen.id}:${m}`;
      chips.append(chip(modelLabel(m), spec === current, () => applySettings({ model: spec })));
    }
  }
  $("model-privacy").textContent = privacyLine();
}

function renderTabs() {
  for (const b of document.querySelectorAll("#tabs button")) b.setAttribute("aria-selected", String(b.dataset.tab === state.tab));
  for (const p of document.querySelectorAll(".pane")) p.hidden = p.dataset.pane !== state.tab;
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
    const div = document.createElement("div");
    div.className = "row";
    const a = document.createElement("span");
    a.textContent = label;
    const b = document.createElement("span");
    b.textContent = value;
    if (sim) b.className = "sim";
    div.append(a, b);
    list.append(div);
  };
  const f = flags();
  row(t("llm"), f.scripted ? t("scripted") : f.name || f.model || t("none"), f.scripted);
  row(t("recognition"), info.stt || t("none"), info.stt_simulated);  // a simulated provider says so in its name
  row(t("voice"), info.tts || t("none"), info.tts_simulated);
  $("privacy").textContent = `${t("privacy")} ${privacyLine()}`;
  $("console-link").hidden = !info.console;
  const clips = $("clip-list");
  clips.replaceChildren();
  for (const s of info.samples) {
    const b = document.createElement("button");
    b.type = "button";
    const tag = document.createElement("span");
    tag.className = "lang-tag";
    tag.textContent = s.language;
    const text = document.createElement("span");
    text.textContent = s.text;
    b.append(tag, text);
    b.addEventListener("click", () => { closeSettings(); playSample(s.key); });
    clips.append(b);
  }
}

function renderReply() {
  const box = $("last-reply");
  const d = state.detail;
  box.replaceChildren();
  $("feedback").hidden = !(d && d.kind === "decision" && d.strategy) || Boolean(state.saved);
  if (!d) {
    const p = document.createElement("p");
    p.className = "empty";
    p.textContent = t("noReply");
    box.append(p);
    return;
  }
  if (state.robot) {
    const said = document.createElement("p");
    said.className = "said";
    said.textContent = `“${state.robot}”`;
    box.append(said);
  }
  const dl = document.createElement("dl");
  const item = (label, value) => {
    const div = document.createElement("div");
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    if (typeof value === "string") dd.textContent = value; else dd.append(value);
    div.append(dt, dd);
    dl.append(div);
  };
  if (state.you) item(t("you"), state.you);
  if (d.kind === "small_talk") item(t("chose"), t("chatOnly"));
  else if (d.kind === "status") item(t("chose"), t("status"));
  else {
    if (d.description) item(t("chose"), `${cap(d.description)}, ${t("by")[d.chosen_by] || d.chosen_by}.`);
    if (d.explanation) item(t("why"), d.explanation);
    if (d.excluded && d.excluded.length) {
      const ul = document.createElement("ul");
      for (const x of d.excluded) {
        const li = document.createElement("li");
        li.textContent = `${cap(x.description)}: ${x.why}`;
        ul.append(li);
      }
      item(t("excluded"), ul);
    }
  }
  box.append(dl);
  if (state.saved) {
    const p = document.createElement("p");
    p.className = "saved";
    p.textContent = `${t("saved")}. ${state.saved}`;
    box.append(p);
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
  if (state.model) connect();  // a model picked on an earlier visit: the server confirms it, or says which it uses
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
    if (state.states !== null || state.preset !== "graph" || state.model) {
      ws.send(JSON.stringify({ type: "settings", states: state.states, preset: state.preset, model: state.model }));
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
  if ("model" in change) {
    state.model = change.model;
    localStorage.setItem("contextcue.model", change.model);
  }
  renderRobot();
  // the server confirms (and may refuse) a model: until then the page shows the choice
  send({ type: "settings", states: state.states, preset: state.preset, model: state.model });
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
      state.saved = "";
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
      state.flags = {
        model: msg.model, name: msg.llm_name, scripted: Boolean(msg.llm_scripted), hosted: Boolean(msg.llm_hosted),
      };
      if (msg.model) { state.model = msg.model; localStorage.setItem("contextcue.model", msg.model); }
      render();
      break;
    case "notice":
      state.saved = msg.text;
      renderReply();
      break;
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

// ------------------------------------------------------------------ the orb: one dark circle that breathes and speaks

const orb = $("orb");
const g = orb.getContext("2d");
const look = { amp: 0.004, speed: 1, scale: 1, energy: 0, ring: 0, shade: 0 };
// Rings leave the circle while Aria talks, grow, and fade away. Each: [birth time, strength].
const rings = [];
let lastRing = 0;
const RING_LIFE = 2400;  // ms
const RING_EVERY = 520;  // ms between rings at full voice
const outBuf = new Uint8Array(256);
const WAVES = [[2, 0.9, 1.0], [3, 0.6, -1.3], [5, 0.35, 1.7], [7, 0.18, -2.3]];  // [lobes, weight, speed]
const INK = [51, 51, 54];
const MUTED = [176, 176, 182];

function fitCanvas() {
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const css = orb.getBoundingClientRect().width || 320;
  const px = Math.round(css * ratio);
  if (orb.width !== px) { orb.width = px; orb.height = px; }
}

function outputLevel() {
  if (!state.analyser) return 0;
  state.analyser.getByteTimeDomainData(outBuf);
  let s = 0;
  for (const v of outBuf) { const x = (v - 128) / 128; s += x * x; }
  return Math.sqrt(s / outBuf.length);
}

function blob(cx, cy, r, amp, time) {
  g.beginPath();
  const steps = 144;
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * Math.PI * 2;
    let d = 0;
    for (const [k, w, sp] of WAVES) d += w * Math.sin(k * a + time * sp);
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
  const muted = state.live && state.muted;
  const out = phase === "speaking" ? outputLevel() : 0;
  const mic = phase === "hearing" && !muted ? state.level : 0;
  const energy = Math.min(1, out * 4.5 + mic * 12);
  look.energy += (energy - look.energy) * 0.2;
  // [shape amplitude, speed, size]
  const target = {
    idle: [0.0, 0.4, 0.92], listening: [0.004, 0.6, 1.0], hearing: [0.01, 1.2, 1.0],
    thinking: [0.008, 1.6, 0.97], speaking: [0.008, 1.3, 1.0],
  }[phase] || [0, 0.4, 0.92];
  // Thinking: a slow breath. Idle: an even slower one.
  const breath = phase === "thinking" ? 0.025 * Math.sin(now / 420) : (phase === "idle" ? 0.012 * Math.sin(now / 1400) : 0);
  look.amp += ((muted ? 0 : target[0] + look.energy * 0.035) - look.amp) * 0.12;
  look.speed += (target[1] - look.speed) * 0.05;
  look.scale += ((target[2] + breath + look.energy * 0.05) - look.scale) * 0.14;
  look.ring += ((phase === "hearing" && !muted ? 0.35 + look.energy : 0) - look.ring) * 0.1;
  look.shade += ((muted ? 1 : 0) - look.shade) * 0.1;
  if (!reduce) clock += dt * look.speed;

  fitCanvas();
  const size = orb.width;
  const c = size / 2;
  const base = size * 0.25;  // the circle; the rest of the canvas is room for the rings
  const r = base * (reduce ? 1 : look.scale);
  const [R, G, B] = INK.map((v, i) => Math.round(v + (MUTED[i] - v) * look.shade));
  g.clearRect(0, 0, size, size);
  g.fillStyle = `rgb(${R}, ${G}, ${B})`;
  g.strokeStyle = `rgb(${R}, ${G}, ${B})`;
  const talking = phase === "speaking" && !reduce;
  if (talking && look.energy > 0.04 && now - lastRing > RING_EVERY / Math.min(1.6, 0.6 + look.energy)) {
    rings.push([now, Math.min(1, 0.45 + look.energy)]);
    lastRing = now;
  }
  for (let i = rings.length - 1; i >= 0; i--) {
    const [born, strength] = rings[i];
    const age = (now - born) / RING_LIFE;
    if (age >= 1) { rings.splice(i, 1); continue; }
    const ease = 1 - (1 - age) * (1 - age);  // fast out, slow at the end
    g.globalAlpha = 0.32 * strength * (1 - age) * (1 - age);
    g.lineWidth = Math.max(1, size * 0.0035 * (1 - age * 0.6));
    g.beginPath();
    g.arc(c, c, base * (1.04 + 0.95 * ease), 0, Math.PI * 2);
    g.stroke();
  }
  if (look.ring > 0.01 && !reduce) {  // you are being heard: a faint halo of the same colour
    g.globalAlpha = 0.07 * Math.min(1, look.ring);
    blob(c, c, r * (1.12 + 0.1 * look.ring), look.amp * 0.6, clock * 0.7);
  }
  g.globalAlpha = 1;
  blob(c, c, r, reduce ? 0 : look.amp, clock);

  if (state.live) {
    const s = Math.floor((now - state.started) / 1000);
    $("timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }
  requestAnimationFrame(draw);
}

// ------------------------------------------------------------------ settings drawer

let lastFocus = null;
function openSettings(tab) {
  lastFocus = document.activeElement;
  if (typeof tab === "string") state.tab = tab;
  renderTabs();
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
for (const b of document.querySelectorAll("#tabs button")) {
  b.addEventListener("click", () => { state.tab = b.dataset.tab; renderTabs(); });
}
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
