const startButton = document.querySelector("#start");
const stopButton = document.querySelector("#stop");
const statusText = document.querySelector("#status");
const transcriptBox = document.querySelector("#transcript");
const playback = document.querySelector("#playback");
const recordingAudio = document.querySelector("#recording-audio");
const summaryCard = document.querySelector("#summary");
const summaryBody = document.querySelector("#summary-body");

// Sections of the consultation summary, in display order.
const SUMMARY_SECTIONS = [
  ["symptoms", "Symptoms"],
  ["history", "History"],
  ["examination", "Examination"],
  ["diagnosis", "Diagnosis"],
  ["medicines", "Medicines"],
  ["testsAdvised", "Tests advised"],
  ["advice", "Advice"],
  ["followUp", "Follow-up"],
];
const MEDICINE_COLUMNS = [
  ["name", "Name"],
  ["dose", "Dose"],
  ["frequency", "Frequency"],
  ["duration", "Duration"],
  ["instructions", "Instructions"],
];

// Conversations mix Hindi and English: "auto" transcribes both, Hindi in
// Devanagari and English in Latin script.
const LANGUAGE = "auto";
const LANGUAGE_NAMES = { hi: "Hindi + English", en: "English" };
const TRANSCRIPTION_SERVER_URL = "http://5.161.122.193:8001";
let mediaStream;
let audioContext;
let sourceNode;
let workletNode;
let socket;
let completed = false;
// Batches in order: provisional text first, replaced when final.
let batches = [];
let partialText = "";
let summaryPending = false;

function recordingAudioUrl(audioUrl) {
  const serverUrl = new URL(TRANSCRIPTION_SERVER_URL);
  const url = new URL(audioUrl, serverUrl);
  if (url.origin !== serverUrl.origin || !url.pathname.startsWith("/static/recordings/")) {
    throw new Error("The server returned an invalid recording URL.");
  }
  return url.href;
}

function setStatus(message, state = "ready") {
  statusText.textContent = message;
  statusText.dataset.state = state;
}

function stopMicrophone() {
  sourceNode?.disconnect();
  workletNode?.disconnect();
  mediaStream?.getTracks().forEach((track) => track.stop());
  void audioContext?.close();
  mediaStream = undefined;
  audioContext = undefined;
  sourceNode = undefined;
  workletNode = undefined;
}

function showSavedRecording(audioUrl) {
  if (typeof audioUrl !== "string" || !audioUrl.trim()) {
    throw new Error("The server did not return a saved recording URL.");
  }
  recordingAudio.src = recordingAudioUrl(audioUrl);
  playback.hidden = false;
}

