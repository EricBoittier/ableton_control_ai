"""
Create a MIDI track (optional), an empty MIDI clip in a session slot, add notes,
and optionally launch the clip — all via AbletonOSC.

Demonstrates:
  (2) /live/clip_slot/create_clip and /live/clip/add/notes
  (3) /live/song/create_midi_track

Requires Ableton Live with AbletonOSC enabled. Uses the same host/ports as
``acai.utils`` (defaults: Live on 127.0.0.1:11000, replies to 127.0.0.1:11001).

The target clip slot must be empty, or ``create_clip`` will fail in Live.

Usage::

    python scripts/midi_clip_notes_example.py
    python scripts/midi_clip_notes_example.py --create-track --slot 0
    python scripts/midi_clip_notes_example.py --track 2 --slot 3 --no-fire
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from pythonosc import udp_client
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer

# Repo root on sys.path so this script runs with ``uv run python scripts/...`` even when
# editable installs are ineffective (e.g. macOS UF_HIDDEN on *.pth in .venv/site-packages).
_ROOT = str(Path(__file__).resolve().parents[1])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from acai.utils import LIVE_IP, LIVE_IN_PORT, PY_LISTEN_PORT


def _query_num_tracks(
    client: udp_client.SimpleUDPClient,
    server: BlockingOSCUDPServer,
    buf: list[int],
) -> int:
    """Ask Live for session track count (user tracks only; matches ``len(song.tracks)``)."""
    buf.clear()
    client.send_message("/live/song/get/num_tracks", [])
    server.handle_request()
    if not buf:
        raise RuntimeError("No reply for /live/song/get/num_tracks — is AbletonOSC running?")
    return buf[0]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="AbletonOSC example: new MIDI track, MIDI clip, and notes.",
        epilog="Without --create-track, --track must refer to a MIDI track (not audio).",
    )
    parser.add_argument(
        "--listen-port",
        type=int,
        default=PY_LISTEN_PORT,
        help=f"Local UDP port for OSC replies (default {PY_LISTEN_PORT}, must match AbletonOSC)",
    )
    parser.add_argument(
        "--track",
        type=int,
        default=0,
        help="Session track index (0-based). Ignored when --create-track is set.",
    )
    parser.add_argument(
        "--slot",
        type=int,
        default=0,
        help="Clip slot / scene row index (0-based)",
    )
    parser.add_argument(
        "--clip-length",
        type=float,
        default=16.0,
        help="New clip length in beats",
    )
    parser.add_argument(
        "--create-track",
        action="store_true",
        help="Append a MIDI track (index -1) and target that new track",
    )
    parser.add_argument(
        "--no-fire",
        action="store_true",
        help="Do not launch the clip after adding notes",
    )
    args = parser.parse_args()

    num_tracks_buf: list[int] = []

    def on_num_tracks(_addr, *args_osc):
        if args_osc:
            num_tracks_buf.append(int(args_osc[0]))

    dispatcher = Dispatcher()
    dispatcher.map("/live/song/get/num_tracks", on_num_tracks)
    server = BlockingOSCUDPServer(("0.0.0.0", args.listen_port), dispatcher)
    server.socket.settimeout(5.0)
    client = udp_client.SimpleUDPClient(LIVE_IP, LIVE_IN_PORT)

    track_index = args.track
    if args.create_track:
        n_before = _query_num_tracks(client, server, num_tracks_buf)
        client.send_message("/live/song/create_midi_track", [-1])
        time.sleep(0.25)
        n_after = _query_num_tracks(client, server, num_tracks_buf)
        if n_after <= n_before:
            raise RuntimeError(
                "Track count did not increase after create_midi_track; check Live / AbletonOSC."
            )
        track_index = n_after - 1
        print(f"Created MIDI track at index {track_index} (num_tracks was {n_before} -> {n_after})")
    else:
        print(f"Using existing track index {track_index}")

    print(
        f"Creating {args.clip_length}-beat MIDI clip at track {track_index}, slot {args.slot}..."
    )
    client.send_message(
        "/live/clip_slot/create_clip",
        [track_index, args.slot, float(args.clip_length)],
    )
    time.sleep(0.1)

    # /live/clip/add/notes: track_id, clip_id, then groups of
    # pitch, start_time (beats), duration (beats), velocity, mute
    notes_flat = [
        # C major arpeggio, eighth notes
        60,
        0.0,
        0.45,
        100,
        0,
        64,
        0.5,
        0.45,
        100,
        0,
        67,
        1.0,
        0.45,
        100,
        0,
        72,
        1.5,
        0.45,
        110,
        0,
        67,
        2.0,
        0.45,
        100,
        0,
        64,
        2.5,
        0.45,
        100,
        0,
        60,
        3.0,
        0.45,
        100,
        0,
        72,
        3.5,
        1.2,
        90,
        0,
    ]
    client.send_message(
        "/live/clip/add/notes",
        [track_index, args.slot, *notes_flat],
    )
    print(f"Sent {len(notes_flat) // 5} MIDI notes via /live/clip/add/notes")

    if not args.no_fire:
        client.send_message("/live/clip_slot/fire", [track_index, args.slot])
        print("Fired clip with /live/clip_slot/fire")
    else:
        print("Skipping clip fire (--no-fire)")


if __name__ == "__main__":
    main()
