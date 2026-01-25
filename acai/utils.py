import cv2
import numpy as np
import json
import os
import shutil
from collections import deque
from pythonosc import udp_client
from pythonosc.dispatcher import Dispatcher
from pythonosc.osc_server import BlockingOSCUDPServer
import time

# OSC Configuration for Ableton Live
LIVE_IP = "127.0.0.1"
LIVE_IN_PORT = 11000
PY_LISTEN_PORT = 11001

# Detection settings
SIMILARITY_THRESHOLD = 0.70  # How similar expression must be to trigger (0-1)
DETECTION_COOLDOWN = 1.0     # Seconds between scene triggers
SMOOTHING_FRAMES = 5         # Number of frames to average for stability
FACE_SIZE = 128              # Normalized face size for comparison
THUMBNAIL_SIZE = (80, 80)    # Size of expression thumbnails in the bank

# File to save/load registered expressions
EXPRESSIONS_FILE = "registered_expressions.json"
THUMBNAILS_DIR = "expression_thumbnails"