function hideSavedRecording() {
  recordingAudio.pause();
  recordingAudio.removeAttribute("src");
  recordingAudio.load();
  playback.hidden = true;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function showSummaryMessage(text, state) {
  summaryBody.replaceChildren(element("p", text, `summary-message ${state}`));
  summaryCard.hidden = false;
}

function hideSummary() {
  summaryPending = false;
  summaryBody.replaceChildren();
  summaryCard.hidden = true;
}

function medicinesTable(medicines) {
  const table = element("table", undefined, "summary-medicines");
  const headRow = element("tr");
  for (const [, label] of MEDICINE_COLUMNS) headRow.append(element("th", label));
  table.append(element("thead"), element("tbody"));
  table.tHead.append(headRow);
  for (const medicine of medicines) {
    const row = element("tr");
    for (const [key] of MEDICINE_COLUMNS) {
      row.append(element("td", (medicine?.[key] || "").trim() || "—"));
    }
    table.tBodies[0].append(row);
  }
  return table;
}

// Built with textContent only: the summary is model output.
function renderSummary(summary) {
  const list = element("dl", undefined, "summary-sections");
  for (const [key, label] of SUMMARY_SECTIONS) {
    const items = Array.isArray(summary?.[key]) ? summary[key] : [];
    const value = element("dd");
    if (items.length === 0) {
      value.append(element("span", "Not mentioned", "summary-empty"));
    } else if (key === "medicines") {
      value.append(medicinesTable(items));
    } else {
      const bullets = element("ul");
      for (const item of items) bullets.append(element("li", String(item)));
      value.append(bullets);
    }
    list.append(element("dt", label), value);
  }
  summaryBody.replaceChildren(
    list,
    element("p", "AI draft — verify against the transcript.", "summary-note"),
  );
  summaryCard.hidden = false;
}

function renderTranscript() {
  const parts = [];
  let waiting = false;
  for (const batch of batches) {
    if (!batch) continue;
    if (!batch.text) {
      // Speech that is still being transcribed: one marker for all of it.
      waiting ||= !batch.final;
      continue;
    }
    const span = document.createElement("span");
    span.className = batch.final ? "final" : "pending";
    span.textContent = `${batch.text} `;
    parts.push(span);
  }
  if (waiting) {
    const span = document.createElement("span");
    span.className = "pending";
    span.textContent = "… ";
    parts.push(span);
  }
  if (partialText) {
    const span = document.createElement("span");
    span.className = "partial";
    span.textContent = partialText;
    parts.push(span);
  }
  transcriptBox.replaceChildren(...parts);
  transcriptBox.scrollTop = transcriptBox.scrollHeight;
}

function resetControls() {
  stopMicrophone();
  startButton.disabled = false;
  stopButton.disabled = true;
}

function handleMessage(message) {
  switch (message.type) {
    case "pending":
      // The new batch includes the words the partial text showed.
      batches[message.seq] = { text: message.text, final: false };
      partialText = "";
      break;
    case "final": {
      // One accurate decode may cover several short batches: its text
      // replaces the first and the others are cleared.
      const through = Number.isInteger(message.through) ? message.through : message.seq;
      batches[message.seq] = { text: message.text, final: true };
      for (let seq = message.seq + 1; seq <= through; seq += 1) {
        batches[seq] = { text: "", final: true };
      }
      break;
    }
    case "partial":
      partialText = message.text;
      break;
    case "complete":
      completed = true;
      batches = [{ text: message.text, final: true }];
      partialText = "";
      try {
        showSavedRecording(message.audio_url);
        setStatus(
          message.text
            ? `Transcription complete (${LANGUAGE_NAMES[message.language] || message.language || "language unknown"}).`
            : "No speech was detected.",
        );
      } catch (error) {
        setStatus(
          `Transcription completed, but the saved recording could not be opened: ${error.message}`,
          "error",
        );
      }
      // The connection stays open for the summary; a new recording can
      // start meanwhile (it closes this connection and drops the summary).
      resetControls();
      break;
    case "summary_pending":
      summaryPending = true;
      showSummaryMessage("Generating summary… this can take a minute or two.", "working");
      return;
    case "summary":
      summaryPending = false;
      renderSummary(message.summary);
      return;
    case "summary_error":
      summaryPending = false;
      showSummaryMessage(`Summary unavailable: ${message.detail}`, "error");
      return;
    case "error":
      setStatus(message.detail, "error");
      return;
    default:
      return;
  }
  renderTranscript();
}

function openSocket() {
  const ws = new WebSocket("ws://5.161.122.193:8001/api/transcribe/stream");
  ws.binaryType = "arraybuffer";
  return new Promise((resolve, reject) => {
    ws.addEventListener("open", () => resolve(ws), { once: true });
    ws.addEventListener(
      "error",
      () => reject(new Error("could not connect to the transcription server")),
      { once: true },
    );
  });
}

async function startRecording() {
  if (
    !navigator.mediaDevices?.getUserMedia ||
    typeof AudioWorkletNode === "undefined" ||
    typeof WebSocket === "undefined"
  ) {
    setStatus("Live transcription is not supported in this browser.", "error");
    return;
  }

  startButton.disabled = true;
  // A previous connection may still be waiting for its summary: drop it, so
  // its summary never appears under the new recording.
  const previous = socket;
  socket = undefined;
  previous?.close();
  hideSummary();
  setStatus("Requesting microphone access...");
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    audioContext = new AudioContext();
    await audioContext.audioWorklet.addModule("/static/js/pcm-worklet.js");
    socket = await openSocket();
  } catch (error) {
    resetControls();
    socket?.close();
    const message =
      error.name === "NotAllowedError"
        ? "Microphone access was denied. Allow access and try again."
        : error.name === "NotFoundError"
          ? "No microphone was found."
          : `Could not start recording: ${error.message}`;
    setStatus(message, "error");
    return;
  }

  const ws = socket;
  completed = false;
  batches = [];
  partialText = "";
  renderTranscript();
  hideSavedRecording();
  hideSummary();

  // Only the latest connection updates the page: an older one may still be
  // open waiting for its summary.
  ws.addEventListener("message", (event) => {
    if (ws === socket) handleMessage(JSON.parse(event.data));
  });
  ws.addEventListener("close", () => {
    if (ws !== socket) return;
    if (!completed && statusText.dataset.state !== "error") {
      setStatus("The connection to the server was lost. The audio so far was saved.", "error");
    }
    if (summaryPending) {
      showSummaryMessage("Summary unavailable: the connection to the server closed.", "error");
      summaryPending = false;
    }
    resetControls();
  });
  ws.send(JSON.stringify({ type: "start", language: LANGUAGE }));

  sourceNode = audioContext.createMediaStreamSource(mediaStream);
  workletNode = new AudioWorkletNode(audioContext, "pcm-capture");
  workletNode.port.onmessage = (event) => {
    if (ws.readyState !== WebSocket.OPEN) return;
    if (event.data === "flushed") {
      // All audio has been sent: ask the server to finish.
      ws.send(JSON.stringify({ type: "stop" }));
      stopMicrophone();
    } else {
      ws.send(event.data);
    }
  };
  sourceNode.connect(workletNode);
  // The node outputs silence; connecting it keeps the browser processing it.
  workletNode.connect(audioContext.destination);

  stopButton.disabled = false;
  setStatus("Listening... words appear as you speak.");
}

startButton.addEventListener("click", () => {
  void startRecording();
});

recordingAudio.addEventListener("error", () => {
  setStatus(
    "The saved recording could not be loaded from the transcription server.",
    "error",
  );
});

stopButton.addEventListener("click", () => {
  if (!workletNode) return;
  stopButton.disabled = true;
  setStatus("Finishing the transcript...", "working");
  workletNode.port.postMessage("flush");
});

window.addEventListener("beforeunload", () => {
  stopMicrophone();
  socket?.close();
});
