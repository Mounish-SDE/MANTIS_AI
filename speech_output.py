import os
os.environ.setdefault("MULTIDICT_NO_EXTENSIONS", "1")
os.environ.setdefault("YARL_NO_EXTENSIONS", "1")
os.environ.setdefault("AIOHTTP_NO_EXTENSIONS", "1")
import threading
_EDGE_LOCK = threading.Lock()
try:
    import edge_tts as _EDGE_TTS_MOD
except Exception:
    _EDGE_TTS_MOD = None
import asyncio
import ctypes
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
import sounddevice as sd
import win32com.client


class SpeechOutput:
    """TTS engine with Jenny (Edge-TTS), optional ElevenLabs streaming, local cache, speed control, and instant abort."""

    def __init__(
        self,
        elevenlabs_api_key: str = "",
        elevenlabs_voice_id: str = "",
        fallback_edge_voice: str = "en-US-JennyNeural",
    ):
        try:
            import config
            cfg_key = getattr(config, "ELEVENLABS_API_KEY", "")
            cfg_voice = getattr(config, "ELEVENLABS_VOICE_ID", "")
        except Exception:
            cfg_key, cfg_voice = "", ""

        raw_key = (elevenlabs_api_key or cfg_key or os.environ.get("ELEVENLABS_API_KEY", "")).strip()
        if raw_key.startswith("your_"):
            raw_key = ""
        self.api_key = raw_key
        self.voice_id = (elevenlabs_voice_id or cfg_voice or "hpp4J3VqNfWAUOO0d1Us").strip()
        self.fallback_edge_voice = fallback_edge_voice
        self.edge_rate_pct = 0
        self._lock = threading.Lock()
        self._speaking_event = threading.Event()
        self._stop_event = threading.Event()
        self._last_stop_time = 0.0
        self._active_alias = ""
        self._session = requests.Session()
        self._use_pcm = True
        self._cache_dir = Path(__file__).resolve().parent / "speech_cache"
        self._cache_dir.mkdir(exist_ok=True)
        self._sapi = None

    def set_rate(self, mode: str) -> str:
        m = (mode or "normal").strip().lower()
        if m == "slow":
            self.edge_rate_pct = -25
            if self._sapi not in (None, False):
                self._sapi.Rate = -2
            return "Speaking slowly."
        if m == "fast":
            self.edge_rate_pct = 25
            if self._sapi not in (None, False):
                self._sapi.Rate = 3
            return "Speaking faster."
        self.edge_rate_pct = 0
        if self._sapi not in (None, False):
            self._sapi.Rate = 1
        return "Speech speed set to normal."

    def _get_sapi(self):
        if self._sapi is None:
            try:
                sapi = win32com.client.Dispatch("SAPI.SpVoice")
                sapi.Rate = -2 if self.edge_rate_pct < 0 else (3 if self.edge_rate_pct > 0 else 1)
                sapi.Volume = 100
                for v in sapi.GetVoices():
                    desc = v.GetDescription().lower()
                    if "zira" in desc or "heera" in desc or "female" in desc:
                        sapi.Voice = v
                        break
                self._sapi = sapi
            except Exception:
                self._sapi = False
        return self._sapi if self._sapi is not False else None

    def _clean_for_speech(self, text: str) -> str:
        clean = re.sub(r"[*_`#]+", "", text or "")
        clean = re.sub(r"https?://\S+", "", clean)
        clean = re.sub(r"\s+", " ", clean).strip()
        return clean

    def _cache_path(self, clean_text: str, ext: str = "mp3") -> Path:
        tag = f"el_095|{self.voice_id}" if self.api_key else f"edge|{self.fallback_edge_voice}|{self.edge_rate_pct}"
        key = hashlib.md5(f"{tag}|{clean_text}".encode("utf-8")).hexdigest()
        return self._cache_dir / f"{key}.{ext}"

    def _play_pcm_bytes(self, pcm_bytes: bytes) -> None:
        if not pcm_bytes or self._stop_event.is_set():
            return
        stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16", blocksize=512, latency="low")
        try:
            stream.start()
            step = 1024
            for i in range(0, len(pcm_bytes), step):
                if self._stop_event.is_set():
                    stream.abort(ignore_errors=True)
                    break
                chunk = pcm_bytes[i : i + step]
                if len(chunk) % 2 == 1:
                    chunk = chunk[:-1]
                if chunk:
                    stream.write(chunk)
        finally:
            try:
                if self._stop_event.is_set():
                    stream.abort(ignore_errors=True)
                else:
                    stream.stop(ignore_errors=True)
                stream.close(ignore_errors=True)
            except Exception:
                pass

    def _play_mp3_file(self, mp3_path: Path) -> None:
        if self._stop_event.is_set() or not mp3_path.exists():
            return
        winmm = ctypes.windll.winmm
        alias = f"mantis_tts_{threading.get_ident()}"
        self._active_alias = alias
        winmm.mciSendStringW(f"close {alias}", None, 0, 0)
        err = winmm.mciSendStringW(f'open "{mp3_path}" type mpegvideo alias {alias}', None, 0, 0)
        if err != 0:
            self._active_alias = ""
            raise RuntimeError(f"MCI open failed (code {err})")
        try:
            winmm.mciSendStringW(f"play {alias}", None, 0, 0)
            buf = ctypes.create_unicode_buffer(64)
            deadline = time.time() + 60.0
            while time.time() < deadline:
                if self._stop_event.is_set():
                    break
                winmm.mciSendStringW(f"status {alias} mode", buf, 64, 0)
                mode = buf.value.strip().lower()
                if mode not in ("playing", "seeking"):
                    break
                time.sleep(0.02)
        finally:
            winmm.mciSendStringW(f"stop {alias}", None, 0, 0)
            winmm.mciSendStringW(f"close {alias}", None, 0, 0)
            self._active_alias = ""

    def _play_mp3_bytes(self, mp3_bytes: bytes, cache_path: Path | None = None) -> None:
        if not mp3_bytes or self._stop_event.is_set():
            return
        target = cache_path or (self._cache_dir / f"_temp_{threading.get_ident()}.mp3")
        target.write_bytes(mp3_bytes)
        self._play_mp3_file(target)

    def _stream_elevenlabs_pcm(self, text: str, cache_pcm: Path) -> bool:
        url = (
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/stream"
            "?output_format=pcm_24000&optimize_streaming_latency=4"
        )
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": "eleven_flash_v2_5",
            "voice_settings": {"stability": 0.55, "similarity_boost": 0.75, "speed": 0.95},
        }
        with self._session.post(url, headers=headers, json=payload, stream=True, timeout=6) as resp:
            if resp.status_code == 401:
                self.api_key = ""
                return False
            if resp.status_code == 402:
                return False
            if resp.status_code in (400, 403):
                self._use_pcm = False
                return False
            resp.raise_for_status()

            pcm_buf = bytearray()
            leftover = b""
            stream = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16", blocksize=512, latency="low")
            try:
                stream.start()
                for raw_chunk in resp.iter_content(chunk_size=512):
                    if self._stop_event.is_set():
                        stream.abort(ignore_errors=True)
                        break
                    if not raw_chunk:
                        continue
                    data = leftover + raw_chunk
                    if len(data) % 2 == 1:
                        leftover = data[-1:]
                        data = data[:-1]
                    else:
                        leftover = b""
                    if data:
                        stream.write(data)
                        pcm_buf.extend(data)
            finally:
                try:
                    if self._stop_event.is_set():
                        stream.abort(ignore_errors=True)
                    else:
                        stream.stop(ignore_errors=True)
                    stream.close(ignore_errors=True)
                except Exception:
                    pass

            if pcm_buf and not self._stop_event.is_set():
                try:
                    cache_pcm.write_bytes(bytes(pcm_buf))
                except Exception:
                    pass
            return bool(pcm_buf) or self._stop_event.is_set()

    def _synthesize_elevenlabs_mp3(self, text: str) -> bytes:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}/stream?optimize_streaming_latency=4"
        headers = {
            "xi-api-key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": text,
            "model_id": "eleven_flash_v2_5",
            "voice_settings": {"stability": 0.55, "similarity_boost": 0.75, "speed": 0.95},
        }
        resp = self._session.post(url, headers=headers, json=payload, timeout=6)
        if resp.status_code == 401:
            self.api_key = ""
        resp.raise_for_status()
        return resp.content

    def _speak_chunked_mp3(self, text: str) -> bool:
        if self._stop_event.is_set():
            return True
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if len(sentences) <= 1:
            mp3_bytes = self._synthesize_elevenlabs_mp3(text)
            if not self._stop_event.is_set():
                self._play_mp3_bytes(mp3_bytes)
            return True

        first = sentences[0]
        rest = " ".join(sentences[1:])
        with ThreadPoolExecutor(max_workers=1) as pool:
            future_rest = pool.submit(self._synthesize_elevenlabs_mp3, rest)
            first_bytes = self._synthesize_elevenlabs_mp3(first)
            if not self._stop_event.is_set():
                self._play_mp3_bytes(first_bytes)
            if not self._stop_event.is_set():
                rest_bytes = future_rest.result(timeout=6)
                if rest_bytes and not self._stop_event.is_set():
                    self._play_mp3_bytes(rest_bytes)
        return True

    async def _synthesize_edge_bytes(self, text: str) -> bytes | None:
        edge_tts = _EDGE_TTS_MOD
        if edge_tts is None:
            return None

        rate_str = f"{self.edge_rate_pct:+d}%"
        communicate = edge_tts.Communicate(text, self.fallback_edge_voice, rate=rate_str)
        buf = bytearray()
        async for chunk in communicate.stream():
            if self._stop_event.is_set():
                break
            if chunk["type"] == "audio":
                buf.extend(chunk["data"])
        return bytes(buf)

    def _synth_edge_sync(self, text: str, timeout_s: float = 5.0) -> bytes | None:
        if self._stop_event.is_set():
            return None
        return asyncio.run(
            asyncio.wait_for(self._synthesize_edge_bytes(text), timeout=timeout_s)
        )

    def _speak_edge_pipelined(self, text: str, cache_mp3: Path | None = None) -> bool:
        if self._stop_event.is_set() or _EDGE_TTS_MOD is None:
            return False
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if len(sentences) <= 1 or len(text) <= 180:
            mp3_bytes = self._synth_edge_sync(text, timeout_s=4.5)
            if mp3_bytes and not self._stop_event.is_set():
                self._play_mp3_bytes(mp3_bytes, cache_mp3)
                return True
            return bool(self._stop_event.is_set())

        first = sentences[0]
        rest = " ".join(sentences[1:])
        with ThreadPoolExecutor(max_workers=1) as pool:
            future_rest = pool.submit(self._synth_edge_sync, rest, 6.0)
            first_bytes = self._synth_edge_sync(first, 4.0)
            if first_bytes and not self._stop_event.is_set():
                self._play_mp3_bytes(first_bytes)
            else:
                return bool(self._stop_event.is_set())
            if not self._stop_event.is_set():
                rest_bytes = future_rest.result(timeout=6.0)
                if rest_bytes and not self._stop_event.is_set():
                    self._play_mp3_bytes(rest_bytes)
        return True

    def _speak_sapi_interruptible(self, text: str) -> None:
        sapi = self._get_sapi()
        if sapi is None or self._stop_event.is_set():
            return
        try:
            # SVSFlagsAsync = 1 | SVSFPurgeBeforeSpeak = 2 -> 3
            sapi.Speak(text, 3)
            deadline = time.time() + 60.0
            while time.time() < deadline:
                if self._stop_event.is_set():
                    sapi.Speak("", 3)
                    break
                if sapi.WaitUntilDone(25):
                    break
        except Exception:
            pass

    def prewarm(self, phrases: list[str] | None = None) -> None:
        targets = phrases or [
            "Hi boss!",
            "Okay, say Hi bro when you need me.",
            "Pausing voice.",
        ]
        for p in targets:
            clean = self._clean_for_speech(p)
            if not clean:
                continue
            path = self._cache_path(clean, "mp3")
            if not path.exists():
                try:
                    data = (
                        self._synthesize_elevenlabs_mp3(clean)
                        if self.api_key
                        else asyncio.run(self._synthesize_edge_bytes(clean))
                    )
                    if data:
                        path.write_bytes(data)
                except Exception:
                    pass

    def is_speaking(self) -> bool:
        return self._speaking_event.is_set()

    def stop(self) -> None:
        self._last_stop_time = time.monotonic()
        self._stop_event.set()
        self._speaking_event.clear()
        try:
            winmm = ctypes.windll.winmm
            if self._active_alias:
                winmm.mciSendStringW(f"stop {self._active_alias}", None, 0, 0)
                winmm.mciSendStringW(f"close {self._active_alias}", None, 0, 0)
        except Exception:
            pass
        try:
            if self._sapi not in (None, False):
                self._sapi.Speak("", 3)
        except Exception:
            pass

    def speak(self, text: str, blocking: bool = True) -> None:
        clean = self._clean_for_speech(text)
        if not clean:
            return
        if (time.monotonic() - self._last_stop_time) < 0.8:
            return

        with self._lock:
            if (time.monotonic() - self._last_stop_time) < 0.8:
                return
            self._stop_event.clear()
            self._speaking_event.set()
            try:
                cache_pcm = self._cache_path(clean, "pcm")
                if cache_pcm.exists():
                    try:
                        self._play_pcm_bytes(cache_pcm.read_bytes())
                        return
                    except Exception:
                        if self._stop_event.is_set():
                            return

                if self._stop_event.is_set():
                    return

                cache_mp3 = self._cache_path(clean, "mp3")
                if cache_mp3.exists():
                    try:
                        self._play_mp3_file(cache_mp3)
                        return
                    except Exception:
                        if self._stop_event.is_set():
                            return

                if self._stop_event.is_set():
                    return

                if self.api_key:
                    try:
                        if self._use_pcm and self._stream_elevenlabs_pcm(clean, cache_pcm):
                            return
                    except Exception:
                        if self._stop_event.is_set():
                            return

                    if not self._stop_event.is_set() and self.api_key:
                        try:
                            if self._speak_chunked_mp3(clean):
                                return
                        except Exception:
                            if self._stop_event.is_set():
                                return

                if self._stop_event.is_set():
                    return

                try:
                    if self._speak_edge_pipelined(clean, cache_mp3):
                        return
                except Exception:
                    if self._stop_event.is_set():
                        return

                self._speak_sapi_interruptible(clean)
            finally:
                self._speaking_event.clear()