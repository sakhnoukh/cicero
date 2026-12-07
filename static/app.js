const $ = (id) => document.getElementById(id);
const screens = ["start-screen", "live-screen", "complete-screen"];
const storageKey = "cicero-session-id";
let session = null;
let topics = [];
let recorder = null;
let stream = null;
let chunks = [];
let recordingStarted = 0;
let timerInterval = null;
let pendingPress = false;
let pressToken = 0;
let busy = false;
let generation = 0;
let lastAudio = null;
let audioPlayer = null;

function showScreen(id) {
  screens.forEach((screen) => { $(screen).hidden = screen !== id; });
}

function showError(message = "") {
  $("error").textContent = message;
  $("error").hidden = !message;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = `Request failed (${response.status}).`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* use status */ }
    throw new Error(typeof detail === "string" ? detail : "Please check your input.");
  }
  return response.json();
}

async function loadTopics() {
  topics = await api("/api/topics");
  $("topics").replaceChildren();
  topics.forEach((topic) => {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className = "chip";
    chip.textContent = topic.title;
    chip.addEventListener("click", () => {
      $("topic").value = topic.title;
      updateRevisit();
    });
    $("topics").append(chip);
  });
  $("topics-wrap").hidden = topics.length === 0;
  updateRevisit();
}

function updateRevisit() {
  $("revisit-badge").hidden = !topics.some((topic) => topic.title.toLowerCase() === $("topic").value.trim().toLowerCase());
}

function setBusy(value, message = "") {
  busy = value;
  $("record").disabled = value;
  $("redo").disabled = value;
  $("status").textContent = message || "Hold spacebar while speaking";
}

function clearAudio() {
  if (audioPlayer) {
    audioPlayer.pause();
    audioPlayer = null;
  }
  if (lastAudio) URL.revokeObjectURL(lastAudio);
  lastAudio = null;
  $("replay").disabled = true;
}

async function playAudio() {
  if (!lastAudio || busy) return;
  const player = new Audio(lastAudio);
  audioPlayer = player;
  setBusy(true, "Cicero is speaking");
  try {
    await player.play();
    await new Promise((resolve) => {
      player.addEventListener("ended", resolve, { once: true });
      player.addEventListener("error", resolve, { once: true });
      player.addEventListener("pause", resolve, { once: true });
    });
  } catch (_) {
    showError("Audio playback was blocked. Use Replay audio to listen.");
  } finally {
    if (audioPlayer === player) {
      audioPlayer = null;
      setBusy(false);
    }
  }
}

function renderLive() {
  showScreen("live-screen");
  $("session-topic").textContent = session.topic;
  $("mode-pill").textContent = session.mode;
  $("stage-label").textContent = session.stage === "opening" ? "Opening Take" :
    session.stage === "closing" ? "Closing Synthesis" : `Probing · Turn ${session.turn_count} / ${session.max_turns}`;
  $("opening-hint").hidden = session.stage !== "opening";
  $("question-area").hidden = session.stage === "opening";
  $("question").textContent = session.stage === "closing" ?
    (session.mode === "argument" ? "Now restate your entire position from scratch in ninety seconds." : "Now explain the entire concept from scratch in ninety seconds.") :
    (session.history.at(-1)?.coach_question || "");
  $("redo").hidden = !(session.stage === "probing" && session.turn_count === 1 && !session.history.at(-1)?.user_answer);
  updateTimer(0);
}

function updateTimer(seconds) {
  const target = session?.stage === "opening" ? 60 : session?.stage === "closing" ? 90 : 0;
  const format = (n) => `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`;
  $("timer").firstChild.textContent = `${format(seconds)} `;
  $("target").textContent = target ? `/ ${format(target)}` : "";
  $("timer").classList.toggle("amber", !!target && seconds >= target * .8 && seconds <= target);
  $("timer").classList.toggle("red", !!target && seconds > target);
}

