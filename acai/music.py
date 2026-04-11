"""
Load beat patterns from JSON and push them into Ableton Live as MIDI clips (AbletonOSC).

Each note is either an object with keys pitch, start, duration, velocity (optional, default 100),
mute (optional), or a compact list ``[pitch, start, duration, velocity]`` (optional 5th: mute).
Top-level ``clip_length_beats`` is optional; clip length is at least the end of the last note.
Times are in beats. Pitches follow GM drum mapping for typical racks (36 kick, 38 snare, 42 hat).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Mapping, Sequence, Union

NoteInput = Union[Mapping[str, Any], Sequence[float]]


def load_beat_json(path: Path | str) -> dict[str, Any]:
    """Load a beat JSON file. Returns a dict with ``notes`` and optional metadata."""
    p = Path(path)
    with p.open(encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Beat file must be a JSON object: {p}")
    if "notes" not in data:
        raise ValueError(f"Beat file missing 'notes' array: {p}")
    if not isinstance(data["notes"], list):
        raise ValueError(f"'notes' must be a list: {p}")
    return data


def _normalize_note(raw: NoteInput) -> tuple[float, float, float, float, int]:
    """Return (pitch, start, duration, velocity, mute_int)."""
    if isinstance(raw, Mapping):
        pitch = float(raw["pitch"])
        start = float(raw["start"])
        duration = float(raw["duration"])
        velocity = float(raw.get("velocity", 100))
        mute = bool(raw.get("mute", False))
    elif isinstance(raw, (list, tuple)):
        if len(raw) < 4:
            raise ValueError(f"Tuple note needs at least 4 values: {raw!r}")
        pitch, start, duration, velocity = (float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))
        mute = bool(raw[4]) if len(raw) > 4 else False
    else:
        raise TypeError(f"Invalid note entry: {raw!r}")
    mute_i = 1 if mute else 0
    return pitch, start, duration, velocity, mute_i


def notes_to_osc_flat(notes: Sequence[NoteInput]) -> list[float | int]:
    """Build the tail of ``/live/clip/add/notes`` (groups of pitch, start, duration, velocity, mute)."""
    flat: list[float | int] = []
    for raw in notes:
        p, s, d, v, m = _normalize_note(raw)
        flat.extend([int(p), s, d, int(v), m])
    return flat


def clip_length_for_beat(beat: Mapping[str, Any], notes: Sequence[NoteInput]) -> float:
    """Effective clip length in beats from ``clip_length_beats`` and note extents."""
    declared = beat.get("clip_length_beats")
    end = 0.0
    for raw in notes:
        _, s, d, _, _ = _normalize_note(raw)
        end = max(end, s + d)
    if declared is not None:
        return max(float(declared), end + 0.01)
    return max(4.0, end + 0.01)


def send_beat_to_clip(
    client: Any,
    track_index: int,
    slot_index: int,
    beat: Mapping[str, Any],
    *,
    fire: bool = True,
    pause: float = 0.08,
) -> float:
    """
    Create an empty MIDI clip, add notes from ``beat``, optionally fire the slot.

    ``client`` must be a ``pythonosc`` ``SimpleUDPClient`` (or compatible ``send_message``).

    Returns the clip length in beats used for ``create_clip``.
    """
    notes = beat["notes"]
    length = clip_length_for_beat(beat, notes)
    flat = notes_to_osc_flat(notes)

    client.send_message(
        "/live/clip_slot/create_clip",
        [int(track_index), int(slot_index), float(length)],
    )
    time.sleep(pause)
    client.send_message(
        "/live/clip/add/notes",
        [int(track_index), int(slot_index), *flat],
    )
    if fire:
        time.sleep(pause)
        client.send_message("/live/clip_slot/fire", [int(track_index), int(slot_index)])
    return length
