"""Build Live set templates from YAML specs over AbletonOSC.

A spec lays out tracks (name, type, colour, input/output routing, monitoring,
arm), return tracks, scenes (name, optional tempo and time signature) and
song settings. AbletonOSC cannot load devices or rename return tracks, so a
spec's ``manual`` list is printed after the build: do those steps in Live,
then File > Save Live Set As Template.

Routing names are matched against what Live offers: an exact match first,
then a case-insensitive substring ("LKMK3 MIDI" finds the Launchkey's MIDI
port). Anything that cannot be matched is reported, not fatal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from acai.ableton.live import Live

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"

# Live's launch quantization enum (Song.clip_trigger_quantization).
QUANTIZATION = [
    "none", "8 bars", "4 bars", "2 bars", "1 bar",
    "1/2", "1/2t", "1/4", "1/4t", "1/8", "1/8t", "1/16", "1/16t", "1/32",
]
MONITORING = {"in": 0, "auto": 1, "off": 2}

# Close to Live's own clip/track palette; Live snaps to the nearest colour.
COLORS = {
    "red": 0xFF3636, "orange": 0xF66C03, "yellow": 0xFFF034, "lime": 0x87FF67,
    "green": 0x3DC300, "teal": 0x00BFAF, "cyan": 0x19E9FF, "blue": 0x1065E0,
    "indigo": 0x5480E4, "purple": 0xB677C6, "magenta": 0xFF39D4, "pink": 0xFFA529,
    "grey": 0x969696, "white": 0xFFFFFF, "brown": 0x99724B,
}


@dataclass
class BuildReport:
    warnings: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)


def list_templates(directory: Path = TEMPLATES_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("*.yaml"))


def load_template(name_or_path: str, directory: Path = TEMPLATES_DIR) -> dict[str, Any]:
    p = Path(name_or_path)
    if not p.suffix:
        p = directory / f"{name_or_path}.yaml"
    with p.open(encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    validate(spec, p.name)
    return spec


def validate(spec: Any, label: str = "template") -> None:
    if not isinstance(spec, dict) or "tracks" not in spec:
        raise ValueError(f"{label}: needs a top-level 'tracks' list")
    for i, t in enumerate(spec["tracks"]):
        if "name" not in t:
            raise ValueError(f"{label}: track {i} has no name")
        if t.get("type", "audio") not in ("audio", "midi"):
            raise ValueError(f"{label}: track {t['name']!r} type must be audio or midi")
        if t.get("monitor") and t["monitor"] not in MONITORING:
            raise ValueError(f"{label}: track {t['name']!r} monitor must be in/auto/off")
        if t.get("color") and t["color"] not in COLORS:
            raise ValueError(f"{label}: track {t['name']!r} colour must be one of {sorted(COLORS)}")
    q = spec.get("song", {}).get("launch_quantization")
    if q is not None and str(q).lower() not in QUANTIZATION:
        raise ValueError(f"{label}: launch_quantization must be one of {QUANTIZATION}")


def match_option(wanted: str, options: list[str]) -> Optional[str]:
    """Exact match, else the first case-insensitive substring match."""
    if wanted in options:
        return wanted
    w = wanted.lower()
    for o in options:
        if w in o.lower():
            return o
    return None


def _scenes(spec: dict[str, Any]) -> list[dict[str, Any]]:
    scenes = spec.get("scenes", 8)
    if isinstance(scenes, int):
        return [{"name": ""} for _ in range(scenes)]
    return [s if isinstance(s, dict) else {"name": str(s)} for s in scenes]


def set_has_clips(live: Live) -> bool:
    n = live.query("/live/song/get/num_tracks")[0]
    for t in range(n):
        names = live.query("/live/track/get/clips/name", t)[1:]
        if any(x not in (None, "") for x in names):
            return True
    return False


def _route(live: Live, idx: int, direction: str, wanted: list[str], track: str,
           report: BuildReport) -> None:
    """Set input or output routing type (and channel) for track ``idx``."""
    kind, *chan = wanted
    types = live.query(f"/live/track/get/available_{direction}_routing_types", idx)[1:]
    got = match_option(kind, types)
    if got is None:
        report.warnings.append(f"{track}: no {direction} '{kind}' (Live offers: {', '.join(types)})")
        return
    live.send(f"/live/track/set/{direction}_routing_type", idx, got)
    if chan:
        live.sync()
        chans = live.query(f"/live/track/get/available_{direction}_routing_channels", idx)[1:]
        c = match_option(str(chan[0]), chans)
        if c is None:
            report.warnings.append(f"{track}: no {direction} channel '{chan[0]}' on {got} "
                                   f"(Live offers: {', '.join(chans)})")
        else:
            live.send(f"/live/track/set/{direction}_routing_channel", idx, c)


def build(live: Live, spec: dict[str, Any], *, force: bool = False) -> BuildReport:
    """Replace the open set's tracks, returns and scenes with ``spec``.

    Refuses when the set holds any clip, unless ``force``: a template is
    built into an empty set, not over work.
    """
    report = BuildReport(manual=list(spec.get("manual", [])))
    live.query("/live/test")
    if not force and set_has_clips(live):
        raise RuntimeError("The open set has clips. Open a new set (File > New) or pass --force.")

    old_tracks = live.query("/live/song/get/num_tracks")[0]
    old_scenes = live.query("/live/song/get/num_scenes")[0]

    # Add the new tracks after the old ones, then delete the old ones:
    # Live will not delete the last track of a set.
    for t in spec["tracks"]:
        kind = "midi" if t.get("type") == "midi" else "audio"
        live.send(f"/live/song/create_{kind}_track", -1)
    for s in _scenes(spec):
        live.send("/live/song/create_scene", -1)
    live.sync()
    for _ in range(old_tracks):
        live.send("/live/song/delete_track", 0)
    for _ in range(old_scenes):
        live.send("/live/song/delete_scene", 0)
    live.sync()

    # AbletonOSC can neither count nor rename return tracks, so they are
    # left as they are and listed as a manual step.
    returns = spec.get("returns", [])
    if returns:
        report.manual.insert(0, "Return tracks, in order: " + ", ".join(
            r if isinstance(r, str) else r["name"] for r in returns))

    for i, t in enumerate(spec["tracks"]):
        name = t["name"]
        live.send("/live/track/set/name", i, name)
        if t.get("color"):
            live.send("/live/track/set/color", i, COLORS[t["color"]])
        if t.get("input"):
            _route(live, i, "input", list(t["input"]), name, report)
        if t.get("output"):
            _route(live, i, "output", list(t["output"]), name, report)
        live.sync()
        if t.get("monitor"):
            live.send("/live/track/set/current_monitoring_state", i, MONITORING[t["monitor"]])
        if t.get("arm"):
            live.send("/live/track/set/arm", i, 1)

    for i, s in enumerate(_scenes(spec)):
        if s.get("name"):
            live.send("/live/scene/set/name", i, s["name"])
        if s.get("color"):
            live.send("/live/scene/set/color", i, COLORS[s["color"]])
        if s.get("tempo"):
            live.send("/live/scene/set/tempo", i, float(s["tempo"]))
            live.send("/live/scene/set/tempo_enabled", i, 1)
        if s.get("signature"):
            num, den = s["signature"]
            live.send("/live/scene/set/time_signature_numerator", i, int(num))
            live.send("/live/scene/set/time_signature_denominator", i, int(den))
            live.send("/live/scene/set/time_signature_enabled", i, 1)

    song = spec.get("song", {})
    if "tempo" in song:
        live.send("/live/song/set/tempo", float(song["tempo"]))
    if "signature" in song:
        num, den = song["signature"]
        live.send("/live/song/set/signature_numerator", int(num))
        live.send("/live/song/set/signature_denominator", int(den))
    if "launch_quantization" in song:
        live.send("/live/song/set/clip_trigger_quantization",
                  QUANTIZATION.index(str(song["launch_quantization"]).lower()))
    if "link" in song:
        live.send("/live/song/set/is_ableton_link_enabled", int(bool(song["link"])))
    if "metronome" in song:
        live.send("/live/song/set/metronome", int(bool(song["metronome"])))
    live.sync()
    return report
