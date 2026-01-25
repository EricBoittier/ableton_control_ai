# ableton_control_ai

Control Ableton Live using AI and computer vision - including facial expression recognition to trigger scenes.

## Features

- **OSC Control**: Send commands to Ableton Live via OSC protocol
- **Facial Expression Scene Controller**: Register facial expressions to trigger different scenes in Ableton

## Requirements

- Python 3.8+
- Ableton Live with [AbletonOSC](https://github.com/ideoforms/AbletonOSC) installed
- Webcam for facial expression detection

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Face Scene Controller

Control Ableton scenes using your facial expressions:

```bash
python face_scene_controller.py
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
- The similarity threshold can be adjusted in the code (`SIMILARITY_THRESHOLD`)
- Expressions are saved to `registered_expressions.json` and persist between sessions

### Basic Scene Firing

Fire scenes programmatically:

```bash
python fire_scenes_example.py
```

## Configuration

Edit the following constants in the scripts as needed:

```python
LIVE_IP = "127.0.0.1"      # Ableton Live IP address
LIVE_IN_PORT = 11000       # AbletonOSC input port
PY_LISTEN_PORT = 11001     # Python listening port

# Face controller specific
SIMILARITY_THRESHOLD = 0.85  # Expression match threshold (0-1)
DETECTION_COOLDOWN = 1.0     # Seconds between scene triggers
```

## Architecture

The face scene controller uses:
- **OpenCV Haar Cascade**: Fast frontal face detection
- **Normalized Face Features**: Face regions are extracted, resized, and histogram-equalized
- **Cross-Correlation Comparison**: Compares face images using normalized cross-correlation
- **Temporal Smoothing**: Averages features over multiple frames for stability
