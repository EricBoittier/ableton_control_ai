from acai.visual.detection import FacialExpressionDetector
from acai.ableton.controller import AbletonController
from acai.utils import EXPRESSIONS_FILE, THUMBNAILS_DIR, SIMILARITY_THRESHOLD, DETECTION_COOLDOWN, SMOOTHING_FRAMES, FACE_SIZE, THUMBNAIL_SIZE
import cv2
import numpy as np
import json
import os
import shutil
from collections import deque
import time


class FaceSceneController:
    """Main application controller."""
    
    def __init__(self):
        self.detector = FacialExpressionDetector()
        self.ableton = AbletonController()
        
        # Registered expressions: {scene_number: {'features': array, 'thumbnail': image}}
        self.registered_expressions = {}
        
        # Detection state
        self.detection_mode = False
        self.last_trigger_time = 0
        self.feature_buffer = deque(maxlen=SMOOTHING_FRAMES)
        
        # UI state
        self.current_similarity = {}
        self.last_triggered_scene = None
        
    def load_expressions(self):
        """Load previously registered expressions from file."""
        if os.path.exists(EXPRESSIONS_FILE):
            try:
                with open(EXPRESSIONS_FILE, 'r') as f:
                    data = json.load(f)
                for scene_str, expr_data in data.items():
                    scene_num = int(scene_str)
                    # Try to load thumbnail
                    thumbnail = None
                    thumb_path = os.path.join(THUMBNAILS_DIR, f"scene_{scene_num}.png")
                    if os.path.exists(thumb_path):
                        thumbnail = cv2.imread(thumb_path)
                        if thumbnail is not None:
                            thumbnail = cv2.resize(thumbnail, THUMBNAIL_SIZE)
                    
                    self.registered_expressions[scene_num] = {
                        'features': np.array(expr_data['features'], dtype=np.float32),
                        'thumbnail': thumbnail
                    }
                print(f"Loaded {len(self.registered_expressions)} registered expressions")
            except Exception as e:
                print(f"Could not load expressions: {e}")
    
    def save_expressions(self):
        """Save registered expressions to file."""
        # Ensure thumbnails directory exists
        if not os.path.exists(THUMBNAILS_DIR):
            os.makedirs(THUMBNAILS_DIR)
        
        data = {}
        for scene_num, expr_data in self.registered_expressions.items():
            data[str(scene_num)] = {
                'features': expr_data['features'].tolist()
            }
            # Save thumbnail as image file
            if expr_data['thumbnail'] is not None:
                thumb_path = os.path.join(THUMBNAILS_DIR, f"scene_{scene_num}.png")
                cv2.imwrite(thumb_path, expr_data['thumbnail'])
        
        with open(EXPRESSIONS_FILE, 'w') as f:
            json.dump(data, f)
        print(f"Saved {len(data)} expressions")
    
    def register_expression(self, scene_num, features, thumbnail):
        """Register a facial expression for a scene."""
        self.registered_expressions[scene_num] = {
            'features': features.copy(),
            'thumbnail': thumbnail.copy() if thumbnail is not None else None
        }
        self.save_expressions()
        print(f"✓ Registered expression for scene {scene_num}")
    
    def find_matching_expression(self, current_features):
        """Find the best matching registered expression."""
        if current_features is None:
            return None, 0.0
        
        best_match = None
        best_similarity = 0.0
        
        self.current_similarity = {}
        
        for scene_num, expr_data in self.registered_expressions.items():
            similarity = self.detector.compare_expressions(
                current_features, 
                expr_data['features']
            )
            self.current_similarity[scene_num] = similarity
            
            if similarity > best_similarity:
                best_similarity = similarity
                best_match = scene_num
        
        return best_match, best_similarity
    
    def get_smoothed_features(self, features):
        """Apply temporal smoothing to features."""
        if features is None:
            return None
            
        self.feature_buffer.append(features)
        
        if len(self.feature_buffer) < 3:
            return features
        
        # Average recent features for stability
        stacked = np.stack(list(self.feature_buffer))
        return np.mean(stacked, axis=0)
    
    def draw_expression_bank(self, frame):
        """Draw the bank of registered expression thumbnails in a 3x3 grid."""
        h, w = frame.shape[:2]
        
        # Grid settings
        grid_cols = 3
        grid_rows = 3
        thumb_w, thumb_h = 60, 60  # Smaller thumbnails for grid
        padding = 6
        border = 2
        label_height = 18
        
        # Calculate grid dimensions
        cell_w = thumb_w + padding
        cell_h = thumb_h + label_height + padding
        grid_w = grid_cols * cell_w + padding
        grid_h = grid_rows * cell_h + padding
        
        # Position grid in bottom-right corner
        grid_x = w - grid_w - 10
        grid_y = h - grid_h - 10
        
        # Draw semi-transparent background for the entire grid
        overlay = frame.copy()
        cv2.rectangle(overlay, 
                     (grid_x - padding, grid_y - padding - 20),
                     (grid_x + grid_w, grid_y + grid_h),
                     (30, 30, 30), -1)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
        
        # Draw grid title
        cv2.putText(frame, "Expression Bank", 
                   (grid_x, grid_y - 5),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Find the best matching scene for highlighting
        best_match = None
        best_similarity = 0.0
        if self.detection_mode and self.current_similarity:
            for scene_num, sim in self.current_similarity.items():
                if sim > best_similarity and sim >= SIMILARITY_THRESHOLD:
                    best_similarity = sim
                    best_match = scene_num
        
        # Draw 3x3 grid (scenes 0-8)
        for scene_num in range(9):
            row = scene_num // grid_cols
            col = scene_num % grid_cols
            
            # Calculate cell position
            x_pos = grid_x + col * cell_w
            y_pos = grid_y + row * cell_h
            
            # Check if this scene has a registered expression
            has_expression = scene_num in self.registered_expressions
            expr_data = self.registered_expressions.get(scene_num, {})
            thumbnail = expr_data.get('thumbnail') if has_expression else None
            
            # Determine border color based on match status
            if scene_num == best_match:
                border_color = (0, 255, 0)  # Green for active match
                border_thickness = 3
            elif scene_num == self.last_triggered_scene:
                border_color = (0, 200, 255)  # Orange for last triggered
                border_thickness = 2
            elif has_expression:
                border_color = (150, 150, 150)  # Light gray for registered
                border_thickness = 1
            else:
                border_color = (60, 60, 60)  # Dark gray for empty slot
                border_thickness = 1
            
            # Draw thumbnail or placeholder
            if thumbnail is not None:
                # Resize thumbnail to grid cell size
                resized_thumb = cv2.resize(thumbnail, (thumb_w, thumb_h))
                # Place thumbnail on frame
                frame[y_pos:y_pos + thumb_h, x_pos:x_pos + thumb_w] = resized_thumb
            else:
                # Draw empty slot placeholder
                cv2.rectangle(frame, (x_pos, y_pos), 
                             (x_pos + thumb_w, y_pos + thumb_h), 
                             (45, 45, 45), -1)
                # Show key number for empty slots
                key_text = str(scene_num + 1)  # Keys 1-9
                text_size = cv2.getTextSize(key_text, cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2)[0]
                text_x = x_pos + (thumb_w - text_size[0]) // 2
                text_y = y_pos + (thumb_h + text_size[1]) // 2
                cv2.putText(frame, key_text, (text_x, text_y),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 80, 80), 2)
            
            # Draw border
            cv2.rectangle(frame, 
                         (x_pos - border, y_pos - border),
                         (x_pos + thumb_w + border, y_pos + thumb_h + border),
                         border_color, border_thickness)
            
            # Draw scene label
            label = f"S{scene_num}"
            label_color = (255, 255, 255) if has_expression else (100, 100, 100)
            cv2.putText(frame, label, (x_pos + 2, y_pos + thumb_h + 13),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.35, label_color, 1)
            
            # Draw similarity percentage in detection mode for registered expressions
            if self.detection_mode and scene_num in self.current_similarity:
                sim = self.current_similarity[scene_num]
                sim_color = (0, 255, 0) if sim >= SIMILARITY_THRESHOLD else (120, 120, 120)
                cv2.putText(frame, f"{int(sim*100)}%", 
                           (x_pos + thumb_w - 28, y_pos + thumb_h + 13),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.35, sim_color, 1)
        
        return frame
    
    def draw_ui(self, frame, face_detected):
        """Draw the user interface overlay."""
        h, w = frame.shape[:2]
        
        # Semi-transparent overlay for status bar
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (w, 60), (40, 40, 40), -1)
        cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
        
        # Status text
        mode_text = "DETECTION MODE" if self.detection_mode else "REGISTRATION MODE"
        mode_color = (0, 255, 0) if self.detection_mode else (0, 165, 255)
        cv2.putText(frame, mode_text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, mode_color, 2)
        
        # Face detection status
        face_status = "Face: DETECTED" if face_detected else "Face: NOT FOUND"
        face_color = (0, 255, 0) if face_detected else (0, 0, 255)
        cv2.putText(frame, face_status, (10, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, face_color, 1)
        
        # Registered expressions count
        reg_text = f"Registered: {len(self.registered_expressions)} expressions"
        cv2.putText(frame, reg_text, (w - 250, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Ableton connection status
        abl_status = "Ableton: CONNECTED" if self.ableton.connected else "Ableton: DEMO MODE"
        abl_color = (0, 255, 0) if self.ableton.connected else (100, 100, 255)
        cv2.putText(frame, abl_status, (w - 250, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, abl_color, 1)
        
        # Draw expression bank (thumbnails on the right)
        frame = self.draw_expression_bank(frame)
        
        # Show last triggered scene
        if self.last_triggered_scene is not None and self.detection_mode:
            trigger_text = f"Last triggered: Scene {self.last_triggered_scene}"
            cv2.putText(frame, trigger_text, (10, h - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        
        # Help text
        help_y = 80
        if not self.detection_mode:
            cv2.putText(frame, "Press 1-9: Register expression for scene",
                       (10, help_y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        cv2.putText(frame, "Press 'd': Toggle detection | 'c': Clear | 'q': Quit",
                   (10, help_y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        
        return frame
    
    def run(self):
        """Main application loop."""
        print("\n" + "="*60)
        print("  FACIAL EXPRESSION SCENE CONTROLLER FOR ABLETON LIVE")
        print("="*60)
        print("\nInitializing...")
        
        # Try to connect to Ableton
        self.ableton.connect()
        
        # Load saved expressions
        self.load_expressions()
        
        # Initialize webcam
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("ERROR: Could not open webcam")
            return
        
        # Set camera properties for better performance
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        cap.set(cv2.CAP_PROP_FPS, 30)
        
        print("\n✓ Webcam initialized")
        print("\nControls:")
        print("  1-9  : Register current expression for scene 0-8")
        print("  d    : Toggle detection mode")
        print("  c    : Clear all registered expressions")
        print("  q    : Quit")
        print("\n" + "-"*60)
        
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Failed to grab frame")
                break
            
            # Mirror the frame for more intuitive interaction
            frame = cv2.flip(frame, 1)
            
            # Detect face
            face_rect = self.detector.detect_face(frame)
            
            # Extract features if face detected
            features = None
            if face_rect is not None:
                features = self.detector.extract_face_features(frame, face_rect)
                self.detector.draw_face_rect(frame, face_rect)
            
            smoothed_features = self.get_smoothed_features(features)
            
            # Detection mode logic
            if self.detection_mode and smoothed_features is not None:
                match_scene, similarity = self.find_matching_expression(smoothed_features)
                
                current_time = time.time()
                if (match_scene is not None and 
                    similarity >= SIMILARITY_THRESHOLD and
                    current_time - self.last_trigger_time > DETECTION_COOLDOWN):
                    
                    self.ableton.fire_scene(match_scene)
                    self.last_triggered_scene = match_scene
                    self.last_trigger_time = current_time
            
            # Draw UI
            frame = self.draw_ui(frame, face_rect is not None)
            
            # Show frame
            cv2.imshow('Face Scene Controller', frame)
            
            # Handle keyboard input
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('q'):
                break
            
            elif key == ord('d'):
                if len(self.registered_expressions) > 0:
                    self.detection_mode = not self.detection_mode
                    mode = "ON" if self.detection_mode else "OFF"
                    print(f"Detection mode: {mode}")
                else:
                    print("Register at least one expression first!")
            
            elif key == ord('c'):
                self.registered_expressions = {}
                self.detection_mode = False
                self.current_similarity = {}
                self.last_triggered_scene = None
                # Remove saved expressions file
                if os.path.exists(EXPRESSIONS_FILE):
                    os.remove(EXPRESSIONS_FILE)
                # Remove thumbnail files
                if os.path.exists(THUMBNAILS_DIR):
                    shutil.rmtree(THUMBNAILS_DIR)
                print("Cleared all registered expressions")
            
            elif ord('1') <= key <= ord('9'):
                scene_num = key - ord('1')  # 0-8
                if features is not None and face_rect is not None:
                    # Create thumbnail from face region
                    thumbnail = self.detector.extract_face_thumbnail(frame, face_rect)
                    self.register_expression(scene_num, features, thumbnail)
                else:
                    print("No face detected - cannot register expression")
        
        cap.release()
        cv2.destroyAllWindows()
        print("\nGoodbye!")
