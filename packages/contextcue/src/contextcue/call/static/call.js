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
    whyThis: "Why this?", answeredIn: (s) => `Answered in ${s} s`, timing: "Timing",
    timeHear: "Heard you", timeThink: "Thought", timeVoice: "First sentence voiced", timeFirst: "First word after you stopped",
    micYou: "You", micOn: "Your mic", feeling: (f) => `Mood: ${f}`,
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
    whyThis: "Perché?", answeredIn: (s) => `Risposta in ${s} s`, timing: "Tempi",
    timeHear: "Ascolto", timeThink: "Ragionamento", timeVoice: "Prima frase in voce", timeFirst: "Prima parola dopo di Lei",
    micYou: "Lei", micOn: "Microfono", feeling: (f) => `Stato d'animo: ${f}`,
  },
};

// Plutchik's eight families, each with one flat colour; the variants and dyads borrow their first family's.
const FEEL = {
  joy: "#c98a0b", trust: "#2f8f5b", fear: "#6d4bc4", surprise: "#14879c",
  sadness: "#3a64c8", disgust: "#6a8a1f", anger: "#c8452f", anticipation: "#d0702a",
};
const FAMILY = {
  serenity: "joy", ecstasy: "joy", love: "joy", acceptance: "trust", admiration: "trust", submission: "trust",
  apprehension: "fear", terror: "fear", awe: "fear", distraction: "surprise", amazement: "surprise",
  disapproval: "surprise", pensiveness: "sadness", grief: "sadness", remorse: "sadness", boredom: "disgust",
  loathing: "disgust", contempt: "disgust", annoyance: "anger", rage: "anger", aggressiveness: "anger",
  interest: "anticipation", vigilance: "anticipation", optimism: "anticipation",
};
const feelColour = (id) => FEEL[id] || FEEL[FAMILY[id]] || null;
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

const $ = (id) => document.getElementById(id);
const state = {
  lang: "en", phase: "idle", live: false, muted: false, info: null, ws: null, ctx: null, out: null, analyser: null,
  stream: null, node: null, sources: [], playEnd: 0, replyDone: true, dropping: false, gen: 0,
  decode: Promise.resolve(), level: 0, detail: null, vadPausedUntil: 0, pending: null, captions: false,
  started: 0, states: null, preset: "graph", you: "", robot: "", notice: "", tab: "general", saved: "",
  model: localStorage.getItem("contextcue.model"), flags: null,
  // word-by-word captions: the sentences announced before their audio, and when each one plays
  queue: [], segments: [], words: 0, shown: -1, mood: null, moodNow: false, timing: null, firstWord: null,
  turnStart: 0,
};
state.captions = localStorage.getItem("contextcue.captions") !== "0";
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
  $("why-label").textContent = t("whyThis");
  $("voice").hidden = !state.live;
  renderMood();
  renderAfter();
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

// Aria's words appear as she says them: the rest of the sentence waits in a pale colour.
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
  if (!state.robot) return;
  const words = state.robot.split(/\s+/);
  const n = state.shown < 0 ? words.length : Math.min(words.length, state.shown);
  const said = document.createElement("span");
  said.className = "said";
  said.textContent = words.slice(0, n).join(" ");
  el.append(said);
  if (n < words.length) {
    const later = document.createElement("span");
    later.className = "later";
    later.textContent = `${n ? " " : ""}${words.slice(n).join(" ")}`;
    el.append(later);
  }
}

function wordsSaid() {
  if (state.shown < 0) return -1;
  if (state.replyDone && !state.sources.length && !state.queue.length) return -1;  // finished or stopped: all
  const now = state.ctx ? state.ctx.currentTime : 0;
  let n = 0;
  for (const g of state.segments) {
    if (now < g.at) break;
    n = g.start + Math.min(g.n, Math.ceil((g.n * (now - g.at)) / Math.max(0.2, g.dur * 0.92)));
  }
  return n;
}

function renderMood() {
  const m = state.mood;
  $("mood").hidden = !m;
  if (!m) return;
  $("mood-swatch").style.background = feelColour(m.id) || "var(--orb)";
  $("mood-label").textContent = t("feeling")(m.label.toLowerCase());
}

