"""The webcam input source: camera and MediaPipe on one thread.

Camera pictures stay in memory: they are never saved or shown. ``process`` holds
all the rules and needs only numbers, so it can be tested without a camera.
"""
from __future__ import annotations

import logging
import math
import statistics
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config import T
from ..contracts import Blink, Emit, Event, EyeStatus, Gaze, Point, SetupResult, Widen
from . import store
from .detector import CLOSED_RATIO, Detector, head_turned
from .features import EYES, features, head_pose, openness
from .mapper import Mapper, Smoother

log = logging.getLogger(__name__)

MOVED_LIMIT = 0.05            # head shift, as a share of the camera picture
BLACK_LIMIT = 30              # the proven black-picture check
WEAK_WIDE = 1.12              # wide eyes must be this much more open than normal
KEEP_SECONDS = 2.0            # recent feature rows kept for learn and fix_offset
LOOK_FROM, LOOK_TO = 0.8, 0.1  # seconds before the blink began
MAX_FIX_SHIFT = 400.0
MIN_FIX_ROWS = 5
MIN_SAMPLE_FRAMES = 5
MIN_DOTS = 5                  # different dots needed to fit
BASELINE_FRAMES = 150         # open-eye frames kept before setup
BASELINE_NEEDED = 10
BASELINE_RESET_SECONDS = 5.0  # "closed" this long means the baseline is wrong
LOST_SECONDS = 0.3            # no face this long: forget a half-done blink
STATUS_SECONDS = 0.2
RETRY_SECONDS = 3.0

NOTE_NO_CAMERA = "No camera found. Close other apps that use the camera."
NOTE_MODEL = "Getting the face model (first time only)..."
NOTE_NO_MODEL = "Could not get the face model. Check the internet connection."
NOTE_PROBLEM = "The camera stopped working. Trying again."
NOTE_BLACK = "Camera picture is black: open the camera cover or press the camera key."
NOTE_NO_FACE = "No face found: face the camera in good light."
NOTE_NO_EYES = "Your eyes cannot be seen well."
NOTE_TURNED = "Head turned: paused."
NOTE_MOVED = "You moved: sit as you did during setup."


@dataclass(frozen=True)
class Reading:
    """The numbers taken from one camera picture with a face in it."""

    openness: float
    pose: tuple[float, float]
    place: tuple[float, float]  # nose position, as a share of the picture
    row: np.ndarray             # gaze features
    eyes: bool = True


def read_face(result, width: int, height: int) -> Reading | None:
    """Turn a MediaPipe result into numbers; None if there is no face."""
    if not result.face_landmarks:
        return None
    face = result.face_landmarks[0]
    shapes = {c.category_name: c.score for c in result.face_blendshapes[0]}
    seen = all(0 <= face[i].x <= 1 and 0 <= face[i].y <= 1
               for left, right, *_ in EYES for i in (left, right))
    return Reading(openness(face, width, height), head_pose(face, width, height),
                   (face[1].x, face[1].y), features(face, shapes, width, height), seen)


def screen_size() -> tuple[int, int]:
    """The primary screen in physical pixels (1920x1080 off Windows)."""
    if sys.platform != "win32":
        return 1920, 1080
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    return (ctypes.windll.user32.GetSystemMetrics(0),
            ctypes.windll.user32.GetSystemMetrics(1))


