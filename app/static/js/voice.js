// Convert browser recordings to a small, interoperable mono PCM WAV before upload.
function encodeVoice(samples, rate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  function label(offset, value) {
    [...value].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)));
  }
  label(0, "RIFF");
  view.setUint32(4, buffer.byteLength - 8, true);
  label(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  label(36, "data");
  view.setUint32(40, buffer.byteLength - 44, true);
  samples.forEach((v, i) => view.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, v)) * 32767, true));
  return new File([buffer], "voice.wav", {type: "audio/wav"});
}

(() => {
  const input = document.getElementById("voice");
  const record = document.getElementById("record-voice");
  const stop = document.getElementById("stop-voice");
  const clear = document.getElementById("clear-voice");
  const status = document.getElementById("voice-status");
  const preview = document.getElementById("voice-preview");
  const autoSend = input.form.hasAttribute("data-voice-only");
  const cancel = document.getElementById("cancel-voice");
  let cancelled = false;
  let recorder, stream, timer, url;
  let busy = false;
  function showFile() {
    if (url) URL.revokeObjectURL(url);
    const file = input.files[0];
    preview.hidden = clear.hidden = !file;
    if (file) {
      url = URL.createObjectURL(file);
      preview.src = url;
      status.textContent = "Message attached. You can listen before submitting.";
    } else {
      preview.removeAttribute("src");
      status.textContent = "No voice message attached.";
    }
  }
  function release() {
    clearTimeout(timer);
    stream?.getTracks().forEach(track => track.stop());
    busy = record.disabled = input.disabled = clear.disabled = false;
    stop.hidden = true;
    if (cancel) cancel.hidden = true;
  }
  input.onchange = showFile;
  clear.onclick = () => { input.value = ""; showFile(); };
  input.form.addEventListener("submit", event => {
    if (busy) {
      event.preventDefault();
      status.textContent = "Finish recording before submitting.";
    }
  });
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder ||
      !window.OfflineAudioContext || !window.DataTransfer) {
    status.textContent += " To attach audio here, choose a WAV file.";
    return;
  }
  record.hidden = false;
  record.onclick = async () => {
    cancelled = false;
    busy = record.disabled = input.disabled = clear.disabled = true;
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio: true});
      recorder = new MediaRecorder(stream);
      const chunks = [];
      recorder.ondataavailable = event => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = async () => {
        stream.getTracks().forEach(track => track.stop());
        clearTimeout(timer);
        stop.hidden = true;
        if (cancelled) {
          release();
          status.textContent = "Recording cancelled.";
          return;
        }
        status.textContent = "Preparing recording…";
        let recorded = false;
        try {
          const rate = 16000;
          const context = new OfflineAudioContext(1, 1, rate);
          const blob = new Blob(chunks, {type: recorder.mimeType});
          const audio = await context.decodeAudioData(await blob.arrayBuffer());
          const samples = audio.getChannelData(0).subarray(0, rate * 60);
          const transfer = new DataTransfer();
          transfer.items.add(encodeVoice(samples, rate));
          input.files = transfer.files;
          showFile();
          recorded = true;
        } catch {
          status.textContent = "Recording could not be attached. Try again or choose a WAV file.";
        } finally {
          release();
        }
        if (autoSend && recorded && !cancelled) {
          status.textContent = "Sending your voice report…";
          input.form.requestSubmit();
        }
      };
      recorder.start();
      stop.hidden = false;
      if (cancel) cancel.hidden = false;
      status.textContent = autoSend ? "Recording… Sending automatically after 60 seconds." : "Recording… Stops automatically after 60 seconds.";
      timer = setTimeout(() => { if (recorder.state === "recording") recorder.stop(); }, 60000);
    } catch {
      release();
      status.textContent = "Microphone unavailable. Allow microphone access or choose a WAV file.";
    }
  };
  stop.onclick = () => { if (recorder?.state === "recording") recorder.stop(); };
  if (cancel) cancel.onclick = () => {
    cancelled = true;
    if (recorder?.state === "recording") recorder.stop();
  };
  window.addEventListener("pagehide", () => {
    cancelled = true;
    stream?.getTracks().forEach(track => track.stop());
  });
})();