function renderAfter() {
  const d = state.detail;
  const why = Boolean(d && d.kind === "decision" && d.strategy);
  const ms = state.firstWord ?? (state.timing && state.timing.total_ms);
  $("why-button").hidden = !why;
  $("latency").textContent = ms ? t("answeredIn")((ms / 1000).toFixed(1)) : "";
  $("after").hidden = !why && !ms && !state.mood;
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
  const tm = state.timing;
  if (tm) {
    const sec = (v) => (v == null ? null : `${(v / 1000).toFixed(1)} s`);
    const parts = [
      [t("timeHear"), sec(tm.hear_ms)], [t("timeThink"), sec(tm.think_ms)], [t("timeVoice"), sec(tm.voice_ms)],
      [t("timeFirst"), sec(state.firstWord)],
    ].filter(([, v]) => v);
    if (parts.length) item(t("timing"), parts.map(([k, v]) => `${k} ${v}`).join(" · "));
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
    const sentence = state.queue.shift();  // announced just before this audio
    state.decode = state.decode.then(() => schedule(data, gen, sentence)).catch(() => {});
    return;
  }
  const msg = JSON.parse(ev.data);
  if (["state", "ignored", "user"].includes(msg.type)) state.dropping = false;
  if (state.dropping && ["robot", "done", "sentence", "timing"].includes(msg.type)) return;
  if (["robot", "ignored"].includes(msg.type)) state.pending = null;  // answered, or nothing to answer
  switch (msg.type) {
    case "state": setPhase(msg.state); break;
    case "ignored": setPhase(state.live ? "listening" : "idle"); break;
    case "user": state.you = msg.text; state.robot = ""; renderCaption(); break;
    case "robot": {
      state.replyDone = false;
      state.saved = "";
      state.robot = msg.text;
      state.detail = msg.detail;
      Object.assign(state, { queue: [], segments: [], words: 0, timing: null, firstWord: null });
      state.shown = state.info && state.info.tts ? 0 : -1;  // with a voice, words appear as they are said
      const d = msg.detail || {};
      state.moodNow = Boolean(d.kind === "decision" && d.robot_emotion);
      if (state.moodNow) state.mood = { id: d.robot_emotion, label: d.robot_emotion_label || d.robot_emotion };
      renderCaption();
      renderReply();
      renderMood();
      renderAfter();
      break;
    }
    case "sentence": state.queue.push(msg.text); break;
    case "timing": state.timing = msg; renderAfter(); renderReply(); break;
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

async function schedule(data, gen, sentence) {
  const ctx = ensureAudio();
  const buf = await ctx.decodeAudioData(data);
  if (gen !== state.gen) return;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  src.connect(state.out);
  const at = Math.max(ctx.currentTime + 0.04, state.playEnd);
  src.start(at);
  state.playEnd = at + buf.duration;
  if (sentence) {
    const n = sentence.split(/\s+/).filter(Boolean).length;
    state.segments.push({ start: state.words, n, at, dur: buf.duration });
    state.words += n;
  } else {
    state.shown = -1;  // audio without its sentence: show all the words
  }
  if (state.firstWord === null && state.turnStart) {
    state.firstWord = Math.round(performance.now() - state.turnStart + (at - ctx.currentTime) * 1000);
    state.turnStart = 0;
    renderAfter();
    renderReply();
  }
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
  state.queue = [];  // what was not said yet: the caption shows every word again
  state.segments = [];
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
  state.turnStart = performance.now() + (buf.duration + 0.05) * 1000;  // from the end of the clip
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
  state.turnStart = performance.now();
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
  tone(true);
  setPhase(state.sources.length ? "speaking" : "listening");
}

// Two soft notes: rising when the call starts, falling when it ends. Not sent to the rings.
function tone(up) {
  const ctx = state.ctx;
  if (!ctx) return;
  const notes = up ? [523.25, 783.99] : [659.25, 440];
  notes.forEach((f, i) => {
    const o = ctx.createOscillator();
    const gn = ctx.createGain();
    const at = ctx.currentTime + 0.02 + i * 0.13;
    o.type = "sine";
    o.frequency.value = f;
    gn.gain.setValueAtTime(0, at);
    gn.gain.linearRampToValueAtTime(0.06, at + 0.02);
    gn.gain.exponentialRampToValueAtTime(0.0001, at + 0.28);
    o.connect(gn).connect(ctx.destination);
    o.start(at);
    o.stop(at + 0.3);
  });
}

function endCall() {
  if (state.live) tone(false);
  if (state.stream) for (const tr of state.stream.getTracks()) tr.stop();
  if (state.node) state.node.disconnect();
  Object.assign(state, { stream: null, node: null, live: false, muted: false, pending: null, mood: null });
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
  const r = state.muted ? 0 : rms(block);
  wave.acc = Math.max(wave.acc, r);
  if (++wave.count >= 3) {  // one bar every 60 ms
    wave.hist.push(wave.acc);
    if (wave.hist.length > 96) wave.hist.shift();
    wave.acc = 0; wave.count = 0;
  }
  if (!state.muted) onBlock(block);
}

const wave = { hist: [], acc: 0, count: 0 };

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
  state.turnStart = performance.now();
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
const look = { amp: 0.004, speed: 1, scale: 1, energy: 0, ring: 0, shade: 0, think: 0, peak: 0 };
// Rings leave the circle while Aria talks, grow, and fade away; a louder syllable sends a stronger one.
// While you talk, rings come in from outside and sink into the circle. Each: [birth time, strength].
const rings = [];
const inRings = [];
let lastRing = 0;
let lastIn = 0;
const RING_LIFE = 2600;  // ms
const RING_EVERY = 640;  // ms between rings on a steady voice
const IN_LIFE = 1250;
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
  look.think += ((phase === "thinking" ? 1 : 0) - look.think) * 0.08;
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
  const ringRGB = state.moodNow && state.mood && feelColour(state.mood.id) ? rgb(feelColour(state.mood.id)) : [R, G, B];
  const talking = phase === "speaking" && !reduce;
  if (talking) {
    // a syllable louder than the recent voice: a ring at once; otherwise one every RING_EVERY
    const onset = out > 0.02 && out > look.peak * 1.35 && now - lastRing > 180;
    if (onset || (look.energy > 0.04 && now - lastRing > RING_EVERY)) {
      rings.push([now, Math.min(1, (onset ? 0.6 : 0.4) + out * 5)]);
      lastRing = now;
    }
  }
  look.peak += (out - look.peak) * 0.08;
  g.lineCap = "round";
  g.strokeStyle = `rgb(${ringRGB.join(", ")})`;
  for (let i = rings.length - 1; i >= 0; i--) {
    const [born, strength] = rings[i];
    const age = (now - born) / RING_LIFE;
    if (age >= 1) { rings.splice(i, 1); continue; }
    const ease = 1 - Math.pow(1 - age, 3);  // fast out, slow at the end
    g.globalAlpha = 0.62 * strength * Math.pow(1 - age, 1.6);
    g.lineWidth = size * (0.012 * (1 - age) + 0.0025);
    g.beginPath();
    g.arc(c, c, base * (1.03 + 0.92 * ease), 0, Math.PI * 2);
    g.stroke();
  }
  // you are speaking: rings come in from outside and sink into the circle
  const hearing = phase === "hearing" && !muted && !reduce;
  if (hearing && mic > 0.01 && now - lastIn > 330 / (0.6 + look.energy)) {
    inRings.push([now, Math.min(1, 0.45 + look.energy)]);
    lastIn = now;
  }
  g.strokeStyle = `rgb(${R}, ${G}, ${B})`;
  for (let i = inRings.length - 1; i >= 0; i--) {
    const [born, strength] = inRings[i];
    const age = (now - born) / IN_LIFE;
    if (age >= 1) { inRings.splice(i, 1); continue; }
    const ease = age * age;  // slow at first, then quickly into the circle
    g.globalAlpha = 0.5 * strength * Math.sin(Math.PI * age);
    g.lineWidth = size * (0.003 + 0.007 * age);
    g.beginPath();
    g.arc(c, c, r * (1.85 - 0.8 * ease), 0, Math.PI * 2);
    g.stroke();
  }
  // thinking: two arcs orbit the circle
  if (look.think > 0.01) {
    const turn = reduce ? 0 : now / 1000 * 2.4;
    const orbit = base * 1.22;
    g.lineWidth = size * 0.007;
    g.globalAlpha = 0.55 * look.think;
    g.beginPath();
    g.arc(c, c, orbit, turn, turn + 1.15);
    g.stroke();
    g.globalAlpha = 0.22 * look.think;
    g.beginPath();
    g.arc(c, c, orbit, turn + Math.PI, turn + Math.PI + 0.5);
    g.stroke();
  }
  if (look.ring > 0.01 && !reduce) {  // you are being heard: a faint halo of the same colour
    g.globalAlpha = 0.07 * Math.min(1, look.ring);
    blob(c, c, r * (1.12 + 0.1 * look.ring), look.amp * 0.6, clock * 0.7);
  }
  g.globalAlpha = 1;
  blob(c, c, r, reduce ? 0 : look.amp, clock);
  drawWave(muted);
  const n = wordsSaid();
  if (n !== state.shown) { state.shown = n; renderCaption(); }

  if (state.live) {
    const s = Math.floor((now - state.started) / 1000);
    $("timer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  }
  requestAnimationFrame(draw);
}

// Your voice as you speak: bars that scroll from right to left, dark while you are heard.
const waveCanvas = $("wave");
const wg = waveCanvas.getContext("2d");
let waveLabel = "";
function drawWave(muted) {
  if (!state.live) return;
  const ratio = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round((waveCanvas.getBoundingClientRect().width || 150) * ratio);
  const h = Math.round((waveCanvas.getBoundingClientRect().height || 26) * ratio);
  if (waveCanvas.width !== w || waveCanvas.height !== h) { waveCanvas.width = w; waveCanvas.height = h; }
  const heard = state.phase === "hearing" && !muted;
  wg.clearRect(0, 0, w, h);
  wg.fillStyle = heard ? "#18181b" : (muted ? "#d4d4d8" : "#9a9aa0");
  const bar = 3 * ratio;
  const gap = 2 * ratio;
  const count = Math.floor((w + gap) / (bar + gap));
  const hist = wave.hist.slice(-count);
  for (let i = 0; i < count; i++) {
    const v = hist[i - (count - hist.length)] || 0;
    const bh = Math.max(bar, Math.min(h, h * Math.pow(Math.min(1, v * 14), 0.7)));
    const x = i * (bar + gap);
    wg.beginPath();
    wg.roundRect(x, (h - bh) / 2, bar, bh, bar / 2);
    wg.fill();
  }
  const label = muted ? t("muted") : (heard ? t("micYou") : t("micOn"));
  if (label !== waveLabel) { waveLabel = label; $("voice-label").textContent = label; }
  $("voice").classList.toggle("on", heard);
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
$("captions-toggle").addEventListener("change", (e) => {
  state.captions = e.target.checked;
  localStorage.setItem("contextcue.captions", state.captions ? "1" : "0");
  renderCaption();
});
$("why-button").addEventListener("click", () => openSettings("reply"));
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
  const typing = e.target instanceof HTMLElement && ["INPUT", "TEXTAREA", "BUTTON", "A"].includes(e.target.tagName);
  if (e.code === "Space" && state.live && $("settings").hidden && !typing) {  // space mutes and unmutes
    e.preventDefault();
    toggleMute();
    return;
  }
  if (e.key !== "Escape") return;
  if (!$("settings").hidden) closeSettings();
  else if (["speaking", "thinking"].includes(state.phase)) { interrupt(); setPhase(state.live ? "listening" : "idle"); }
});

state.lang = (navigator.language || "en").toLowerCase().startsWith("it") ? "it" : "en";
render();
loadInfo();
requestAnimationFrame(draw);