class WebcamSource:
    """An InputSource that watches the user's eyes."""

    def __init__(self, learning: bool = True, screen: tuple[int, int] | None = None,
                 path: Path | None = None, clock=time.monotonic) -> None:
        self.learning = learning
        self._fixed_screen = screen
        self._screen = screen or (1920, 1080)
        self._path = path
        self._clock = clock
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._blink_seconds = T.blink_seconds_medium
        self._widen_factor = T.widen_factor_normal
        # The fitted model and what it was fitted from.
        self._mapper: Mapper | None = None
        self._rows: list = []
        self._targets: list = []
        self._learned: list = []            # (row, target, weight)
        self._offset = np.zeros(2)
        self._straight = self._place = None
        self._normal = self._wide = None
        self._saved_screen = None
        # Running state.
        self._detector: Detector | None = None
        self._baseline: deque = deque(maxlen=BASELINE_FRAMES)
        self._smooth = Smoother()
        self._recent: deque = deque()       # (time, row)
        self._last_frame = self._last_face = None
        self._last_status = -math.inf
        # Setup sampling.
        self._sample: tuple | None = None   # (kind, point, frames)
        self._dots: list = []               # (point, frames kept)
        self._wide_values: list = []
        self._load()

    # --- InputSource ---------------------------------------------------------

    def start(self, emit: Emit) -> None:
        if self._thread is not None and self._thread.is_alive() and not self._stop.is_set():
            return
        if self._fixed_screen is None:
            self._screen = screen_size()
        with self._lock:
            if self._saved_screen not in (None, tuple(self._screen)):
                self._mapper = None         # made for another screen: set up again
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(emit, self._stop),
                                        name="webcam", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=5)
        self._thread = None

    def set_options(self, blink_seconds: float, widen_factor: float) -> None:
        with self._lock:
            self._blink_seconds, self._widen_factor = blink_seconds, widen_factor
            if self._detector is not None:
                self._detector.blink_seconds = blink_seconds
                self._detector.widen_factor = widen_factor

    def calibrated(self) -> bool:
        with self._lock:
            return self._mapper is not None

    def begin_setup(self) -> None:
        """The old calibration stays in use until finish_setup succeeds."""
        with self._lock:
            self._sample, self._dots, self._wide_values = None, [], []

    def begin_sample(self, kind: str, point: Point | None = None) -> None:
        if kind not in ("dot", "wide") or (kind == "dot" and point is None):
            raise ValueError("kind is 'dot' (with a point) or 'wide'")
        with self._lock:
            self._sample = (kind, point, [])

    def end_sample(self) -> bool:
        with self._lock:
            if self._sample is None:
                return False
            kind, point, frames = self._sample
            self._sample = None
            if len(frames) < MIN_SAMPLE_FRAMES:
                return False
            if kind == "wide":
                self._wide_values = [f.openness for f in frames]
                return True
            # Drop frames where you were blinking.
            usual = np.median([f.openness for f in frames])
            good = [f for f in frames if f.openness > 0.75 * usual]
            if not good:
                return False
            self._dots.append((tuple(point), good))
            return True

    def finish_setup(self) -> SetupResult:
        """May be called again after a new "wide" sample; the dots are kept."""
        with self._lock:
            if len({point for point, _ in self._dots}) < MIN_DOTS:
                return SetupResult(False, False,
                                   "Not enough dots were measured. Try setup again.")
            frames = [(point, f) for point, good in self._dots for f in good]
            self._rows = [f.row for _, f in frames]
            self._targets = [np.array(point, float) for point, _ in frames]
            self._learned, self._offset = [], np.zeros(2)
            self._normal = float(statistics.median(f.openness for _, f in frames))
            self._straight = tuple(float(v) for v in
                                   np.median([f.pose for _, f in frames], axis=0))
            self._place = tuple(float(v) for v in
                                np.median([f.place for _, f in frames], axis=0))
            wide = (float(statistics.median(self._wide_values))
                    if self._wide_values else None)
            widen_ok = wide is not None and wide >= self._normal * WEAK_WIDE
            # A weak measure is lifted, or the glow would jump all the time.
            self._wide = None if wide is None else max(wide, self._normal * WEAK_WIDE)
            self._mapper = Mapper(self._rows, self._targets)
            self._saved_screen = tuple(self._screen)
            self._detector = self._new_detector()
            self._detector.pause(self._clock())
            self._smooth = Smoother()
            self._recent.clear()
            saved = self._save()
        note = "" if widen_ok else "Widening your eyes was hard to see."
        if not saved:
            note = (note + " Setup could not be saved for next time.").strip()
        return SetupResult(True, widen_ok, note)

    def fix_offset(self, point: Point, began: float) -> bool:
        with self._lock:
            rows = self._rows_before(began)
            if self._mapper is None or len(rows) < MIN_FIX_ROWS:
                return False
            guess = np.median([self._mapper(r) for r in rows], axis=0)
            offset = np.array(point, float) - guess
            if np.linalg.norm(offset) > MAX_FIX_SHIFT:
                return False
            self._offset = offset
            self._smooth = Smoother()
            self._save()
            return True

    def learn(self, point: Point, began: float, corrected: bool) -> None:
        if not self.learning:
            return
        with self._lock:
            rows = self._rows_before(began)
            if self._mapper is None or not rows:
                return
            weight = T.correction_weight if corrected else 1
            target = np.array(point, float) - self._offset
            self._learned += [(r, target, weight) for r in rows]
            self._learned = self._learned[-T.max_examples:]
            self._fit()
            self._save()

    # --- the rules, on numbers only -------------------------------------------

    def process(self, reading: Reading | None, now: float, bright: bool = True,
                problem: str | None = None) -> list[Event]:
        """Take one picture's numbers and return the events it causes."""
        with self._lock:
            events: list[Event] = []
            turned = moved = False
            if self._last_frame is not None and now - self._last_frame > LOST_SECONDS * 2:
                self._pause(now)            # the camera stalled
            self._last_frame = now
            if reading is None:
                if self._last_face is None or now - self._last_face >= LOST_SECONDS:
                    self._pause(now)
            else:
                self._last_face = now
                if self._sample is not None:
                    self._sample[2].append(reading)
                if self._straight is not None:
                    turned = head_turned(reading.pose, self._straight)
                if self._place is not None:
                    moved = math.dist(reading.place, self._place) > MOVED_LIMIT
                if self._mapper is None:
                    self._update_baseline(reading.openness, now)
                detector = self._detector
                if turned:
                    self._pause(now)
                elif detector is not None:
                    action = detector.update(reading.openness, now)
                    if action == "blink":
                        events.append(Blink(now, detector.closed_since))
                    elif action == "widen":
                        events.append(Widen(now))
                    # No gaze while the eyes are closing.
                    if (self._mapper is not None
                            and reading.openness >= 1.3 * detector.closed_below):
                        events.append(self._gaze(reading.row, now))
            if now - self._last_status >= STATUS_SECONDS:
                self._last_status = now
                face = reading is not None
                eyes = face and reading.eyes
                note = (problem or (not bright and NOTE_BLACK) or (not face and NOTE_NO_FACE)
                        or (not eyes and NOTE_NO_EYES) or (turned and NOTE_TURNED)
                        or (moved and NOTE_MOVED) or "")
                events.append(EyeStatus(now, face, bright, eyes, turned, moved, note))
            return events

    # --- helpers (call with the lock held) ------------------------------------

    def _new_detector(self) -> Detector:
        return Detector(self._normal, self._wide, self._blink_seconds, self._widen_factor)

    def _pause(self, now: float) -> None:
        if self._detector is not None:
            self._detector.pause(now)

    def _update_baseline(self, value: float, now: float) -> None:
        """Before setup: normal openness is a rolling median of open-eye frames."""
        detector = self._detector
        if (detector is not None and detector.closed_since is not None
                and now - detector.closed_since > BASELINE_RESET_SECONDS):
            self._baseline.clear()
        if (len(self._baseline) < BASELINE_NEEDED
                or value >= CLOSED_RATIO * statistics.median(self._baseline)):
            self._baseline.append(value)
        if len(self._baseline) >= BASELINE_NEEDED:
            normal = statistics.median(self._baseline)
            if detector is None:
                self._detector = Detector(normal, None, self._blink_seconds,
                                          self._widen_factor)
            else:
                detector.normal = normal

    def _gaze(self, row, now: float) -> Gaze:
        self._recent.append((now, row))
        while self._recent and now - self._recent[0][0] > KEEP_SECONDS:
            self._recent.popleft()
        width, height = self._screen
        guess = np.clip(self._mapper(row) + self._offset, 0, (width - 1, height - 1))
        x, y = self._smooth(guess, width)
        return Gaze(float(x), float(y), now)

    def _rows_before(self, began: float) -> list:
        return [r for t, r in self._recent if began - LOOK_FROM <= t <= began - LOOK_TO]

    def _fit(self) -> None:
        self._mapper = Mapper(self._rows + [r for r, _, _ in self._learned],
                              self._targets + [t for _, t, _ in self._learned],
                              [1] * len(self._rows) + [w for _, _, w in self._learned])

    def _save(self) -> bool:
        def plain(values):
            return [float(v) for v in values]

        try:
            store.save({
                "screen": list(self._saved_screen), "normal": self._normal,
                "wide": self._wide, "straight": plain(self._straight),
                "place": plain(self._place), "offset": plain(self._offset),
                "rows": [plain(r) for r in self._rows],
                "targets": [plain(t) for t in self._targets],
                "learned": [[plain(r), plain(t), w] for r, t, w in self._learned],
            }, self._path)
        except OSError:
            log.warning("could not save the calibration")
            return False
        return True

    def _load(self) -> None:
        data = store.load(self._path)
        if data is None:
            return
        self._saved_screen = tuple(data["screen"])
        self._normal, self._wide = data["normal"], data["wide"]
        self._straight, self._place = tuple(data["straight"]), tuple(data["place"])
        self._offset = np.array(data["offset"], float)
        self._rows = [np.array(r, float) for r in data["rows"]]
        self._targets = [np.array(t, float) for t in data["targets"]]
        self._learned = [(np.array(r, float), np.array(t, float), w)
                         for r, t, w in data["learned"]]
        self._fit()
        self._detector = self._new_detector()

    # --- the camera thread ----------------------------------------------------

    def _run(self, emit: Emit, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                problem = self._watch(emit, stop)
            except Exception:  # never crash: report and try again
                log.exception("camera thread")
                problem = NOTE_PROBLEM
            # Keep reporting the problem while waiting to try again.
            until = time.monotonic() + RETRY_SECONDS
            while not stop.is_set() and time.monotonic() < until:
                try:
                    self._send(emit, self.process(None, self._clock(), False, problem))
                except Exception:
                    log.exception("camera status")
                stop.wait(STATUS_SECONDS)

    def _watch(self, emit: Emit, stop: threading.Event) -> str:
        """Read the camera until stopped or it fails; return what went wrong."""
        import cv2

        camera = cv2.VideoCapture(0)
        if not camera.isOpened():
            camera.release()
            camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        try:
            if not camera.isOpened():
                return NOTE_NO_CAMERA
            try:
                from ..model import ensure_model, model_path
                if not model_path().exists():
                    self._send(emit, self.process(None, self._clock(), False, NOTE_MODEL))
                model = ensure_model()
            except OSError:
                return NOTE_NO_MODEL
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision

            options = vision.FaceLandmarkerOptions(
                base_options=mp_python.BaseOptions(model_asset_path=str(model)),
                running_mode=vision.RunningMode.VIDEO, num_faces=1,
                output_face_blendshapes=True)
            with vision.FaceLandmarker.create_from_options(options) as landmarker:
                start, last_ms = time.monotonic(), -1
                while not stop.is_set():
                    ok, frame = camera.read()
                    if not ok:
                        return NOTE_PROBLEM
                    frame = cv2.flip(frame, 1)
                    height, width = frame.shape[:2]
                    last_ms = max(last_ms + 1, int((time.monotonic() - start) * 1000))
                    result = landmarker.detect_for_video(
                        mp.Image(image_format=mp.ImageFormat.SRGB,
                                 data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), last_ms)
                    bright = bool(frame[100:].mean() >= BLACK_LIMIT)
                    self._send(emit, self.process(read_face(result, width, height),
                                                  self._clock(), bright))
            return NOTE_PROBLEM
        finally:
            camera.release()

    @staticmethod
    def _send(emit: Emit, events: list[Event]) -> None:
        for event in events:
            emit(event)