function escapeHtml(text) {
  return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function inlineMarkdown(text) {
  return escapeHtml(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\*(.+?)\*/g, "<em>$1</em>");
}

function renderMarkdown(markdown) {
  const lines = markdown.split(/\r?\n/);
  const output = [];
  let list = false;
  let paragraph = [];
  const flush = () => {
    if (paragraph.length) output.push(`<p>${paragraph.map(inlineMarkdown).join(" ")}</p>`);
    paragraph = [];
  };
  for (const line of lines) {
    const bullet = line.match(/^\s*[-*]\s+(.+)/);
    if (!bullet && list) { output.push("</ul>"); list = false; }
    if (!line.trim()) { flush(); continue; }
    if (line.startsWith("### ")) { flush(); output.push(`<h3>${inlineMarkdown(line.slice(4))}</h3>`); }
    else if (line.startsWith(">")) { flush(); output.push(`<blockquote>${inlineMarkdown(line.replace(/^>\s?/, ""))}</blockquote>`); }
    else if (bullet) { flush(); if (!list) { output.push("<ul>"); list = true; } output.push(`<li>${inlineMarkdown(bullet[1])}</li>`); }
    else paragraph.push(line.trim());
  }
  flush();
  if (list) output.push("</ul>");
  return output.join("");
}

function renderComplete() {
  showScreen("complete-screen");
  $("idea-log").innerHTML = renderMarkdown(session.idea_log_markdown);
  $("saved-path").textContent = session.idea_log_path;
  const transcript = $("transcript");
  transcript.replaceChildren();
  const add = (heading, text) => {
    const title = document.createElement("h4");
    const body = document.createElement("p");
    title.textContent = heading;
    body.textContent = text;
    transcript.append(title, body);
  };
  add("Opening take", session.opening_transcript);
  session.history.forEach((turn) => add(`Turn ${turn.turn} · ${turn.probe.replaceAll("_", " ")}`, `Coach: ${turn.coach_question}\nYou: ${turn.user_answer}`));
  add("Stumbles", session.stumble_log.map((item) => `Turn ${item.turn}: ${item.issue} — ${item.excerpt}`).join("\n") || "None logged.");
  add("Closing take", session.closing_transcript);
}

function renderSession() {
  if (session.stage === "completed") renderComplete();
  else renderLive();
}

function stopTracks() {
  if (stream) stream.getTracks().forEach((track) => track.stop());
  stream = null;
}

async function startRecording() {
  if (!session || busy || pendingPress || recorder || session.stage === "completed") return;
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    showError("Recording is unavailable. Use a supported browser on localhost or HTTPS.");
    return;
  }
  showError();
  pendingPress = true;
  const token = ++pressToken;
  const currentGeneration = generation;
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  const type = types.find((candidate) => MediaRecorder.isTypeSupported(candidate));
  if (!type) { pendingPress = false; showError("This browser does not support a compatible recording format."); return; }
  try {
    const acquired = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (!pendingPress || token !== pressToken || generation !== currentGeneration) {
      acquired.getTracks().forEach((track) => track.stop());
      return;
    }
    stream = acquired;
    chunks = [];
    recorder = new MediaRecorder(stream, { mimeType: type });
    recorder.addEventListener("dataavailable", (event) => { if (event.data.size) chunks.push(event.data); });
    recorder.start();
    recordingStarted = performance.now();
    $("redo").disabled = true;
    $("record").classList.add("recording");
    $("status").textContent = "Listening · release to send";
    timerInterval = setInterval(() => updateTimer(Math.floor((performance.now() - recordingStarted) / 1000)), 200);
  } catch (error) {
    if (token !== pressToken || generation !== currentGeneration) return;
    pendingPress = false;
    recorder = null;
    stopTracks();
    showError(`Microphone unavailable: ${error.message}`);
  }
}

