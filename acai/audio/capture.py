"""Thread-safe ring buffer and sounddevice input stream."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Optional

import numpy as np

try:
    import sounddevice as sd
except ImportError as e:  # pragma: no cover - optional until installed
    sd = None  # type: ignore[assignment, misc]
    _SD_IMPORT_ERROR = e
else:
    _SD_IMPORT_ERROR = None

DEFAULT_SAMPLE_RATE = 44100
DEFAULT_BLOCK_SIZE = 1024
DEFAULT_BUFFER_SECONDS = 4.0


@dataclass
class InputDeviceInfo:
    index: int
    name: str
    channels: int
    sample_rate: float


def list_input_devices() -> list[InputDeviceInfo]:
    """Return host API input-capable devices (indices match sounddevice)."""
    if sd is None:
        raise RuntimeError(
            "sounddevice is required for audio capture. Install with: pip install sounddevice"
        ) from _SD_IMPORT_ERROR
    devices = sd.query_devices()
    out: list[InputDeviceInfo] = []
    for i, d in enumerate(devices):
        if int(d.get("max_input_channels", 0) or 0) > 0:
            out.append(
                InputDeviceInfo(
                    index=i,
                    name=str(d.get("name", "")),
                    channels=int(d.get("max_input_channels", 1)),
                    sample_rate=float(d.get("default_samplerate") or DEFAULT_SAMPLE_RATE),
                )
            )
    return out


class AudioRingBuffer:
    """Fixed-length mono float32 ring; thread-safe writes and snapshot reads."""

    def __init__(self, capacity_samples: int):
        self._capacity = int(capacity_samples)
        self._buf = np.zeros(self._capacity, dtype=np.float32)
        self._write_pos = 0
        self._total_written = 0
        self._lock = threading.Lock()

    @property
    def capacity(self) -> int:
        return self._capacity

    def write_mono(self, data: np.ndarray) -> None:
        """Append mono float32 samples (1D)."""
        if data.ndim != 1:
            raise ValueError("write_mono expects 1D array")
        x = np.asarray(data, dtype=np.float32)
        n = x.shape[0]
        if n == 0:
            return
        with self._lock:
            end = self._write_pos + n
            if end <= self._capacity:
                self._buf[self._write_pos:end] = x
            else:
                first = self._capacity - self._write_pos
                self._buf[self._write_pos :] = x[:first]
                self._buf[: end - self._capacity] = x[first:]
            self._write_pos = end % self._capacity
            self._total_written += n

    def read_ordered_copy(self) -> np.ndarray:
        """Return contiguous oldest→newest copy (length min(total_written, capacity))."""
        with self._lock:
            filled = min(self._total_written, self._capacity)
            if filled == 0:
                return np.zeros(0, dtype=np.float32)
            if self._total_written < self._capacity:
                return self._buf[: self._write_pos].copy()
            # Full: oldest at write_pos
            return np.concatenate(
                (self._buf[self._write_pos :], self._buf[: self._write_pos])
            ).astype(np.float32, copy=False)


class AudioInputStream:
    """Manage a sounddevice InputStream writing into an AudioRingBuffer."""

    def __init__(
        self,
        *,
        device: Optional[int] = None,
        samplerate: int = DEFAULT_SAMPLE_RATE,
        blocksize: int = DEFAULT_BLOCK_SIZE,
        buffer_seconds: float = DEFAULT_BUFFER_SECONDS,
        channels: Optional[int] = None,
    ):
        if sd is None:
            raise RuntimeError(
                "sounddevice is required for audio capture. Install with: pip install sounddevice"
            ) from _SD_IMPORT_ERROR
        self.samplerate = int(samplerate)
        self.blocksize = int(blocksize)
        self.device = device
        self._channels = channels
        self._ring = AudioRingBuffer(int(buffer_seconds * self.samplerate))
        self._stream: Optional[sd.InputStream] = None
        self._lock = threading.Lock()

    @property
    def ring(self) -> AudioRingBuffer:
        return self._ring

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001
        if status:
            pass  # optional: could log xruns
        # indata: (frames, channels) float32
        mono = np.mean(indata, axis=1).astype(np.float32, copy=False)
        self._ring.write_mono(mono)

    def start(self) -> None:
        with self._lock:
            if self._stream is not None:
                return
            ch = self._channels
            if ch is None:
                if self.device is not None:
                    info = sd.query_devices(self.device)
                    ch = min(2, int(info.get("max_input_channels", 1) or 1))
                else:
                    ch = 1
            self._stream = sd.InputStream(
                device=self.device,
                channels=ch,
                samplerate=self.samplerate,
                blocksize=self.blocksize,
                dtype="float32",
                callback=self._callback,
            )
            self._stream.start()

    def stop(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.stop()
                self._stream.close()
                self._stream = None

    def restart(self, *, device: Optional[int] = None) -> None:
        self.stop()
        if device is not None:
            self.device = device
        self.start()
