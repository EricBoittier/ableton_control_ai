"""
Command line interface for the acai package.
"""

import argparse

from acai.visual.controller import FaceSceneController


def main(args):
    print(f"Running in {args.mode} mode")
    controller = FaceSceneController()
    controller.run()

def parse_args():
    parser = argparse.ArgumentParser(description="Control Ableton Live using AI and computer vision.")
    parser.add_argument("--mode", choices=["detect", "fire"], default="detect", help="Mode of operation: detect or fire")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    main(args)