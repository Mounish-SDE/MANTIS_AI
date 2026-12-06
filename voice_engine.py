import os

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import queue
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import numpy as np
import sounddevice as sd
import speech_recognition as sr


class VoiceEngine:
    """
    Crash-safe microphone engine tuned for Indian English (en-IN):
1. Non-blocking callback + Queue stream (recovers automatically after Windows Sleep/Wake)
2. Ambient noise calibration (ignores fan/room noise)
3. Snappy wake-word detection (0.35s) & command detection (0.55s)
4. Fast online en-IN with retry; offline faster-whisper when offline mode is enabled
    """

    def __init__(
        self,
        model_size: str = "base",
        sample_rate: int = 16000,
        silence_threshold: float = 0.012,
        silence_duration: float = 0.45,
        prefer_online_en_in: bool = True,
    ):
        self.model_size = model_size
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self.silence_duration = silence_duration
        self.prefer_online_en_in = prefer_online_en_in
        self.recognizer = sr.Recognizer()
        self.recognizer.operation_timeout = 3.0
        self.model = None

        self._calibrate_noise()
        mode_lbl = "online en-IN" if self.prefer_online_en_in else "100% offline"
        print(f"Speech recognition ready ({mode_lbl}, threshold={self.silence_threshold:.3f}).", flush=True)

    def set_online_recognition(self, enabled: bool) -> None:
        self.prefer_online_en_in = bool(enabled)

    def _calibrate_noise(self) -> None:
        """Measures 0.4s of room silence so fan noise never triggers false commands."""
        try:
            samples = int(self.sample_rate * 0.4)
            rec = sd.rec(samples, samplerate=self.sample_rate, channels=1, dtype="float32")
            sd.wait()
            ambient_rms = float(np.sqrt(np.mean(rec.flatten() ** 2)))
            self.silence_threshold = max(0.012, min(0.028, ambient_rms * 1.6))
        except Exception:
            pass

    def _normalize_audio(self, audio: np.ndarray) -> np.ndarray:
        """Boosts quiet mic audio to optimal clarity before transcription."""
        peak = float(np.max(np.abs(audio)))
        if peak > 0.001:
            audio = audio * (0.85 / peak)
        return np.clip(audio, -1.0, 1.0)

    def _get_offline_model(self):
        if self.model is None:
            from faster_whisper import WhisperModel
            print(f"Offline mode: loading fallback speech model ({self.model_size})...", flush=True)
            self.model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type="int8",
                cpu_threads=4,
            )
        return self.model

    def _transcribe_groq_whisper(self, audio_float32: np.ndarray) -> str | None:
        rms = float(np.sqrt(np.mean(audio_float32 ** 2))) if len(audio_float32) else 0.0
        if len(audio_float32) < int(self.sample_rate * 0.4) or rms < max(0.028, self.silence_threshold * 1.3):
            return ""
        try:
            import io, wave, requests, config
            groq_key = getattr(config, "GROQ_API_KEY", os.environ.get("GROQ_API_KEY", "")).strip()
            if not groq_key:
                return None
            pcm = (audio_float32 * 32767).astype(np.int16)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(self.sample_rate)
                wf.writeframes(pcm.tobytes())
            buf.seek(0)
            resp = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {groq_key}"},
                files={"file": ("cmd.wav", buf, "audio/wav")},
                data={
                    "model": "whisper-large-v3-turbo",
                    "language": "en",
                    "prompt": "MANTIS, Hey MANTIS, Hi bro, PyCharm, IntelliJ, YouTube, ChatGPT, GitHub, VS Code, Notepad, Spotify, 1080p, 720p, 144p, 4K, Wi-Fi, Bluetooth",
                    "temperature": "0",
                },
                timeout=3.5,
            )
            if resp.status_code == 200:
                txt = (resp.json().get("text") or "").strip()
                if txt.lower().strip(" .!?") in {"", "you", "thank you", "thanks", "thanks for watching", "bye", "hmm", "uh", "um"}:
                    return ""
                return txt
        except Exception:
            pass
        return None

    def _transcribe_online_en_in(self, audio_float32: np.ndarray) -> str | None:
        pcm_int16 = (audio_float32 * 32767).astype(np.int16)
        audio_data = sr.AudioData(pcm_int16.tobytes(), self.sample_rate, 2)
        for _ in range(2):
            try:
                return self.recognizer.recognize_google(audio_data, language="en-IN").strip()
            except sr.UnknownValueError:
                return ""
            except Exception:
                continue
        return None

    def _transcribe_offline(self, audio_float32: np.ndarray) -> str:
        try:
            model = self._get_offline_model()
            segments, _ = model.transcribe(
                audio_float32,
                beam_size=2,
                language="en",
                initial_prompt=(
                    "Hi bro, Hey bro, Hey MANTIS, YouTube, Paint, Calculator, Notepad, Word, VS Code, Chrome, "
                    "draw, erase, delete, clear, play, pause, volume, brightness, bro mute, stop listening."
                ),
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
        except Exception as exc:
            print(f"Offline transcription error: {exc}", flush=True)
            return ""

    def _transcribe_audio(self, audio_data: np.ndarray) -> str:
        if self.prefer_online_en_in:
            online_text = self._transcribe_online_en_in(audio_data)
            if online_text is not None:
                return online_text
            if self.model is not None:
                return self._transcribe_offline(audio_data)
            return ""
        return self._transcribe_offline(audio_data)

    def listen_for_wake_word(
        self,
        max_wait_seconds: float = 30.0,
        stop_check: Callable[[], bool] | None = None,
        on_level: Callable[[float], None] | None = None,
    ) -> str:
        """Fast short-burst listener optimized for Standby wake-word detection."""
        return self.listen(
            max_wait_seconds=max_wait_seconds,
            max_record_seconds=3.5,
            stop_check=stop_check,
            on_level=on_level,
            min_active_chunks=2,
            silence_duration_override=0.35,
        )

    def listen(
        self,
        max_wait_seconds: float = 30.0,
        max_record_seconds: float = 12.0,
        stop_check: Callable[[], bool] | None = None,
        on_level: Callable[[float], None] | None = None,
        min_active_chunks: int = 3,
        silence_duration_override: float | None = None,
    ) -> str:
        chunk_duration = 0.08
        chunk_samples = int(self.sample_rate * chunk_duration)
        sil_dur = silence_duration_override if silence_duration_override is not None else self.silence_duration
        max_silent_chunks = max(3, int(sil_dur / chunk_duration))

        pre_roll = deque(maxlen=4)
        recorded_chunks = []
        speech_started = False
        silent_chunks = 0
        active_chunks = 0

        print("\nListening... (speak now)", flush=True)

        while not (stop_check and stop_check()):
            audio_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)

            def _cb(indata, frames, time_info, status):
                try:
                    audio_q.put_nowait(indata[:, 0].copy())
                except queue.Full:
                    pass

            stalled_count = 0
            try:
                with sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="float32",
                    blocksize=chunk_samples,
                    callback=_cb,
                ):
                    while True:
                        if stop_check and stop_check():
                            return ""

                        try:
                            chunk_flat = audio_q.get(timeout=0.25)
                            stalled_count = 0
                        except queue.Empty:
                            stalled_count += 1
                            # Recover automatically if audio device stalled (e.g. after Sleep/Wake).
                            if stalled_count >= 8:
                                break
                            continue

                        rms = float(np.sqrt(np.mean(chunk_flat ** 2)))
                        if on_level:
                            on_level(min(1.0, rms * 10.0))

                        if not speech_started:
                            pre_roll.append(chunk_flat)
                            if rms > self.silence_threshold:
                                speech_started = True
                                recorded_chunks = list(pre_roll)
                                silent_chunks = 0
                                active_chunks = 1
                        else:
                            recorded_chunks.append(chunk_flat)
                            if rms <= self.silence_threshold:
                                silent_chunks += 1
                            else:
                                silent_chunks = 0
                                active_chunks += 1

                            total_recorded = len(recorded_chunks) * chunk_duration
                            if silent_chunks >= max_silent_chunks or total_recorded >= max_record_seconds:
                                if active_chunks >= min_active_chunks:
                                    print("Transcribing...", flush=True)
                                    audio_data = self._normalize_audio(np.concatenate(recorded_chunks))
                                    return self._transcribe_audio(audio_data)
                                recorded_chunks = []
                                pre_roll.clear()
                                speech_started = False
                                silent_chunks = 0
                                active_chunks = 0
            except Exception as exc:
                print(f"Mic input error: {exc}", flush=True)
                time.sleep(0.3)

            # Stream stalled or errored: reset buffer and reopen cleanly.
            recorded_chunks = []
            pre_roll.clear()
            speech_started = False
            silent_chunks = 0
            active_chunks = 0
            time.sleep(0.15)

        return ""

    def listen_dictation_stream(
        self,
        on_phrase: Callable[[str], None],
        stop_check: Callable[[], bool],
        on_level: Callable[[float], None] | None = None,
        silence_duration: float = 0.24,
        max_record_seconds: float = 3.0,
    ) -> None:
        """Continuously records and transcribes phrases in parallel without closing the mic."""
        chunk_duration = 0.06
        chunk_samples = int(self.sample_rate * chunk_duration)
        max_silent_chunks = max(3, int(silence_duration / chunk_duration))

        pre_roll = deque(maxlen=4)
        recorded_chunks: list[np.ndarray] = []
        speech_started = False
        silent_chunks = 0
        active_chunks = 0

        fut_queue: queue.Queue = queue.Queue()
        pool = ThreadPoolExecutor(max_workers=3)

        def _consumer():
            while True:
                fut = fut_queue.get()
                if fut is None:
                    break
                try:
                    text = fut.result(timeout=6.0)
                    if text and not stop_check():
                        on_phrase(text)
                except Exception:
                    pass

        consumer_thread = threading.Thread(target=_consumer, daemon=True)
        consumer_thread.start()

        audio_q: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)

        def _cb(indata, frames, time_info, status):
            try:
                audio_q.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=chunk_samples,
                callback=_cb,
            ):
                while not stop_check():
                    try:
                        chunk_flat = audio_q.get(timeout=0.25)
                    except queue.Empty:
                        continue

                    rms = float(np.sqrt(np.mean(chunk_flat ** 2)))
                    if on_level:
                        on_level(min(1.0, rms * 10.0))

                    if not speech_started:
                        pre_roll.append(chunk_flat)
                        if rms > self.silence_threshold:
                            speech_started = True
                            recorded_chunks = list(pre_roll)
                            silent_chunks = 0
                            active_chunks = 1
                    else:
                        recorded_chunks.append(chunk_flat)
                        if rms <= self.silence_threshold:
                            silent_chunks += 1
                        else:
                            silent_chunks = 0
                            active_chunks += 1

                        total_recorded = len(recorded_chunks) * chunk_duration
                        if silent_chunks >= max_silent_chunks or total_recorded >= max_record_seconds:
                            if active_chunks >= 2:
                                audio_data = self._normalize_audio(np.concatenate(recorded_chunks))
                                fut = pool.submit(self._transcribe_audio, audio_data)
                                fut_queue.put(fut)
                            recorded_chunks = []
                            pre_roll.clear()
                            speech_started = False
                            silent_chunks = 0
                            active_chunks = 0
        except Exception as exc:
            print(f"Dictation stream error: {exc}", flush=True)
        finally:
            fut_queue.put(None)
            pool.shutdown(wait=False)