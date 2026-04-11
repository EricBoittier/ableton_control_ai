"""
Load a drum-machine style beat from JSON and write it to a specific MIDI track / slot in Ableton Live.

Uses AbletonOSC: ``/live/clip_slot/create_clip``, ``/live/clip/add/notes``, and optionally ``/live/clip_slot/fire``. Target track must be a **MIDI** track (e.g. Drum Rack).

Example::

    python scripts/send_beat_json.py beats/four_on_the_floor.json --track 0 --slot 0
    python scripts/send_beat_json.py beats/boom_bap_shuffle.json -t 2 -s 1 --no-fire

See ``acai.music`` for the JSON schema and ``beats/*.json`` for examples.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pythonosc import udp_client

_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from acai.music import load_beat_json, send_beat_to_clip
from acai.utils import LIVE_IP, LIVE_IN_PORT


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Send a JSON beat to an Ableton MIDI track clip slot (drum machine style).",
    )
    parser.add_argument(
        "beat_file",
        type=Path,
        help="Path to beat JSON (see beats/ for examples)",
    )
    parser.add_argument(
        "-t",
        "--track",
        type=int,
        required=True,
        help="Session MIDI track index (0-based)",
    )
    parser.add_argument(
        "-s",
        "--slot",
        type=int,
        required=True,
        help="Clip slot / scene row index (0-based); must be empty",
    )
    parser.add_argument(
        "--host",
        default=LIVE_IP,
        help=f"AbletonOSC host (default {LIVE_IP})",
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=LIVE_IN_PORT,
        help=f"AbletonOSC input port (default {LIVE_IN_PORT})",
    )
    parser.add_argument(
        "--no-fire",
        action="store_true",
        help="Do not launch the clip after writing notes",
    )
    args = parser.parse_args()

    beat = load_beat_json(args.beat_file.resolve())
    name = beat.get("name", args.beat_file.stem)
    client = udp_client.SimpleUDPClient(args.host, args.port)
    length = send_beat_to_clip(
        client,
        args.track,
        args.slot,
        beat,
        fire=not args.no_fire,
    )
    print(
        f"Wrote '{name}' -> track {args.track}, slot {args.slot} "
        f"({len(beat['notes'])} notes, {length:.2f} beats)"
    )


if __name__ == "__main__":
    main()
