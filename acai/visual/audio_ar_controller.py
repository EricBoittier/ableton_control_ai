"""OpenCV listening HUD: webcam + AR-style waveform, BPM/key/meter/tuner."""

from __future__ import annotations

import threading
import time
from typing import List, Optional

import cv2
import numpy as np

from acai.ableton.controller import AbletonController
from acai.audio.analysis import AnalysisResult, analyze_window
from acai.audio.capture import AudioInputStream, list_input_devices

# Waveform canvas and perspective destination (fractions of frame size)
_WARP_SRC = np.array(
    [[0, 0], [799, 0], [799, 199], [0, 199]],
    dtype=np.float32,
)


class AudioARController:
    """Webcam + audio analysis HUD (same overlay style as FaceSceneController)."""

    def __init__(
        self,
        *,
        device: Optional[int] = None,
        analysis_interval_s: float = 0.45,
        camera_index: int = 0,
    ):
        self.ableton = AbletonController()
        self._requested_device = device
        self.analysis_interval_s = float(analysis_interval_s)
        self.camera_index = int(camera_index)

        self._audio: Optional[AudioInputStream] = None
        self._input_devices: List[int] = []
        self._device_cycle_idx = 0

        self._last_analysis_time = 0.0
        self._analysis_thread: Optional[threading.Thread] = None
        self._analysis_lock = threading.Lock()
        self._analysis_running = False

        self._raw_result: Optional[AnalysisResult] = None
        self._result_lock = threading.Lock()
        self._ema_bpm: Optional[float] = None

    def _refresh_input_device_list(self) -> None:
        try:
            infos = list_input_devices()
            self._input_devices = [d.index for d in infos]
        except Exception:
            self._input_devices = []

    def _current_sounddevice_id(self) -> Optional[int]:
        if self._requested_device is not None:
            return int(self._requested_device)
        if not self._input_devices:
            return None
        idx = self._device_cycle_idx % len(self._input_devices)
        return int(self._input_devices[idx])

    def _start_analysis_async(self, y: np.ndarray, sr: int) -> None:
        with self._analysis_lock:
            if self._analysis_running:
                return
            self._analysis_running = True

        y_copy = y.copy()

        def run() -> None:
            try:
                res = analyze_window(y_copy, sr)
                with self._result_lock:
                    self._raw_result = res
            finally:
                with self._analysis_lock:
                    self._analysis_running = False

        t = threading.Thread(target=run, daemon=True)
        self._analysis_thread = t
        t.start()

    def _merge_display_snapshot(self) -> AnalysisResult:
        with self._result_lock:
            raw = self._raw_result
        if raw is None:
            return AnalysisResult(
                bpm=None,
                bpm_confidence=0.0,
                key_name=None,
                key_mode=None,
                key_confidence=0.0,
                time_sig_numerator=4,
                time_sig_denominator=4,
                time_sig_confidence=0.0,
                time_sig_hint="—",
                tuner_hz=None,
                tuner_note=None,
                tuner_cents=None,
                tuner_active=False,
                rms=0.0,
            )

        bpm_disp = raw.bpm
        if raw.bpm is not None:
            if self._ema_bpm is None:
                self._ema_bpm = float(raw.bpm)
            else:
                self._ema_bpm = 0.22 * float(raw.bpm) + 0.78 * float(self._ema_bpm)
            bpm_disp = float(self._ema_bpm)

        return AnalysisResult(
            bpm=bpm_disp,
            bpm_confidence=raw.bpm_confidence,
            key_name=raw.key_name,
            key_mode=raw.key_mode,
            key_confidence=raw.key_confidence,
            time_sig_numerator=raw.time_sig_numerator,
            time_sig_denominator=raw.time_sig_denominator,
            time_sig_confidence=raw.time_sig_confidence,
            time_sig_hint=raw.time_sig_hint,
            tuner_hz=raw.tuner_hz,
            tuner_note=raw.tuner_note,
            tuner_cents=raw.tuner_cents,
            tuner_active=raw.tuner_active,
            rms=raw.rms,
        )

    def _draw_status_bar(self, frame: np.ndarray, device_label: str) -> None:
        h, w = frame.shape[:2]
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 60), (40, 40, 40), -1)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)

        title = "LISTENING HUD  (AR waveform)"
        cv2.putText(
            frame,
            title,
            (10, 26),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (0, 200, 255),
            2,
        )

        mic = f"Audio in: {device_label}"
        cv2.putText(
            frame,
            mic,
            (10, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (220, 220, 220),
            1,
        )

        abl = "Ableton: CONNECTED" if self.ableton.connected else "Ableton: DEMO MODE"
        abl_color = (0, 255, 0) if self.ableton.connected else (100, 100, 255)
        cv2.putText(
            frame,
            abl,
            (w - 260, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            abl_color,
            1,
        )

        listen = "MIC HOT — listening"
        cv2.putText(
            frame,
            listen,
            (w - 260, 50),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            (180, 180, 255),
            1,
        )

    def _draw_analysis_panel(self, frame: np.ndarray, snap: AnalysisResult) -> None:
        panel_w, panel_h = 340, 200
        x0, y0 = 10, 70
        overlay = frame.copy()
        cv2.rectangle(
            overlay,
            (x0 - 6, y0 - 6),
            (x0 + panel_w, y0 + panel_h),
            (30, 30, 30),
            -1,
        )
        cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

        y = y0 + 22
        lh = 26

        def line(text: str, color=(255, 255, 255)) -> None:
            nonlocal y
            cv2.putText(
                frame,
                text,
                (x0, y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                color,
                1,
            )
            y += lh

        if snap.bpm is not None:
            line(
                f"BPM: {snap.bpm:.1f}  (conf {snap.bpm_confidence:.0%})",
                (200, 255, 200),
            )
        else:
            line("BPM: —", (160, 160, 160))

        key_txt = "Key: —"
        if snap.key_name and snap.key_mode:
            key_txt = f"Key: {snap.key_name} {snap.key_mode}  ({snap.key_confidence:.0%})"
        line(key_txt)

        ts_txt = (
            f"Time sig: {snap.time_sig_numerator}/{snap.time_sig_denominator}  "
            f"({snap.time_sig_confidence:.0%})  [{snap.time_sig_hint}]"
        )
        line(ts_txt, (210, 210, 210))

        if snap.tuner_active and snap.tuner_note is not None and snap.tuner_hz is not None:
            cents = snap.tuner_cents or 0.0
            line(
                f"Tuner: {snap.tuner_note}  {snap.tuner_hz:.1f} Hz  ({cents:+.0f} ct)",
                (0, 255, 140),
            )
        else:
            line("Tuner: — (play a clear single note)", (140, 140, 140))

        line(f"RMS: {snap.rms:.4f}", (180, 180, 180))

    def _draw_help(self, frame: np.ndarray) -> None:
        y = frame.shape[0] - 56
        cv2.putText(
            frame,
            "m: cycle input device | t: push BPM to Live (when connected) | q: quit",
            (10, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (200, 200, 200),
            1,
        )
        cv2.putText(
            frame,
            "Meter/key are best-effort on mixed audio; tuner works best monophonic.",
            (10, y + 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (170, 170, 170),
            1,
        )

    def _draw_ar_waveform(self, frame: np.ndarray, wave: np.ndarray) -> None:
        if wave.size < 64:
            return
        h, w = frame.shape[:2]
        ch, cw = 200, 800
        canvas = np.zeros((ch, cw, 3), dtype=np.uint8)
        canvas[:] = (28, 28, 38)

        # Use most recent samples; downsample to cw points
        max_samples = min(int(wave.size), int(cw * 8))
        chunk = wave[-max_samples:]
        if chunk.size < 2:
            return
        # Peak normalize for display
        peak = float(np.max(np.abs(chunk)) + 1e-9)
        x_coords = np.linspace(0, cw - 1, num=cw, dtype=np.float32)
        idx = (np.linspace(0, chunk.size - 1, num=cw)).astype(np.int32)
        samp = chunk[idx].astype(np.float32) / peak
        cy = ch // 2
        amp = (ch // 2 - 8) * 0.92
        ys = (cy - samp * amp).astype(np.int32)
        ys = np.clip(ys, 2, ch - 3)

        pts = np.stack([x_coords, ys.astype(np.float32)], axis=1).astype(np.int32)
        cv2.polylines(canvas, [pts], False, (140, 210, 255), 2, lineType=cv2.LINE_AA)

        # Fill under curve
        poly = np.vstack([pts, [[cw - 1, ch - 2], [0, ch - 2]]])
        cv2.fillPoly(canvas, [poly], (55, 65, 95))

        dst = np.array(
            [
                [w * 0.12, h * 0.58],
                [w * 0.88, h * 0.58],
                [w * 0.96, h * 0.93],
                [w * 0.04, h * 0.93],
            ],
            dtype=np.float32,
        )
        M = cv2.getPerspectiveTransform(_WARP_SRC, dst)
        warped = cv2.warpPerspective(
            canvas,
            M,
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0),
        )
        mask = cv2.warpPerspective(
            np.ones((ch, cw), dtype=np.uint8) * 255,
            M,
            (w, h),
            flags=cv2.INTER_LINEAR,
        )
        alpha = (mask.astype(np.float32) / 255.0 * 0.52)[:, :, np.newaxis]
        f = frame.astype(np.float32)
        g = warped.astype(np.float32)
        blended = f * (1.0 - alpha) + g * alpha
        frame[:] = blended.astype(np.uint8)

    def run(self) -> None:
        print("\n" + "=" * 60)
        print("  AUDIO LISTENING HUD (AR waveform)")
        print("=" * 60)
        print("\nInitializing...")

        self.ableton.connect()
        self._refresh_input_device_list()

        sd_id = self._current_sounddevice_id()
        try:
            self._audio = AudioInputStream(device=sd_id)
            self._audio.start()
        except Exception as e:
            print(f"ERROR: Could not start audio input: {e}")
            return

        cap = cv2.VideoCapture(self.camera_index)
        if not cap.isOpened():
            print("ERROR: Could not open webcam")
            if self._audio:
                self._audio.stop()
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)

        dev_label = "default"
        if sd_id is not None:
            dev_label = f"#{sd_id}"
        print("\nAudio + webcam ready")
        print("  m: cycle device | t: push BPM | q: quit\n")

        window = "Audio Listening HUD"

        try:
            while True:
                ret, frame = cap.read()
                if not ret:
                    print("Failed to grab frame")
                    break

                frame = cv2.flip(frame, 1)

                if self._audio is not None:
                    y = self._audio.ring.read_ordered_copy()
                    now = time.monotonic()
                    if (
                        now - self._last_analysis_time >= self.analysis_interval_s
                        and y.size >= int(0.75 * self._audio.samplerate)
                    ):
                        self._last_analysis_time = now
                        self._start_analysis_async(y, self._audio.samplerate)

                    self._draw_ar_waveform(frame, y)

                snap = self._merge_display_snapshot()
                self._draw_status_bar(frame, dev_label)
                self._draw_analysis_panel(frame, snap)
                self._draw_help(frame)

                cv2.imshow(window, frame)
                key = cv2.waitKey(1) & 0xFF

                if key == ord("q"):
                    break
                if key == ord("m"):
                    if self._requested_device is None and self._input_devices:
                        self._device_cycle_idx = (self._device_cycle_idx + 1) % len(
                            self._input_devices
                        )
                        sd_id = self._current_sounddevice_id()
                        if self._audio is not None:
                            try:
                                self._audio.restart(device=sd_id)
                                dev_label = "default" if sd_id is None else f"#{sd_id}"
                                print(f"Switched audio device -> {dev_label}")
                            except Exception as ex:
                                print(f"Device switch failed: {ex}")
                if key == ord("t"):
                    if self.ableton.connected and snap.bpm is not None:
                        tempo = int(round(float(snap.bpm)))
                        self.ableton.set_tempo(tempo)
                        print(f"Set Live tempo to {tempo} BPM")
                    elif not self.ableton.connected:
                        print("Ableton not connected — cannot set tempo")
                    else:
                        print("No BPM estimate yet")

        finally:
            cap.release()
            if self._audio is not None:
                self._audio.stop()
            cv2.destroyAllWindows()
            print("\nGoodbye!")
