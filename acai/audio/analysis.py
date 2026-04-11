"""BPM, key, meter heuristic, and monophonic pitch from a mono PCM window."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

# Krumhansl–Schmuckler key profiles (C as reference); used for chroma correlation.
_KS_MAJOR = np.array(
    [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    dtype=np.float64,
)
_KS_MINOR = np.array(
    [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
    dtype=np.float64,
)
_PITCH_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _normalize_profile(p: np.ndarray) -> np.ndarray:
    p = p - np.mean(p)
    n = np.linalg.norm(p)
    if n < 1e-12:
        return p
    return p / n


@dataclass
class AnalysisResult:
    bpm: Optional[float]
    bpm_confidence: float
    key_name: Optional[str]
    key_mode: Optional[str]  # "major" or "minor"
    key_confidence: float
    time_sig_numerator: int
    time_sig_denominator: int
    time_sig_confidence: float
    time_sig_hint: str
    tuner_hz: Optional[float]
    tuner_note: Optional[str]
    tuner_cents: Optional[float]
    tuner_active: bool
    rms: float


def _estimate_key(chroma_mean: np.ndarray) -> Tuple[Optional[str], Optional[str], float]:
    """Return (key_name, mode, confidence in [0,1])."""
    if chroma_mean.size != 12:
        return None, None, 0.0
    c = chroma_mean.astype(np.float64)
    s = np.sum(c)
    if s < 1e-12:
        return None, None, 0.0
    c = c / s
    c = c - np.mean(c)
    nc = np.linalg.norm(c)
    if nc < 1e-12:
        return None, None, 0.0
    c = c / nc

    maj_n = _normalize_profile(_KS_MAJOR)
    min_n = _normalize_profile(_KS_MINOR)

    best_corr = -1.0
    best_key = 0
    best_mode = "major"
    for shift in range(12):
        maj_rot = np.roll(maj_n, shift)
        min_rot = np.roll(min_n, shift)
        cm = float(np.dot(c, maj_rot))
        cn = float(np.dot(c, min_rot))
        if cm > best_corr:
            best_corr = cm
            best_key = shift
            best_mode = "major"
        if cn > best_corr:
            best_corr = cn
            best_key = shift
            best_mode = "minor"

    # Map correlation [-1,1] to rough confidence
    conf = float(np.clip((best_corr + 1.0) / 2.0, 0.0, 1.0))
    name = _PITCH_NAMES[best_key]
    return name, best_mode, conf


def _estimate_meter(
    onset_env: np.ndarray,
    beat_frames: np.ndarray,
    hop_length: int,
) -> Tuple[int, int, float, str]:
    """Best-effort 3/4 vs 4/4 style hint from beat-synchronous onsets."""
    if beat_frames.size < 8:
        return 4, 4, 0.25, "need more beats"

    # onset_env frames align with beat_frames from beat_track
    idx = beat_frames[beat_frames < len(onset_env)]
    if idx.size < 8:
        return 4, 4, 0.25, "short onset grid"

    a = onset_env[idx].astype(np.float64)
    a = a - np.mean(a)
    std = float(np.std(a))
    if std < 1e-9:
        return 4, 4, 0.2, "weak onset contrast"

    a = a / std
    n = a.size
    if n < 12:
        return 4, 4, 0.3, "ok"

    def lag_corr(lag: int) -> float:
        if n <= lag:
            return 0.0
        x = a[lag:]
        y = a[:-lag]
        return float(np.dot(x, y) / max(len(x), 1))

    r3 = lag_corr(3)
    r4 = lag_corr(4)
    # Prefer 4/4 unless triple meter clearly stronger
    if r3 > r4 + 0.08:
        conf = float(np.clip(0.35 + 0.5 * (r3 - r4), 0.0, 0.85))
        return 3, 4, conf, "onset periodicity"
    conf = float(np.clip(0.35 + 0.5 * max(r4, 0.0), 0.0, 0.9))
    return 4, 4, conf, "onset periodicity"


def _hz_to_note_cents(hz: float) -> Tuple[str, float]:
    """Return note name like 'A4' and cents deviation from tempered pitch."""
    if hz <= 0:
        return "—", 0.0
    midi = 12.0 * np.log2(hz / 440.0) + 69.0
    note_idx = int(np.round(midi)) % 12
    octave = int(np.floor(np.round(midi) / 12.0)) - 1
    name = f"{_PITCH_NAMES[note_idx]}{octave}"
    cents = float((midi - np.round(midi)) * 100.0)
    return name, cents


def _tuner_from_tail(y_tail: np.ndarray, sr: int) -> Tuple[Optional[float], Optional[str], Optional[float], bool]:
    if y_tail.size < 256:
        return None, None, None, False
    rms = float(np.sqrt(np.mean(np.square(y_tail.astype(np.float64)))))
    if rms < 0.012:
        return None, None, None, False

    import librosa

    f0 = librosa.yin(
        y_tail.astype(np.float32),
        fmin=librosa.note_to_hz("E2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sr,
        frame_length=2048,
    )
    voiced = f0[np.isfinite(f0) & (f0 > 0)]
    if voiced.size < 2:
        return None, None, None, False
    hz = float(np.median(voiced))
    if hz <= 0 or not np.isfinite(hz):
        return None, None, None, False
    note, cents = _hz_to_note_cents(hz)
    return hz, note, cents, True


def analyze_window(y: np.ndarray, sr: int, hop_length: int = 512) -> AnalysisResult:
    """
    Analyze a mono float32/float64 PCM window ``y`` at sample rate ``sr``.

    Expect ~2–6 s of audio for stable BPM/key; shorter windows return low confidence.
    """
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    rms = float(np.sqrt(np.mean(np.square(y.astype(np.float64)))) if y.size else 0.0)

    min_len = int(0.75 * sr)
    if y.size < min_len:
        return AnalysisResult(
            bpm=None,
            bpm_confidence=0.0,
            key_name=None,
            key_mode=None,
            key_confidence=0.0,
            time_sig_numerator=4,
            time_sig_denominator=4,
            time_sig_confidence=0.0,
            time_sig_hint="buffering",
            tuner_hz=None,
            tuner_note=None,
            tuner_cents=None,
            tuner_active=False,
            rms=rms,
        )

    import librosa

    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop_length)
    tempo, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_env,
        sr=sr,
        hop_length=hop_length,
        tightness=110,
    )

    bpm_val: Optional[float]
    if tempo is None or (isinstance(tempo, np.ndarray) and tempo.size == 0):
        bpm_val = None
    else:
        t = np.asarray(tempo, dtype=np.float64).ravel()
        t = t[np.isfinite(t) & (t > 0)]
        bpm_val = float(np.median(t)) if t.size else None

    bpm_conf = 0.0
    if beat_frames.size >= 4 and bpm_val is not None:
        bt = librosa.frames_to_time(beat_frames, sr=sr, hop_length=hop_length)
        ibi = np.diff(bt)
        ibi = ibi[np.isfinite(ibi) & (ibi > 0)]
        if ibi.size >= 2:
            cv = float(np.std(ibi) / (np.mean(ibi) + 1e-9))
            bpm_conf = float(np.clip(1.0 - min(cv * 2.0, 1.0), 0.0, 1.0))
    elif bpm_val is not None:
        bpm_conf = 0.35

    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop_length)
    chroma_mean = np.mean(chroma, axis=1)
    key_name, key_mode, key_conf = _estimate_key(chroma_mean)

    ts_num, ts_den, ts_conf, ts_hint = _estimate_meter(onset_env, beat_frames, hop_length)

    tail_n = max(int(0.15 * sr), 2048)
    y_tail = y[-tail_n:]
    thz, tnote, tcents, tactive = _tuner_from_tail(y_tail, sr)

    return AnalysisResult(
        bpm=bpm_val,
        bpm_confidence=bpm_conf,
        key_name=key_name,
        key_mode=key_mode,
        key_confidence=key_conf,
        time_sig_numerator=ts_num,
        time_sig_denominator=ts_den,
        time_sig_confidence=ts_conf,
        time_sig_hint=ts_hint,
        tuner_hz=thz,
        tuner_note=tnote,
        tuner_cents=tcents,
        tuner_active=tactive,
        rms=rms,
    )
