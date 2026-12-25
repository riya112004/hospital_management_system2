const startButton = document.querySelector("#start");
const stopButton = document.querySelector("#stop");
const languageSelect = document.querySelector("#language");
const statusText = document.querySelector("#status");
const transcriptBox = document.querySelector("#transcript");
const playback = document.querySelector("#playback");
const recordingAudio = document.querySelector("#recording-audio");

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
      break;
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

  ws.addEventListener("message", (event) => handleMessage(JSON.parse(event.data)));
  ws.addEventListener("close", () => {
    if (!completed && statusText.dataset.state !== "error") {
      setStatus("The connection to the server was lost. The audio so far was saved.", "error");
    }
    resetControls();
  });
  ws.send(JSON.stringify({ type: "start", language: languageSelect.value }));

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
