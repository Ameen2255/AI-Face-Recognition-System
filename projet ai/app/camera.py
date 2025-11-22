import threading
import time
from typing import Optional

import cv2
import numpy as np

from .config import Config


class CameraManager:
    """Singleton-style camera handler."""

    def __init__(self, camera_index: int = 0):
        self.camera_index = camera_index
        self.capture = cv2.VideoCapture(self.camera_index)
        # use a moderate resolution for faster encoding/processing
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 848)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.lock = threading.Lock()
        self.frame = None
        self.zoom_factor = 1.0
        self.running = True
        self._consecutive_failures = 0
        self.thread = threading.Thread(target=self._update_loop, daemon=True)
        self.thread.start()

    def _update_loop(self):
        """Continuously grab frames from the camera."""
        while self.running:
            ret, frame = self.capture.read()
            if ret:
                self._consecutive_failures = 0
                with self.lock:
                    self.frame = frame
            else:
                self._consecutive_failures += 1
                if self._consecutive_failures >= 5:
                    # try to recover control of the camera
                    self.capture.release()
                    time.sleep(0.2)
                    self.capture = cv2.VideoCapture(self.camera_index)
                    self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 848)
                    self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                    self._consecutive_failures = 0
                time.sleep(0.05)
                continue
            time.sleep(0.01)  # Reduced sleep for faster frame updates

    def get_frame(self) -> Optional[np.ndarray]:
        with self.lock:
            if self.frame is None:
                return None
            frame_copy = self.frame.copy()
        return self._apply_zoom(frame_copy)

    def _apply_zoom(self, frame):
        if self.zoom_factor <= 1.0:
            return frame
        h, w = frame.shape[:2]
        new_w = int(w / self.zoom_factor)
        new_h = int(h / self.zoom_factor)
        x1 = max((w - new_w) // 2, 0)
        y1 = max((h - new_h) // 2, 0)
        x2 = x1 + new_w
        y2 = y1 + new_h
        cropped = frame[y1:y2, x1:x2]
        return cv2.resize(cropped, (w, h))

    def zoom_in(self):
        self.zoom_factor = min(3.0, self.zoom_factor + 0.2)

    def zoom_out(self):
        self.zoom_factor = max(1.0, self.zoom_factor - 0.2)

    def reset_zoom(self):
        self.zoom_factor = 1.0

    def release(self):
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=1)
        if self.capture.isOpened():
            self.capture.release()


camera_manager = CameraManager(camera_index=Config.CAMERA_INDEX)

