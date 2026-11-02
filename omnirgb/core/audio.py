"""
OmniRGB - Audio Level Engine
Captures the microphone / line-in signal level (RMS) for the Sound Reactive
lighting effect. Smooths the raw level into a 0.0 - 1.0 value that drives the
RGB lighting relative to the sound being played.
"""

import threading
import logging
from typing import Optional, Callable

try:
    import numpy as np
    SOUNDDEVICE_AVAILABLE = True
except Exception:
    np = None
    SOUNDDEVICE_AVAILABLE = False

try:
    import sounddevice as sd
    _SD_AVAILABLE = True
except Exception:
    sd = None
    _SD_AVAILABLE = False

# Fallback level when no audio backend is available (e.g. headless environments)
DEFAULT_LEVEL: float = 0.0


class AudioEngine:
    """
    Monitors real-time audio input level for the Sound Reactive effect.

    Uses the OS audio backend via `sounddevice` (PortAudio) when available and
    gracefully degrades when it is not (headless / no mic / missing libportaudio).
    """

    def __init__(
        self,
        device: Optional[str] = None,
        sample_rate: int = 44100,
        smoothing: float = 0.85,
        block_duration: float = 0.05,
        prefer_monitor: bool = True,
    ):
        self.device = device
        self.sample_rate = sample_rate
        self.smoothing = smoothing
        self.block_duration = block_duration
        self.prefer_monitor = prefer_monitor
        self._level: float = DEFAULT_LEVEL
        self._running: bool = False
        self._stream = None
        self._callback: Optional[Callable[[float], None]] = None
        self._lock = threading.Lock()

    def _resolve_monitor_device(self):
        """Find a system audio monitor (loopback) capture device, if any."""
        try:
            import sounddevice as sd
            devices = sd.query_devices()
            fallback_host = None
            for i, d in enumerate(devices):
                name = str(d.get('name') or '')
                direction = str(d.get('direction') or 'in').lower()
                if 'monitor' in name.lower() and direction in ('in', 'input'):
                    return i
                if fallback_host is None and str(d.get('hostapi') or '').lower() in ('pulseaudio', 'alsa', 'pipewire'):
                    fallback_host = i
            if fallback_host is not None:
                return fallback_host
        except Exception:
            pass
        return None

    @property
    def is_available(self) -> bool:
        return _SD_AVAILABLE and SOUNDDEVICE_AVAILABLE

    def start(self, callback: Optional[Callable[[float], None]] = None) -> bool:
        """Start the audio input stream. Returns True on success."""
        if not self.is_available:
            return False
        try:
            self._callback = callback

            blocksize = max(64, int(self.sample_rate * self.block_duration))

            # Prefer a system audio monitor (loopback) source over a microphone
            dev = self.device
            if dev is None and self.prefer_monitor:
                idx = self._resolve_monitor_device()
                if idx is not None:
                    dev = idx

            def _audio_cb(indata, frames, time_info, status):
                try:
                    with self._lock:
                        if indata is not None and len(indata) > 0:
                            data = indata[:, 0].astype(np.float64)
                            if data.size > 0:
                                rms = float((data ** 2).mean() ** 0.5)
                                target = min(1.0, rms * 3.5)
                                self._level = (self.smoothing * self._level) + ((1.0 - self.smoothing) * target)
                        if self._callback is not None:
                            try:
                                self._callback(self._level)
                            except Exception:
                                pass
                except Exception:
                    pass

            stream = sd.InputStream(
                samplerate=self.sample_rate,
                blocksize=blocksize,
                device=dev,
                channels=1,
                callback=_audio_cb,
            )
            self._stream = stream
            stream.start()
            self._running = True
            return True
        except Exception:
            self._running = False
            return False

    def stop(self) -> bool:
        """Stop the audio input stream. Returns True if a stream was running."""
        if not self._running:
            return False
        try:
            if self._stream is not None:
                try:
                    self._stream.stop()
                except Exception:
                    pass
                try:
                    self._stream.close()
                except Exception:
                    pass
        except Exception:
            pass
        finally:
            self._running = False
        return True

    def get_level(self) -> float:
        """Return the current smoothed audio level in the 0.0 - 1.0 range."""
        with self._lock:
            return float(self._level)

    def is_running(self) -> bool:
        return self._running
