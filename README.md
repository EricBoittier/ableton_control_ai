# ableton_control_ai

Control Ableton Live using AI and computer vision - including facial expression recognition to trigger scenes.

**Package documentation:** [docs/README.md](docs/README.md) (installation, configuration, CLI, Python API, OSC, troubleshooting).

## Features

- **OSC Control**: Send commands to Ableton Live via OSC protocol
- **Facial Expression Scene Controller**: Register facial expressions to trigger different scenes in Ableton
- **Audio Listening HUD** (`acai --mode audio`): BPM, key, meter hint, tuner, and an AR-style waveform overlay on the webcam feed

## Requirements

- Python 3.8+
- Ableton Live with [AbletonOSC](https://github.com/ideoforms/AbletonOSC) installed
- Webcam for facial expression detection and the audio HUD
- Optional: `sounddevice` and `librosa` for `--mode audio` (see `requirements.txt`)

## Installation

```bash
pip install -r requirements.txt
pip install -e .   # installs the `acai` package and console script
```

With **uv**, use `uv pip install -e .` (or `uv sync` if you use uv’s project workflow). On **macOS**, if `import acai` still fails after an editable install, the `.pth` in `.venv` may be marked hidden—see [docs/README.md](docs/README.md#macos-editable-install-and-import-acai).

## Usage

### Face Scene Controller (recommended)

Control Ableton scenes using your facial expressions:

```bash
acai
```

Or run the package module:

```bash
python -m acai.cli
```

**Controls:**
- **1-9**: Register your current facial expression for scene 0-8
- **d**: Toggle detection mode (starts recognizing expressions and firing scenes)
- **c**: Clear all registered expressions
- **q**: Quit

**How to use:**
1. Make sure Ableton Live is running with AbletonOSC
2. Run the face scene controller
3. Make a distinct facial expression (smile, frown, raised eyebrows, etc.)
4. Press a number key (1-9) to register that expression for the corresponding scene
5. Repeat for other expressions/scenes
6. Press 'd' to enter detection mode
7. Make your registered expressions to trigger the corresponding scenes!

**Tips:**
- Use distinct, exaggerated expressions for better recognition
- Register expressions in consistent lighting
- Adjust `SIMILARITY_THRESHOLD` and other tunables in `acai/utils.py` (see [docs/README.md](docs/README.md))
- Expressions are saved to `registered_expressions.json` (working directory) and persist between sessions

### Audio Listening HUD

Analyze incoming audio from the microphone (BPM, key, best-effort time signature, monophonic tuner) with a perspective-warped live waveform on the camera image:

```bash
acai --mode audio
```

See [docs/README.md](docs/README.md) for flags (`--device`, `--camera`, `--analysis-interval`), on-screen controls, and analyzer limitations.

### Set templates

Build a Live set layout (tracks, colours, input/output routing, monitoring,
scenes, tempo, Link) from a YAML spec in `templates/`:

```bash
acai template list
acai template build gig      # into a new, empty set (File > New)
```

Specs: `gig`, `studio`, `av` (Max for Live / Jitter), `band`, `electronic-dj`.
AbletonOSC cannot load devices or rename return tracks, so the build prints
the remaining manual steps. Finish them, then File > Save Live Set As Template.
Routing names match by substring (`LKMK3 MIDI`, `Ext. In`); anything Live
doesn't offer is printed as a warning. Edit the wiring comments at the top of
each spec to match your interface.

### Basic Scene Firing

Fire scenes programmatically:

```bash
python scripts/fire_scenes_example.py
```

## Configuration

Edit **`acai/utils.py`** (single source of truth for the packaged app):

```python
LIVE_IP = "127.0.0.1"      # Ableton Live IP address
LIVE_IN_PORT = 11000       # AbletonOSC input port
PY_LISTEN_PORT = 11001     # Python listening port

# Face controller specific (defaults may differ; check the file)
SIMILARITY_THRESHOLD = 0.70  # Expression match threshold (0-1)
DETECTION_COOLDOWN = 1.0     # Seconds between scene triggers
```

## Architecture

The face scene controller uses:
- **OpenCV Haar Cascade**: Fast frontal face detection
- **Normalized Face Features**: Face regions are extracted, resized, and histogram-equalized
- **Cross-Correlation Comparison**: Compares face images using normalized cross-correlation
- **Temporal Smoothing**: Averages features over multiple frames for stability