function releaseRecording() {
  if (!pendingPress) return;
  pendingPress = false;
  pressToken += 1;
  if (!recorder) return;
  const active = recorder;
  recorder = null;
  clearInterval(timerInterval);
  $("record").classList.remove("recording");
  const duration = performance.now() - recordingStarted;
  const currentGeneration = generation;
  setBusy(true, "Finishing recording…");
  active.addEventListener("stop", () => {
    if (generation !== currentGeneration) return;
    stopTracks();
    if (duration < 400) {
      updateTimer(0);
      setBusy(false);
      return;
    }
    sendRecording(new Blob(chunks, { type: active.mimeType }));
  }, { once: true });
  active.stop();
}

async function sendRecording(blob) {
  const currentGeneration = generation;
  const id = session.session_id;
  setBusy(true, "Thinking…");
  const form = new FormData();
  form.append("audio", blob, "take");
  form.append("mime_type", blob.type);
  try {
    const result = await api(`/api/sessions/${encodeURIComponent(id)}/turn`, { method: "POST", body: form });
    if (generation !== currentGeneration) return;
    if (result.empty_transcript) {
      setBusy(false, result.message);
      return;
    }
    session = await api(`/api/sessions/${encodeURIComponent(id)}`);
    if (generation !== currentGeneration) return;
    clearAudio();
    renderSession();
    setBusy(false);
    if (result.audio_b64) {
      const bytes = Uint8Array.from(atob(result.audio_b64), (character) => character.charCodeAt(0));
      lastAudio = URL.createObjectURL(new Blob([bytes], { type: result.audio_mime }));
      $("replay").disabled = false;
      await playAudio();
    }
  } catch (error) {
    if (generation === currentGeneration) { setBusy(false); showError(error.message); }
  }
}

function resetSession() {
  generation += 1;
  pendingPress = false;
  pressToken += 1;
  if (recorder) { recorder.stop(); recorder = null; }
  stopTracks();
  clearInterval(timerInterval);
  $("record").classList.remove("recording");
  clearAudio();
  setBusy(false);
  session = null;
  sessionStorage.removeItem(storageKey);
  showError();
  showScreen("start-screen");
  loadTopics().catch((error) => showError(error.message));
}

$("start-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError();
  const button = event.submitter;
  button.disabled = true;
  try {
    session = await api("/api/sessions", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: document.querySelector('[name="mode"]:checked').value, topic: $("topic").value, max_turns: Number(document.querySelector('[name="turns"]:checked').value) }),
    });
    sessionStorage.setItem(storageKey, session.session_id);
    renderSession();
  } catch (error) { showError(error.message); }
  finally { button.disabled = false; }
});
$("topic").addEventListener("input", updateRevisit);
$("abandon").addEventListener("click", resetSession);
$("new-session").addEventListener("click", resetSession);
$("replay").addEventListener("click", playAudio);
$("redo").addEventListener("click", async () => {
  setBusy(true, "Resetting…");
  try {
    session = await api(`/api/sessions/${encodeURIComponent(session.session_id)}/redo-opening`, { method: "POST" });
    clearAudio();
    renderSession();
    showError();
  } catch (error) { showError(error.message); }
  finally { setBusy(false); }
});
$("record").addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return;
  event.preventDefault();
  event.currentTarget.setPointerCapture(event.pointerId);
  startRecording();
});
$("record").addEventListener("pointerup", releaseRecording);
$("record").addEventListener("pointercancel", releaseRecording);
window.addEventListener("keydown", (event) => {
  if (event.code !== "Space" || event.repeat || event.target.closest("input, textarea, select, [contenteditable=true]") || (event.target.closest("button") && event.target !== $("record")) || $("live-screen").hidden) return;
  event.preventDefault();
  startRecording();
});
window.addEventListener("keyup", (event) => {
  if (event.code === "Space" && pendingPress) { event.preventDefault(); releaseRecording(); }
});
window.addEventListener("blur", releaseRecording);

(async function initialize() {
  try {
    await loadTopics();
    const id = sessionStorage.getItem(storageKey);
    if (id) {
      try { session = await api(`/api/sessions/${encodeURIComponent(id)}`); renderSession(); }
      catch (error) { sessionStorage.removeItem(storageKey); showError(`Could not restore session: ${error.message}`); }
    }
  } catch (error) { showError(error.message); }
})();
