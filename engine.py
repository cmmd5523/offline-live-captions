import io
import os
import re
import subprocess
import threading
import time
import wave
from collections import deque
from pathlib import Path
from queue import Empty, Full, Queue

import av
import ctranslate2
import numpy as np
import sentencepiece as spm
import sounddevice as sd
import webrtcvad
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from opencc import OpenCC


RATE = 16_000
FRAME = 320  # 20 ms for WebRTC VAD
HOTWORDS = "AMD, ROCm, Radeon, Ryzen, Instinct, EPYC, GPU, NPU, PyTorch, ONNX, HIP"


def microphones(refresh=False):
    if refresh:
        # PortAudio enumerates endpoints at initialization. The UI only refreshes while idle.
        sd._terminate()
        sd._initialize()
    apis = sd.query_hostapis()
    wasapi = next((i for i, api in enumerate(apis) if api["name"] == "Windows WASAPI"), None)
    inputs = [(i, d) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"]]
    preferred = [(i, d) for i, d in inputs if d["hostapi"] == wasapi]
    default = apis[wasapi]["default_input_device"] if preferred else sd.default.device[0]
    return [(i, d["name"]) for i, d in preferred or inputs], default


def microphone_blocks(device, stop, ready):
    info = sd.query_devices(device, "input")
    sample_rate = int(info["default_samplerate"])
    block = max(sample_rate // 20, 1)
    resampler = av.AudioResampler(format="s16", layout="mono", rate=RATE)
    channels = min(info["max_input_channels"], 2)
    with sd.InputStream(device=device, samplerate=sample_rate, channels=channels,
                        dtype="int16", blocksize=block, latency="high") as stream:
        ready()
        while not stop.is_set() and stream.active:
            data, overflowed = stream.read(block)
            if overflowed:
                yield None
            mono = np.ascontiguousarray(data[:, 0]).reshape(1, -1)
            audio = av.AudioFrame.from_ndarray(mono, format="s16", layout="mono")
            audio.sample_rate = sample_rate
            for result in resampler.resample(audio):
                yield result.to_ndarray().ravel()
        if not stop.is_set():
            raise RuntimeError("麦克风已断开，请重新选择输入设备。")


def sample_blocks(path, stop, ready, realtime=True):
    audio = np.clip(decode_audio(str(path)) * 32768, -32768, 32767).astype(np.int16)
    ready()
    start = time.monotonic()
    for offset in range(0, len(audio), FRAME):
        if stop.is_set():
            break
        if realtime and stop.wait(max(0, start + offset / RATE - time.monotonic())):
            break
        yield audio[offset:offset + FRAME]


class Phrases:
    def __init__(self):
        self.vad = webrtcvad.Vad(2)
        self.leading = deque(maxlen=15)
        self.frames = []
        self.tail = 0
        self.voiced = 0
        self.overlap = 0

    def push(self, frame):
        voiced = self.vad.is_speech(frame.tobytes(), RATE)
        if not self.frames:
            self.leading.append((frame, voiced))
            if sum(flag for _, flag in self.leading) >= 3:
                self.frames = [item for item, _ in self.leading]
                self.voiced = sum(flag for _, flag in self.leading)
                self.leading.clear()
            return None

        self.frames.append(frame)
        self.voiced += int(voiced)
        self.tail = 0 if voiced else self.tail + 1
        if self.tail >= 26 or (len(self.frames) >= 175 and self.tail >= 12):
            return self.finish()
        if len(self.frames) >= 290:
            return self.finish(continue_speech=True)
        return None

    def finish(self, continue_speech=False):
        result = None
        if self.voiced >= 12:
            result = (np.concatenate(self.frames), self.overlap)
        self.frames = self.frames[-23:] if continue_speech else []
        self.overlap = len(self.frames) * FRAME / RATE
        self.voiced = 0
        self.tail = 0
        return result


class CaptionEngine:
    def __init__(self, models: Path):
        threads = min(4, max(1, (os.cpu_count() or 2) // 2))
        compute_type = "int8" if "int8" in ctranslate2.get_supported_compute_types("cpu") else "float32"
        self.native_whisper = models.parent / "native" / "whisper-cli"
        self.native_model = models / "whisper" / "ggml-base.en-q5_1.bin"
        self.whisper = None
        asr_weights = self.native_model if self.native_whisper.is_file() else models / "whisper" / "model.bin"
        if not asr_weights.is_file() or not (models / "translate" / "model.bin").is_file():
            raise FileNotFoundError("缺少离线模型。请完整解压压缩包，保留 models 文件夹。")
        if not self.native_whisper.is_file():
            self.whisper = WhisperModel(str(models / "whisper"), device="cpu", compute_type=compute_type,
                                        cpu_threads=threads, local_files_only=True)
        mt = models / "translate"
        self.translator = ctranslate2.Translator(str(mt), device="cpu", compute_type=compute_type,
                                                intra_threads=min(threads, 2))
        self.source = spm.SentencePieceProcessor(model_file=str(mt / "source.spm"))
        self.target = spm.SentencePieceProcessor(model_file=str(mt / "target.spm"))
        self.simplify = OpenCC("t2s")

    def recognize(self, audio, overlap):
        if self.whisper is None:
            text = self.recognize_native(audio, overlap)
        else:
            text = self.recognize_ct2(audio, overlap)
        return re.sub(r"\b(?:ROCm|ROCK[- ]?M|ROCK['’]EM|ROCKUM)\b", "ROCm", text, flags=re.I)

    def recognize_native(self, audio, overlap):
        # Pass audio in memory. Keep a short lead-in when a continuous phrase was split.
        audio = audio[round(max(0, overlap - 0.18) * RATE):]
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setparams((1, 2, RATE, 0, "NONE", ""))
            wav.writeframes(audio.astype("<i2", copy=False).tobytes())
        result = subprocess.run(
            [str(self.native_whisper), "-m", str(self.native_model), "-f", "-", "-l", "en",
             "-ng", "-t", "4", "-ac", "400", "-nt", "-np", "-nf", "-bo", "1", "-bs", "1",
             "-otxt", "-of", "-", "--prompt", HOTWORDS],
            input=buffer.getvalue(), capture_output=True, timeout=25,
        )
        if result.returncode:
            error = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
            raise RuntimeError(error[-1] if error else "本地识别程序退出。")
        return " ".join(result.stdout.decode("utf-8", errors="replace").split())

    def recognize_ct2(self, audio, overlap):
        segments, _ = self.whisper.transcribe(
            audio.astype(np.float32) / 32768, language="en", beam_size=3,
            condition_on_previous_text=False, without_timestamps=False,
            word_timestamps=bool(overlap), hotwords=HOTWORDS,
            no_speech_threshold=0.55, log_prob_threshold=-0.85,
            hallucination_silence_threshold=None,
        )
        caption = []
        for segment in segments:
            if overlap and segment.words:
                caption.append("".join(w.word for w in segment.words if w.end > overlap + 0.03))
            else:
                caption.append(segment.text)
        return " ".join(part.strip() for part in caption if part.strip())

    def translate(self, english):
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", english)
        tokens = [[">>cmn_Hans<<", *self.source.encode(sentence, out_type=str), "</s>"]
                  for sentence in sentences]
        results = self.translator.translate_batch(tokens, beam_size=4, max_decoding_length=150)
        text = "".join(self.target.decode([p for p in result.hypotheses[0]
                                          if p not in ("</s>", "<pad>")]) for result in results)
        text = self.simplify.convert(text).strip()
        if re.search(r"\bdevelopers?[’']? conference\b", english, re.I):
            text = re.sub(r"开发(?:商|人员|者)?(?:会议|大会)", "开发者大会", text)
        if re.search(r"\binference\b", english, re.I):
            text = text.replace("推论", "推理")
        return text


class LiveSession:
    def __init__(self, engine, source, notify, read_gain=None):
        self.engine = engine
        self.source = source
        self.notify = notify
        self.read_gain = read_gain
        self.stop = threading.Event()
        self.finished_capture = threading.Event()
        self.pending = Queue(maxsize=6)
        self.started_at = time.monotonic()

    def start(self):
        threading.Thread(target=self.capture, daemon=True).start()
        threading.Thread(target=self.recognize, daemon=True).start()

    def queue_phrase(self, phrase):
        if phrase:
            try:
                self.pending.put_nowait((time.monotonic(), *phrase))
            except Full:
                self.notify("warning", "处理跟不上语音，部分字幕已跳过。")

    def capture(self):
        phrases = Phrases()
        pending = np.empty(0, dtype=np.int16)
        last_level = 0
        clipped_until = 0
        try:
            for block in self.source(self.stop, lambda: self.notify("ready", None)):
                if block is None:
                    self.notify("warning", "麦克风输入出现丢帧。")
                    self.queue_phrase(phrases.finish())
                    phrases = Phrases()
                    pending = np.empty(0, dtype=np.int16)
                    continue
                now = time.monotonic()
                if self.read_gain is not None and len(block):
                    scaled = block.astype(np.int32) * self.read_gain()
                    if scaled.max() >= 32767 or scaled.min() <= -32768:
                        clipped_until = now + 0.7
                    block = np.clip(scaled, -32768, 32767).astype(np.int16)
                samples = np.concatenate((pending, block))
                count = len(samples) // FRAME * FRAME
                for offset in range(0, count, FRAME):
                    self.queue_phrase(phrases.push(samples[offset:offset + FRAME]))
                pending = samples[count:]
                if now - last_level >= 0.09 and len(block):
                    rms = np.sqrt(np.mean(np.square(block.astype(np.float32) / 32768)))
                    clipping = now < clipped_until
                    self.notify("level", (1.0 if clipping else float(min(1, rms * 12)), clipping))
                    last_level = now
            if len(pending):
                self.queue_phrase(phrases.push(np.pad(pending, (0, FRAME - len(pending)))))
            self.queue_phrase(phrases.finish())
        except Exception as error:
            self.notify("error", f"音频输入失败。{error}")
        finally:
            self.finished_capture.set()

    def recognize(self):
        try:
            while not self.finished_capture.is_set() or not self.pending.empty():
                try:
                    queued_at, audio, overlap = self.pending.get(timeout=0.12)
                except Empty:
                    continue
                english = self.engine.recognize(audio, overlap)
                if not english:
                    continue
                try:
                    chinese = self.engine.translate(english)
                except Exception as error:
                    self.notify("warning", f"中文翻译失败。{error}")
                    chinese = ""
                self.notify("caption", (queued_at - self.started_at, english, chinese,
                                        time.monotonic() - queued_at))
        except Exception as error:
            self.stop.set()
            self.notify("error", f"语音识别失败。{error}")
            self.finished_capture.wait(timeout=2)
        finally:
            self.notify("done", None)
