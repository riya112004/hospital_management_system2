const startButton = document.querySelector("#start");
const stopButton = document.querySelector("#stop");
const languageSelect = document.querySelector("#language");
const statusText = document.querySelector("#status");
const transcriptBox = document.querySelector("#transcript");
const playback = document.querySelector("#playback");
const recordingAudio = document.querySelector("#recording-audio");

let mediaRecorder;
let mediaStream;
let audioChunks = [];

function setStatus(message, state = "ready") {
  statusText.textContent = message;
  statusText.dataset.state = state;
}

function stopMicrophone() {
  mediaStream?.getTracks().forEach((track) => track.stop());
  mediaStream = undefined;
}

function getAudioExtension(mimeType) {
  if (mimeType.includes("ogg")) return "ogg";
  if (mimeType.includes("mp4")) return "m4a";
  if (mimeType.includes("mpeg")) return "mp3";
  if (mimeType.includes("wav")) return "wav";
  if (mimeType.includes("aac")) return "aac";
  if (mimeType.includes("flac")) return "flac";
  return "webm";
}

function showSavedRecording(audioUrl) {
  if (!audioUrl) return;
  recordingAudio.src = audioUrl;
  playback.hidden = false;
}

function hideSavedRecording() {
  recordingAudio.pause();
  recordingAudio.removeAttribute("src");
  recordingAudio.load();
  playback.hidden = true;
}

async function getErrorMessage(response) {
  try {
    const body = await response.json();
    if (typeof body.detail === "string") return body.detail;
  } catch {
    return `Server returned HTTP ${response.status}.`;
  }
  return `Server returned HTTP ${response.status}.`;
}

async function transcribeRecording(blob) {
  setStatus("Transcribing audio locally. Please wait...", "working");
  const formData = new FormData();
  const extension = getAudioExtension(blob.type);
  formData.append(
    "file",
    new File([blob], `recording.${extension}`, {
      type: blob.type || "audio/webm",
    }),
  );
  formData.append("language", languageSelect.value);

  const response = await fetch("/api/transcribe", {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(await getErrorMessage(response));

  const result = await response.json();
  transcriptBox.value = result.text || "";
  showSavedRecording(result.audio_url);
  setStatus(
    result.text
      ? `Transcription complete (${result.language || "language unknown"}).`
      : "No speech was detected.",
  );
}

async function startRecording() {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    setStatus("Audio recording is not supported in this browser.", "error");
    return;
  }

  startButton.disabled = true;
  setStatus("Requesting microphone access...");
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/mp4",
    ].find((type) => MediaRecorder.isTypeSupported(type));
    mediaRecorder = mimeType
      ? new MediaRecorder(mediaStream, { mimeType })
      : new MediaRecorder(mediaStream);
    audioChunks = [];
    transcriptBox.value = "";
    hideSavedRecording();

    mediaRecorder.addEventListener("dataavailable", (event) => {
      if (event.data.size > 0) audioChunks.push(event.data);
    });
    mediaRecorder.addEventListener("error", () => {
      stopMicrophone();
      startButton.disabled = false;
      stopButton.disabled = true;
      setStatus("Recording failed. Please try again.", "error");
    });
    mediaRecorder.addEventListener("stop", async () => {
      stopMicrophone();
      stopButton.disabled = true;
      const blob = new Blob(audioChunks, {
        type: mediaRecorder.mimeType || "audio/webm",
      });
      audioChunks = [];
      if (blob.size === 0) {
        startButton.disabled = false;
        setStatus("No audio was captured. Please try again.", "error");
        return;
      }

      try {
        await transcribeRecording(blob);
      } catch (error) {
        setStatus(`Could not transcribe audio: ${error.message}`, "error");
      } finally {
        startButton.disabled = false;
      }
    });
    mediaRecorder.start();
    stopButton.disabled = false;
    setStatus("Recording...");
  } catch (error) {
    stopMicrophone();
    startButton.disabled = false;
    const message =
      error.name === "NotAllowedError"
        ? "Microphone access was denied. Allow access and try again."
        : error.name === "NotFoundError"
          ? "No microphone was found."
          : `Could not start recording: ${error.message}`;
    setStatus(message, "error");
  }
}

startButton.addEventListener("click", () => {
  void startRecording();
});

stopButton.addEventListener("click", () => {
  if (mediaRecorder?.state !== "recording") return;
  stopButton.disabled = true;
  setStatus("Preparing audio...");
  mediaRecorder.stop();
});

window.addEventListener("beforeunload", () => {
  if (mediaRecorder?.state === "recording") mediaRecorder.stop();
  stopMicrophone();
});
