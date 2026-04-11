"""
Command line interface for the acai package.
"""

from __future__ import annotations

import argparse
from typing import Optional

from acai.visual.audio_ar_controller import AudioARController
from acai.visual.controller import FaceSceneController


def main(args: Optional[argparse.Namespace] = None) -> None:
    if args is None:
        args = parse_args()
    if args.mode in ("detect", "fire"):
        args.mode = "face"
    if args.mode == "face":
        print("Running face scene controller")
        controller = FaceSceneController()
        controller.run()
    else:
        print("Running audio listening HUD")
        controller = AudioARController(
            device=args.device,
            analysis_interval_s=args.analysis_interval,
            camera_index=args.camera,
        )
        controller.run()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Control Ableton Live using OSC, computer vision, and audio analysis."
    )
    parser.add_argument(
        "--mode",
        choices=["face", "audio", "detect", "fire"],
        default="face",
        help="face/detect/fire: expression scene controller; audio: listening HUD with AR waveform",
    )
    parser.add_argument(
        "--device",
        type=int,
        default=None,
        help="sounddevice input device index (default: system default; use m in HUD to cycle)",
    )
    parser.add_argument(
        "--analysis-interval",
        type=float,
        default=0.45,
        help="Seconds between heavy BPM/key/meter analyses (default: 0.45)",
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=0,
        help="OpenCV camera index for the audio HUD (default: 0)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main(parse_args())
