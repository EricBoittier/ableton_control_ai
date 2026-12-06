"""
Command line interface for the acai package.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional


def template_main(argv: list[str]) -> int:
    """`acai template list` / `acai template build NAME [--force]`."""
    from acai import templates
    from acai.ableton.live import Live, LiveTimeout

    parser = argparse.ArgumentParser(prog="acai template",
                                     description="Build Live set templates from templates/*.yaml.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list available template specs")
    b = sub.add_parser("build", help="build a template into the open Live set")
    b.add_argument("name", help="template name (see `list`) or path to a .yaml file")
    b.add_argument("--force", action="store_true",
                   help="build even if the open set has clips (they are deleted)")
    args = parser.parse_args(argv)

    if args.cmd == "list":
        for name in templates.list_templates():
            print(f"{name:16} {templates.load_template(name).get('name', '')}")
        return 0

    spec = templates.load_template(args.name)
    try:
        with Live() as live:
            report = templates.build(live, spec, force=args.force)
    except LiveTimeout as e:
        print(f"{e}. Is Live open with AbletonOSC selected as a control surface?")
        return 1
    except RuntimeError as e:
        print(e)
        return 1
    print(f"Built '{spec.get('name', args.name)}' with {len(spec['tracks'])} tracks.")
    for w in report.warnings:
        print(f"  warning: {w}")
    if report.manual:
        print("Now in Live:")
        for step in report.manual:
            print(f"  - {step}")
        print("  - File > Save Live Set As Template (or Settings > File > Save Current Set as Default)")
    return 0


def main(args: Optional[argparse.Namespace] = None) -> None:
    if args is None and len(sys.argv) > 1 and sys.argv[1] == "template":
        sys.exit(template_main(sys.argv[2:]))
    # Imported here so `acai template` works without camera/audio packages loaded.
    from acai.visual.audio_ar_controller import AudioARController
    from acai.visual.controller import FaceSceneController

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
