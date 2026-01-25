
import cv2
import numpy as np
import json
import os
import shutil
from collections import deque
import time

from acai.utils import FACE_SIZE, THUMBNAIL_SIZE

class FacialExpressionDetector:
    """Detects and compares facial expressions using OpenCV."""

    def __init__(self):
        # Load Haar Cascade for face detection
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self.face_cascade = cv2.CascadeClassifier(cascade_path)

        if self.face_cascade.empty():
            raise RuntimeError("Could not load face cascade classifier")

        # Optional: Load eye cascade for better face alignment
        eye_cascade_path = cv2.data.haarcascades + "haarcascade_eye.xml"
        self.eye_cascade = cv2.CascadeClassifier(eye_cascade_path)

    def detect_face(self, frame):
        """Detect face in frame, returns (x, y, w, h) or None."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        faces = self.face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100)
        )

        if len(faces) == 0:
            return None

        # Return the largest face
        largest = max(faces, key=lambda f: f[2] * f[3])
        return tuple(largest)

    def extract_face_features(self, frame, face_rect):
        """Extract normalized face region for expression comparison."""
        if face_rect is None:
            return None

        x, y, w, h = face_rect

        # Add some margin around the face
        margin = int(0.1 * w)
        x1 = max(0, x - margin)
        y1 = max(0, y - margin)
        x2 = min(frame.shape[1], x + w + margin)
        y2 = min(frame.shape[0], y + h + margin)

        # Extract face region
        face_roi = frame[y1:y2, x1:x2]

        if face_roi.size == 0:
            return None

        # Convert to grayscale
        gray_face = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)

        # Resize to standard size
        resized = cv2.resize(gray_face, (FACE_SIZE, FACE_SIZE))

        # Apply histogram equalization for lighting normalization
        equalized = cv2.equalizeHist(resized)

        # Apply Gaussian blur to reduce noise
        blurred = cv2.GaussianBlur(equalized, (5, 5), 0)

        # Normalize to 0-1 range
        normalized = blurred.astype(np.float32) / 255.0

        return normalized

    def extract_face_thumbnail(self, frame, face_rect):
        """Extract a color thumbnail of the face for display."""
        if face_rect is None:
            return None

        x, y, w, h = face_rect

        # Add some margin around the face
        margin = int(0.15 * w)
        x1 = max(0, x - margin)
        y1 = max(0, y - margin)
        x2 = min(frame.shape[1], x + w + margin)
        y2 = min(frame.shape[0], y + h + margin)

        # Extract face region
        face_roi = frame[y1:y2, x1:x2]

        if face_roi.size == 0:
            return None

        # Resize to thumbnail size
        thumbnail = cv2.resize(face_roi, THUMBNAIL_SIZE)

        return thumbnail

    def compare_expressions(self, features1, features2):
        """Compare two face feature arrays, returns similarity score 0-1."""
        if features1 is None or features2 is None:
            return 0.0

        # Method 1: Structural Similarity (SSIM-like)
        # Compute normalized cross-correlation
        mean1 = np.mean(features1)
        mean2 = np.mean(features2)

        std1 = np.std(features1)
        std2 = np.std(features2)

        if std1 == 0 or std2 == 0:
            return 0.0

        # Normalized cross-correlation
        ncc = np.mean((features1 - mean1) * (features2 - mean2)) / (std1 * std2)

        # Convert to 0-1 range (NCC is -1 to 1)
        similarity = (ncc + 1) / 2

        return max(0.0, min(1.0, similarity))

    def draw_face_rect(self, frame, face_rect, color=(0, 255, 0), thickness=2):
        """Draw rectangle around detected face."""
        if face_rect is not None:
            x, y, w, h = face_rect
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, thickness)
