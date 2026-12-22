// Converts microphone audio to 16 kHz mono 16-bit PCM and posts it to the
// page in 100 ms frames, which the page sends to the server over WebSocket.
const TARGET_RATE = 16000;
const FRAME_SAMPLES = 1600;

class PcmCaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = Math.max(1, sampleRate / TARGET_RATE);
    this.position = 0;
    this.sum = 0;
    this.count = 0;
    this.frame = new Int16Array(FRAME_SAMPLES);
    this.index = 0;
    this.port.onmessage = (event) => {
      if (event.data === "flush") {
        this.postFrame(this.index);
        this.port.postMessage("flushed");
      }
    };
  }

  postFrame(length) {
    if (length === 0) return;
    const frame = this.frame.slice(0, length);
    this.port.postMessage(frame.buffer, [frame.buffer]);
    this.index = 0;
  }

  process(inputs) {
    const input = inputs[0]?.[0];
    if (!input) return true;
    for (let i = 0; i < input.length; i += 1) {
      // Average the input samples that make up each output sample.
      this.sum += input[i];
      this.count += 1;
      this.position += 1;
      if (this.position < this.ratio) continue;
      this.position -= this.ratio;
      const sample = Math.max(-1, Math.min(1, this.sum / this.count));
      this.frame[this.index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
      this.index += 1;
      this.sum = 0;
      this.count = 0;
      if (this.index === FRAME_SAMPLES) this.postFrame(FRAME_SAMPLES);
    }
    return true;
  }
}

registerProcessor("pcm-capture", PcmCaptureProcessor);
