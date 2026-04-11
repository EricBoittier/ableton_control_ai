# ACAI package documentation

**ACAI** (`acai`, build metadata in `pyproject.toml`) is a small Python toolkit for driving **Ableton Live** over **OSC** (with [AbletonOSC](https://github.com/ideoforms/AbletonOSC)) and optionally controlling **scene launch** from a **webcam** using **face-based expression templates**.

This document describes installation, configuration, the command-line entry point, and the public Python modules under `acai/`.

---

## Requirements

- **Python** 3.8+ (use a venv in practice).
- **Ableton Live** with **AbletonOSC** installed and running.
- **Webcam** for the face scene controller and the **audio listening HUD**.
- Dependencies (see `requirements.txt` / `pyproject.toml`): `opencv-python`, `numpy`, `python-osc`, plus **`sounddevice`** and **`librosa`** for `--mode audio`.

---

## Installation

From the repository root (editable install is convenient while developing):

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
```

This installs the `acai` console script (see below).

### macOS: editable install and `import acai`

On some macOS setups, files under `.venv` get the **hidden** (`UF_HIDDEN`) flag. Python 3.12+ then **ignores** matching `*.pth` files in `site-packages`, so **`pip install -e .` / `uv pip install -e .` looks successful but `import acai` fails** (for example when using another working directory).

**Fix (pick one):**

- Clear the flag on the editable path hook, then restart the shell:  
  `chflags nohidden .venv/lib/python*/site-packages/__editable__*.pth`
- Or run with the repo on `PYTHONPATH`:  
  `PYTHONPATH=. uv run python scripts/midi_clip_notes_example.py --help`
- Example scripts under `scripts/` that import `acai` also prepend the repo root to `sys.path` so they work without a working `.pth`.

---

## Ableton Live and OSC

1. Install [AbletonOSC](https://github.com/ideoforms/AbletonOSC) in Ableton and ensure it is active.
2. Match **host** and **ports** to the constants in `acai/utils.py` (defaults below). AbletonOSC typically listens on port **11000**; the package uses a local UDP server on **11001** briefly when probing track names.

The controller uses messages such as:

| Message | Purpose |
|--------|---------|
| `/live/song/get/track_names` | Connection check; populates internal track list |
| `/live/clip_slot/fire` | Fire clip at `(track_index, scene_row)` for each track |
| `/live/tempo/set` | Set project tempo |
| `/live/time_signature/set` | Set time signature |

Scene rows are **0-based** in code (keys **1–9** map to scenes **0–8** in the face UI).

### Example: MIDI track, empty clip, and notes

The script [`scripts/midi_clip_notes_example.py`](../scripts/midi_clip_notes_example.py) demonstrates:

- **`/live/song/create_midi_track`** — optional; appends a MIDI track (`-1` index) and queries **`/live/song/get/num_tracks`** to learn the new track index.
- **`/live/clip_slot/create_clip`** — creates a MIDI clip of a given length (beats) in an **empty** session slot.
- **`/live/clip/add/notes`** — appends MIDI notes (`pitch`, `start_time`, `duration`, `velocity`, `mute` per note, after `track_id` and `clip_id`).
- **`/live/clip_slot/fire`** — optional launch of the clip after editing.

Run from the repo root with dependencies installed (`pip install -r requirements.txt` and `pip install -e .`). Details and flags are in the script docstring.

### Drum-machine beats (JSON → specific MIDI track)

- Example patterns live in [`beats/`](../beats/) (GM-style pitches for kick/snare/hat).
- [`scripts/send_beat_json.py`](../scripts/send_beat_json.py) loads a file and writes it to **`--track`** / **`--slot`** (empty slot on a **MIDI** track, e.g. Drum Rack):

```bash
python scripts/send_beat_json.py beats/four_on_the_floor.json --track 0 --slot 0
```

Helpers: **`acai.music.load_beat_json`**, **`acai.music.send_beat_to_clip`**.

---

## Command-line interface

After `pip install -e .`, run:

```bash
acai [--mode face|audio|detect|fire] [--device INDEX] [--analysis-interval SECONDS] [--camera INDEX]
```

| Flag | Meaning |
|------|---------|
| **`--mode face`** (default) | Facial expression scene controller (`FaceSceneController`). |
| **`--mode detect` / `--mode fire`** | Aliases for **`face`** (backward compatible with older docs). |
| **`--mode audio`** | **Listening HUD**: microphone analysis (BPM, key, meter hint, tuner) + AR-style waveform on the webcam feed (`AudioARController`). |
| **`--device`** | Optional **sounddevice** input index for the audio HUD (omit for system default). Press **`m`** in the HUD to cycle inputs when this is not set. |
| **`--analysis-interval`** | Seconds between heavy analyses (default **0.45**). |
| **`--camera`** | Webcam index for the audio HUD (default **0**). |

Equivalent from source:

```bash
python -m acai.cli
```

Example (audio HUD):

```bash
acai --mode audio
```

Legacy scripts under `scripts/` (e.g. `face_scene_controller.py`) may duplicate logic; prefer **`acai`** / `acai.visual` for the maintained pipeline.

---

## Face scene controller (user workflow)

1. Start Ableton with AbletonOSC; optionally arrange clips in scenes **0–8**.
2. Run `acai` (or instantiate `FaceSceneController` in Python).
3. **Registration mode** (default): hold a clear expression, press **1–9** to bind the current face template to scene **0–8**.
4. Press **d** to toggle **detection mode** (requires at least one registered expression). When a live template matches above the similarity threshold, the matching scene is fired (subject to cooldown).
5. **c** clears registrations and deletes saved files; **q** quits.

On-screen UI shows registration vs detection mode, face detection status, Ableton connection vs demo mode, and a 3×3 expression bank with live similarity hints in detection mode.

---

## Audio listening HUD (`--mode audio`)

1. Install dependencies (`sounddevice`, `librosa` are listed in `pyproject.toml` / `requirements.txt`).
2. Connect a microphone (or a virtual loopback device such as **BlackHole** on macOS if you need system audio).
3. Run `acai --mode audio` (optional: `--device`, `--camera`, `--analysis-interval`).

**On-screen panels** mirror the face app: top status bar (Ableton connection, “mic hot” reminder), a metrics panel (BPM with confidence, key estimate, time signature hint, tuner, RMS), and a **perspective-warped live waveform** over the lower part of the video frame.

**Controls:**

- **`q`**: Quit.
- **`m`**: Cycle input devices (only when **`--device` was not** passed; otherwise the CLI locks the device).
- **`t`**: If Ableton is connected, set Live tempo from the **current smoothed BPM** estimate (`/live/tempo/set`).

**Limitations (by design):**

- **BPM** and **key** are estimates from the mixed signal; noisy rooms and complex polyphony reduce accuracy.
- **Time signature** is a **best-effort hint** (e.g. weak separation of triple vs quadruple meter); treat it as indicative, not ground truth.
- The **tuner** uses a monophonic pitch tracker on a short tail of audio; it works best on a **single clear note** or melody, not dense chords.

---

## Configuration

All tunables used by the face pipeline and OSC defaults live in **`acai/utils.py`**:

| Constant | Role |
|----------|------|
| `LIVE_IP` | Ableton / OSC target host (default `127.0.0.1`) |
| `LIVE_IN_PORT` | Port AbletonOSC listens on (default `11000`) |
| `PY_LISTEN_PORT` | Local port for the short OSC listen during `connect()` (default `11001`) |
| `SIMILARITY_THRESHOLD` | Minimum match score (0–1) to trigger a scene |
| `DETECTION_COOLDOWN` | Minimum seconds between scene fires |
| `SMOOTHING_FRAMES` | deque length for temporal smoothing of face features |
| `FACE_SIZE` | Edge length (pixels) of normalized grayscale face patch for comparison |
| `THUMBNAIL_SIZE` | `(width, height)` for saved/UI thumbnails |
| `EXPRESSIONS_FILE` | JSON path for registered feature vectors |
| `THUMBNAILS_DIR` | Directory for `scene_<n>.png` thumbnails |

Change these in **`acai/utils.py`** and restart the app.

---

## Persistence

- **`registered_expressions.json`** (path from `EXPRESSIONS_FILE`, usually the process **current working directory**): scene index → serialized feature arrays.
- **`expression_thumbnails/`**: optional PNG per scene for the UI bank.

`FaceSceneController` loads these on startup and saves after each registration; **c** removes the JSON file and deletes the thumbnails directory.

---

## Python API reference

### `acai.utils`

Module-level constants only (no classes). Import the names you need for custom scripts; prefer not to duplicate OSC ports across the codebase.

### `acai.music`

JSON beat patterns and Ableton clip writes (no `pythonosc` import at module load; pass a `SimpleUDPClient` into `send_beat_to_clip`).

- **`load_beat_json(path)`** — Parse beat JSON (`notes` required).
- **`notes_to_osc_flat(notes)`** — Flatten for `/live/clip/add/notes`.
- **`clip_length_for_beat(beat, notes)`** — Clip length in beats.
- **`send_beat_to_clip(client, track_index, slot_index, beat, fire=..., pause=...)`** — `create_clip`, `add/notes`, optional `fire`.

### `acai.ableton.controller.AbletonController`

OSC client wrapper for AbletonOSC.

- **`__init__()`** — Creates `SimpleUDPClient` to `LIVE_IP` / `LIVE_IN_PORT`; `connected` is `False` until `connect()` succeeds.
- **`connect() -> bool`** — Sends `/live/song/get/track_names`, waits for a reply on `PY_LISTEN_PORT`, fills `track_names`. On failure, prints a message and runs in **demo mode** (`fire_scene` only logs).
- **`fire_scene(scene_row: int)`** — For each track index in `range(len(self.track_names))`, sends `/live/clip_slot/fire` with `[track_index, scene_row]`.
- **`set_tempo(tempo)`** — `/live/tempo/set`.
- **`set_time_signature(time_signature)`** — `/live/time_signature/set` (shape depends on AbletonOSC expectations).

### `acai.visual.detection.FacialExpressionDetector`

Face detection and feature extraction using OpenCV Haar cascades.

- **`detect_face(frame) -> tuple \| None`** — `(x, y, w, h)` of the largest face, or `None`.
- **`extract_face_features(frame, face_rect) -> ndarray \| None`** — Grayscale, resized, equalized, blurred patch normalized to **0–1** float32, shape `(FACE_SIZE, FACE_SIZE)`.
- **`extract_face_thumbnail(frame, face_rect) -> ndarray \| None`** — BGR thumbnail for UI, size `THUMBNAIL_SIZE`.
- **`compare_expressions(features1, features2) -> float`** — Similarity in **\[0, 1\]** via normalized cross-correlation mapped from \[-1, 1\].
- **`draw_face_rect(frame, face_rect, ...)`** — Draws the detection rectangle.

### `acai.visual.controller.FaceSceneController`

High-level application: webcam loop, registration/detection modes, persistence, UI overlay, and `AbletonController` integration.

Key methods:

- **`load_expressions()` / `save_expressions()`** — JSON + thumbnails.
- **`register_expression(scene_num, features, thumbnail)`** — Updates memory and saves.
- **`find_matching_expression(current_features) -> (scene_num \| None, similarity)`** — Best match over registered scenes; fills `current_similarity` for the UI.
- **`get_smoothed_features(features)`** — Rolling mean over recent frames (needs at least 3 frames before averaging).
- **`run()`** — Full interactive session (connect, load expressions, camera loop, keyboard handling).

### `acai.audio.capture`

Microphone capture via **sounddevice** into a thread-safe ring buffer.

- **`list_input_devices() -> list[InputDeviceInfo]`** — Input-capable devices and indices.
- **`AudioInputStream`** — `start()` / `stop()` / `restart(device=...)`; **`ring.read_ordered_copy()`** returns the latest mono **float32** PCM (oldest → newest).

### `acai.audio.analysis`

- **`AnalysisResult`** — Dataclass: BPM (+ confidence), key name/mode (+ confidence), time signature numerator/denominator (+ confidence + hint string), tuner fields (`tuner_hz`, `tuner_note`, `tuner_cents`, `tuner_active`), `rms`.
- **`analyze_window(y, sr, hop_length=512) -> AnalysisResult`** — Runs **librosa** onset/beat tracking, chroma key profile correlation, a simple meter hint, and **YIN**-based pitch on a short tail.

### `acai.visual.audio_ar_controller.AudioARController`

Listening HUD: connects to Ableton (optional), starts audio capture, runs **`run()`** with webcam mirror, async periodic **`analyze_window`**, semi-transparent overlays, and perspective-mapped waveform. Constructor kwargs: **`device`**, **`analysis_interval_s`**, **`camera_index`**.

---

## Architecture (summary)

```mermaid
flowchart LR
  Webcam[Webcam] --> OpenCV[OpenCV Haar face]
  OpenCV --> Features[Normalized face patch]
  Features --> Match[Compare to registered templates]
  Match --> OSC[AbletonController OSC]
  OSC --> Live[Ableton Live + AbletonOSC]
```

Audio HUD (summary):

```mermaid
flowchart LR
  Mic[Microphone] --> SD[sounddevice ring buffer]
  SD --> Lib[librosa analysis]
  Cam2[Webcam] --> HUD[OpenCV HUD plus warp]
  Lib --> HUD
  HUD --> Live2[Ableton optional tempo]
```

---

## Troubleshooting

- **“Could not open webcam”** — Check camera permissions and index `0` in `FaceSceneController.run()`; change if you use an external camera. For the audio HUD, pass **`--camera`** or set **`AudioARController(..., camera_index=...)`**.
- **Audio HUD fails to start / import errors** — Install **`sounddevice`** and **`librosa`**; on some platforms you may need **PortAudio** for `sounddevice` (see the sounddevice documentation).
- **Ableton stays in “DEMO MODE”** — Ableton not reachable: confirm Live is running, AbletonOSC is on, and firewall allows UDP to `LIVE_IN_PORT` / from `PY_LISTEN_PORT`.
- **Scenes never fire** — Raise/lower `SIMILARITY_THRESHOLD`, register exaggerated consistent expressions, and ensure scene rows exist with clips in Live.
- **Wrong scene index** — Remember **key1 → scene 0**, …, **key 9 → scene 8**.

For project-level overview and historical script examples, see the repository **[README.md](../README.md)**.
