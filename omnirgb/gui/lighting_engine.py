"""
OmniRGB - Live Lighting Engine (GUI side)

* Renders the composed frame (base effect + independent group effects) at ~30 FPS
  for the on-screen preview of the selected keyboard.
* Drives EVERY connected keyboard according to its `hardware_strategy()`: live
  per-key colors must keep flowing even while another keyboard is selected.
* Each keyboard has its own background thread that keeps only the newest pending
  job, so the UI never blocks on HID writes (a flash upload takes seconds) and
  multi-packet transactions are never interleaved.
"""

import threading
import time
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from omnirgb.core.audio import AudioEngine
from omnirgb.core.device import KeyboardDevice
from omnirgb.core.effects import uses_audio

PREVIEW_FPS = 30
KEEPALIVE_S = 0.15     # RAM colors fade after ~200 ms without a refresh

STRATEGY_TEXT = {
    "native": "🟢 Teclado: efecto propio del firmware (sin grupos activos).",
    "per_key_snapshot": "🟡 Teclado: colores fijos por tecla. {note}",
    "per_key_stream": "🟣 Teclado: efecto base y grupos en vivo.",
    "preview_only": "🟠 {note}",
}


class HardwareWriter(threading.Thread):
    """Background worker that executes the most recent hardware job only."""

    def __init__(self):
        super().__init__(name="omnirgb-hw-writer", daemon=True)
        self._cond = threading.Condition()
        self._job: Optional[Callable[[], bool]] = None
        self._on_done: Optional[Callable[[bool], None]] = None
        self._stopped = False
        self.busy = False

    def submit(self, job: Callable[[], bool], on_done: Optional[Callable[[bool], None]] = None):
        with self._cond:
            self._job = job          # coalesce: newer job replaces a pending one
            self._on_done = on_done
            self._cond.notify()

    def stop(self):
        with self._cond:
            self._stopped = True
            self._cond.notify()

    def run(self):
        while True:
            with self._cond:
                while self._job is None and not self._stopped:
                    self._cond.wait()
                if self._stopped:
                    return
                job, self._job = self._job, None
                on_done, self._on_done = self._on_done, None
                self.busy = True
            ok = False
            try:
                ok = bool(job())
            except Exception as exc:  # never kill the worker
                print(f"[OmniRGB] hardware write failed: {exc}")
            finally:
                self.busy = False
            if on_done:
                on_done(ok)


class LightingEngine(QObject):
    frame_rendered = Signal(object)        # Dict[str, RGBColor] of the selected keyboard
    status_changed = Signal(str)
    hardware_result = Signal(str, bool)    # device_id, success of a requested write

    def __init__(self, parent=None):
        super().__init__(parent)
        self.device: Optional[KeyboardDevice] = None
        self.keyboards: List[KeyboardDevice] = []
        self.paused = False        # True while a tool (calibration) drives the LEDs
        self._writers: Dict[str, HardwareWriter] = {}
        self._last_sent: Dict[str, tuple] = {}     # device_id -> (time, frame)
        self._dirty: Dict[str, KeyboardDevice] = {}
        self._t0 = time.monotonic()
        self._last_status = ""

        self.audio = AudioEngine()

        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / PREVIEW_FPS))
        self._timer.timeout.connect(self._tick)

        # Debounce hardware pushes coming from sliders / rapid UI changes
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(150)
        self._debounce.timeout.connect(self._flush_hardware)

    # ------------------------------------------------------------------
    def now(self) -> float:
        return time.monotonic() - self._t0

    def _writer(self, dev: KeyboardDevice) -> HardwareWriter:
        writer = self._writers.get(dev.device_id)
        if writer is None:
            writer = HardwareWriter()
            writer.start()
            self._writers[dev.device_id] = writer
        return writer

    def set_keyboards(self, keyboards: List[KeyboardDevice]):
        """All connected keyboards: each one receives its saved state right away."""
        self.keyboards = list(keyboards)
        self._last_sent.clear()
        for dev in self.keyboards:
            self.push_hardware(immediate=True, device=dev)
        if self.keyboards and not self._timer.isActive():
            self._timer.start()

    def set_device(self, device: Optional[KeyboardDevice]):
        """The keyboard shown in the preview."""
        self.device = device
        if device is not None and all(k is not device for k in self.keyboards):
            self.keyboards.append(device)
        if self.keyboards and not self._timer.isActive():
            self._timer.start()
        self._emit_status()

    def shutdown(self):
        self._timer.stop()
        self._debounce.stop()
        self.audio.stop()
        for writer in self._writers.values():
            writer.stop()
        for writer in self._writers.values():
            writer.join(timeout=15)
        for dev in self.keyboards:
            try:
                dev.on_app_exit()
            except Exception as exc:
                print(f"[OmniRGB] {dev.device_id}: {exc}")

    # ------------------------------------------------------------------
    def push_hardware(self, immediate: bool = False, device: Optional[KeyboardDevice] = None):
        """Request that the current state is written to the keyboard."""
        dev = device or self.device
        if dev is None:
            return
        self._dirty[dev.device_id] = dev
        if immediate:
            self._debounce.stop()
            self._flush_hardware()
        else:
            self._debounce.start()

    def _flush_hardware(self):
        if self.paused:
            return
        dirty, self._dirty = self._dirty, {}
        for dev in dirty.values():
            self._push_one(dev)
        self._emit_status()

    def _push_one(self, dev: KeyboardDevice):
        def done(ok, dev_id=dev.device_id):
            self.hardware_result.emit(dev_id, ok)

        strategy = dev.hardware_strategy()
        if strategy == "per_key_snapshot":
            frame = dev.render_snapshot()
            self._writer(dev).submit(lambda d=dev, f=frame: d.send_key_colors(f), done)
        elif strategy == "per_key_stream":
            self._last_sent.pop(dev.device_id, None)    # next tick sends right away
            done(True)
        else:                                           # "native" or "preview_only"
            self._writer(dev).submit(dev.apply_native, done)

    def _emit_status(self):
        dev = self.device
        if dev is None:
            return
        text = STRATEGY_TEXT[dev.hardware_strategy()].format(note=dev.per_key_note)
        if text != self._last_status:
            self._last_status = text
            self.status_changed.emit(text)

    # ------------------------------------------------------------------
    def _audio_level(self) -> float:
        """Live level while some visible layer uses Sound Reactive."""
        if any(uses_audio(d) for d in self.keyboards) and self.audio.is_available:
            if not self.audio.is_running():
                self.audio.start()
            return self.audio.get_level()
        if self.audio.is_running():
            self.audio.stop()
        return 0.0

    def _stream_if_needed(self, dev: KeyboardDevice, frame, t: float):
        writer = self._writer(dev)
        if writer.busy:
            return
        last = self._last_sent.get(dev.device_id)
        if last is not None:
            elapsed = t - last[0]
            if elapsed < 1.0 / max(1, dev.max_stream_fps):
                return
            if frame == last[1] and elapsed < KEEPALIVE_S:
                return
        self._last_sent[dev.device_id] = (t, frame)
        writer.submit(lambda d=dev, f=frame: d.send_key_colors(f))

    def _tick(self):
        t = self.now()
        level = self._audio_level()
        for dev in self.keyboards:
            dev.audio_level = level
            selected = dev is self.device
            streaming = not self.paused and dev.hardware_strategy() == "per_key_stream"
            if not selected and not streaming:
                continue
            frame = dev.render_frame(t, level)
            if selected:
                self.frame_rendered.emit(frame)
            if streaming:
                self._stream_if_needed(dev, frame, t)
        self._emit_status()
