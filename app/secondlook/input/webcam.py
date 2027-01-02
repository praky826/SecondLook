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
from .features import EYES, features, head, head_pose, openness
from .gazemodel import (CLICK_SD, DEFAULT_WIDTH_MM, FIX_SD, HOPELESS, KEEP_CLICKS, Fixation,
                        GazeModel, Geometry, check_dots)
from .headpose import rotation, rotation_vector

log = logging.getLogger(__name__)

# Head movement since setup that is too large to be calculated well: shown as "moved".
MOVED_MM = 80.0               # sideways or up and down
MOVED_NEARER, MOVED_FURTHER = 0.75, 1.35    # share of the distance at setup
MOVED_TURN = math.radians(12)
BLACK_LIMIT = 30              # the proven black-picture check
WEAK_WIDE = 1.12              # wide eyes must be this much more open than normal
KEEP_SECONDS = 2.0            # recent feature rows kept for learn and fix_offset
LOOK_FROM, LOOK_TO = 0.3, 0.1  # seconds before the blink began: the eyes rest on the target
LOOK_BACK = 0.9               # earlier pictures count too, while the gaze was at the same
SAME_PLACE = 0.035            # place (tangents, about 120 px)
MIN_LOOK_ROWS = 2
OTHER_SCREEN = 0.05           # a screen this much wider or narrower is another screen
MAX_FIX_SHIFT = 400.0
MIN_SAMPLE_FRAMES = 5
MIN_DOTS = 5                  # different dots needed to fit
BASELINE_FRAMES = 150         # open-eye frames kept before setup
BASELINE_NEEDED = 10
BASELINE_RESET_SECONDS = 5.0  # "closed" this long means the baseline is wrong
HOLD_SHARE = 0.4              # lids this far towards "wide": the gaze is held still
HOLD_BACK = 0.15              # seconds: the gaze from before the lids began to move
HOLD_SECONDS = 1.5            # not longer, or a changed lid would stop the gaze; an older
                              # gaze (from before a pause) is not held either
HOLD_REACH = 0.15             # of the screen width; further sideways it was a real look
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
NOTE_HOPELESS = "The dots did not fit together. Look at each dot until it moves."
NOTE_DOT = "A dot did not fit and was left out."


@dataclass(frozen=True)
class Reading:
    """The numbers taken from one camera picture with a face in it."""

    openness: float
    pose: tuple[float, float]   # where the nose sits, for "head turned"
    row: np.ndarray             # gaze features
    head: np.ndarray            # the head's turn (radians, 3 numbers) and place (mm, 3)
    eyes: bool = True


def read_face(result, width: int, height: int) -> Reading | None:
    """Turn a MediaPipe result into numbers; None if there is no face."""
    if not result.face_landmarks:
        return None
    face = result.face_landmarks[0]
    shapes = {c.category_name: c.score for c in result.face_blendshapes[0]}
    seen = all(0 <= face[i].x <= 1 and 0 <= face[i].y <= 1
               for left, right, *_ in EYES for i in (left, right))
    where = head(face, width, height)
    if where is None:
        return None
    try:
        row = features(face, shapes, width, height, where)
    except np.linalg.LinAlgError:       # seen exactly from the side
        return None
    return Reading(openness(face, width, height), head_pose(face, width, height),
                   row, where, seen)


def screen_size() -> tuple[int, int]:
    """The primary screen in physical pixels (1920x1080 off Windows)."""
    if sys.platform != "win32":
        return 1920, 1080
    import ctypes
    ctypes.windll.user32.SetProcessDPIAware()
    return (ctypes.windll.user32.GetSystemMetrics(0),
            ctypes.windll.user32.GetSystemMetrics(1))


def reported_width_mm() -> float | None:
    """How wide Windows says the primary screen's picture is. None: it cannot be asked."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        # Private handles, so other modules' argument types cannot clash.
        user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        user32.GetDC.argtypes = [ctypes.c_void_p]
        user32.GetDC.restype = ctypes.c_void_p
        gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        screen = user32.GetDC(None)
        try:
            return float(gdi32.GetDeviceCaps(screen, 4))    # HORZSIZE
        finally:
            user32.ReleaseDC(None, screen)
    except Exception:       # a wrong width is better than no gaze at all
        log.exception("screen width")
        return None


def usable_width_mm(reported: float | None) -> float:
    """The width to calculate with: a usual one if Windows gives none or nonsense."""
    return reported if reported is not None and 200 <= reported <= 900 else DEFAULT_WIDTH_MM


def screen_width_mm() -> float:
    return usable_width_mm(reported_width_mm())


def head_moved(now: np.ndarray, home: np.ndarray) -> bool:
    """Has the head moved further since setup than can be calculated well?"""
    turn = rotation_vector(rotation(now[:3]) @ rotation(home[:3]).T)
    return (math.dist(now[3:5], home[3:5]) > MOVED_MM
            or not MOVED_NEARER < now[5] / home[5] < MOVED_FURTHER
            or math.hypot(*turn) > MOVED_TURN)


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
        self._width_mm = DEFAULT_WIDTH_MM
        self._geometry: Geometry | None = None
        self._model: GazeModel | None = None
        self._rows: list = []
        self._directions: list = []
        self._weights: list = []
        self._lid = None                    # how the features change when widening
        self._looks: list = []              # (raw direction, true direction, error)
        self._straight = self._home = None  # nose place and head at setup
        self._normal = self._wide = None
        self._saved_screen = None
        # Running state.
        self._detector: Detector | None = None
        self._baseline: deque = deque(maxlen=BASELINE_FRAMES)
        self._smooth = Fixation()
        self._recent: deque = deque()       # (time, row, head)
        self._shown: deque = deque(maxlen=60)   # (time, point) sent lately
        self._held = None                   # the gaze while the eyes widen
        self._wide_since: float | None = None
        self._last_frame = self._last_face = None
        self._last_status = -math.inf
        # Setup sampling.
        self._sample: tuple | None = None   # (kind, point, frames)
        self._dots: list = []               # (point, frames kept)
        self._wide_frames: list = []
        self._load()

    # --- InputSource ---------------------------------------------------------

    def start(self, emit: Emit) -> None:
        if self._thread is not None and self._thread.is_alive() and not self._stop.is_set():
            return
        if self._fixed_screen is None:
            self._screen = screen_size()
            self._width_mm = screen_width_mm()
        with self._lock:
            if self._saved_screen is not None and self._on_other_screen():
                self._model = None          # made for another screen: set up again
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
            return self._model is not None

    def begin_setup(self) -> None:
        """The old calibration stays in use until finish_setup succeeds."""
        with self._lock:
            self._sample, self._dots, self._wide_frames = None, [], []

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
                self._wide_frames = frames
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
            frames = [(k, point, f) for k, (point, good) in enumerate(self._dots)
                      for f in good]
            geometry = Geometry(self._screen, self._width_mm)
            rows = [f.row for _, _, f in frames]
            directions = [geometry.direction(point, f.head) for _, point, f in frames]
            weights = [1 / len(self._dots[k][1]) for k, _, _ in frames]
            bad, share = check_dots(rows, directions, weights, [k for k, _, _ in frames])
            if share > HOPELESS:
                return SetupResult(False, False, NOTE_HOPELESS)
            self._geometry, self._rows, self._directions = geometry, rows, directions
            self._weights = [0.0 if k in bad else w
                             for w, (k, _, _) in zip(weights, frames)]
            self._lid, self._looks = self._lid_change(bad), []
            self._normal = float(statistics.median(f.openness for _, _, f in frames))
            self._straight = tuple(float(v) for v in
                                   np.median([f.pose for _, _, f in frames], axis=0))
            self._home = np.median([f.head for _, _, f in frames], axis=0)
            wide = (float(statistics.median(f.openness for f in self._wide_frames))
                    if self._wide_frames else None)
            widen_ok = wide is not None and wide >= self._normal * WEAK_WIDE
            # A weak measure is lifted, or the glow would jump all the time.
            self._wide = None if wide is None else max(wide, self._normal * WEAK_WIDE)
            self._fit()
            self._saved_screen = tuple(self._screen)
            self._detector = self._new_detector()
            self._detector.pause(self._clock())
            self._restart_gaze()
            saved = self._save()
        if bad:
            log.info("setup left out %d dots", len(bad))
        notes = [] if widen_ok else ["Widening your eyes was hard to see."]
        notes += [NOTE_DOT] if bad else []
        notes += [] if saved else ["Setup could not be saved for next time."]
        return SetupResult(True, widen_ok, " ".join(notes))

    def fix_offset(self, point: Point, began: float) -> bool:
        with self._lock:
            look = self._look(point, began)
            if look is None or look[2] > MAX_FIX_SHIFT:
                return False
            self._looks = [(look[0], look[1], FIX_SD)]      # older clicks: before the change
            self._model.correct(self._looks)
            self._home = self._recent[-1][2]                # no more "you moved"
            self._restart_gaze()
            self._save()
            return True

    def learn(self, point: Point, began: float, corrected: bool) -> None:
        """corrected makes no difference: a click after a miss is no surer than others."""
        if not self.learning:
            return
        with self._lock:
            look = self._look(point, began)
            if look is None:
                return
            self._looks = (self._looks + [(look[0], look[1], CLICK_SD)])[-KEEP_CLICKS:]
            self._model.correct(self._looks)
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
                if self._home is not None:
                    moved = head_moved(reading.head, self._home)
                if self._model is None:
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
                    if (self._model is not None
                            and reading.openness >= 1.3 * detector.closed_below):
                        events.append(self._gaze(reading, now))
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

    def _on_other_screen(self) -> bool:
        """Was the saved setup made on a screen of another size? Two screens can have the
        same pixels but not the same width."""
        if self._saved_screen != tuple(self._screen):
            return True
        if self._width_mm == DEFAULT_WIDTH_MM:      # perhaps only unknown this time
            return False
        return abs(self._geometry.width_mm / self._width_mm - 1) > OTHER_SCREEN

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

    def _restart_gaze(self) -> None:
        self._smooth = Fixation()
        self._recent.clear()
        self._shown.clear()
        self._held = self._wide_since = None

    def _hold(self, reading: Reading, guess, now: float) -> Point | None:
        """The gaze to keep while the eyes are on their way to a widen, else None."""
        detector = self._detector
        halfway = detector.normal + HOLD_SHARE * (detector.wide_above - detector.normal)
        if reading.openness <= halfway or self._model.widened(reading.row) <= HOLD_SHARE:
            self._held = self._wide_since = None
            return None
        if self._wide_since is None:
            self._wide_since = now
            self._held = next((p for t, p in reversed(self._shown)
                               if now - HOLD_SECONDS <= t <= now - HOLD_BACK), None)
        if (self._held is None or now - self._wide_since > HOLD_SECONDS
                or abs(guess[0] - self._held[0]) > HOLD_REACH * self._screen[0]):
            return None
        return self._held

    def _gaze(self, reading: Reading, now: float) -> Gaze:
        width, height = self._screen
        guess = np.clip(self._geometry.point(self._model(reading.row), reading.head),
                        0, (width - 1, height - 1))
        held = self._hold(reading, guess, now)
        if held is not None:
            return Gaze(*held, now)
        self._recent.append((now, reading.row, reading.head))
        while self._recent and now - self._recent[0][0] > KEEP_SECONDS:
            self._recent.popleft()
        x, y = self._smooth(guess, now, width)
        self._shown.append((now, (float(x), float(y))))
        return Gaze(float(x), float(y), now)

    def _look(self, point: Point, began: float) -> tuple | None:
        """The steady look at point just before a blink: (raw direction, true direction,
        how far the gaze was off in px). None without enough pictures."""
        if self._model is None:
            return None
        before = [k for k in self._recent if began - LOOK_BACK <= k[0] <= began - LOOK_TO]
        last = [k for k in before if k[0] >= began - LOOK_FROM]
        if len(last) < 3:                   # slow camera
            last = before[-3:]
        if len(last) < MIN_LOOK_ROWS:
            return None
        raw = [self._model.raw(row) for _, row, _ in before]
        middle = np.median(raw[-len(last):], axis=0)
        start = len(before) - len(last)
        while start > 0 and math.dist(raw[start - 1], middle) < SAME_PLACE:
            start -= 1
        used = before[start:]
        true = np.median([self._geometry.direction(point, h) for _, _, h in used], axis=0)
        gaze = np.median([self._geometry.point(self._model(r), h) for _, r, h in used], axis=0)
        return np.median(raw[start:], axis=0), true, math.dist(gaze, point)

    def _lid_change(self, bad: list) -> np.ndarray | None:
        """How the features change when the eyes are opened wide, looking at the middle."""
        middle = (self._screen[0] / 2, self._screen[1] / 2)
        normal = [f.row for k, (point, good) in enumerate(self._dots) for f in good
                  if k not in bad and math.dist(point, middle) < 0.02 * self._screen[0]]
        if not normal or not self._wide_frames:
            return None
        return (np.median([f.row for f in self._wide_frames], axis=0)
                - np.median(normal, axis=0))

    def _fit(self) -> None:
        self._model = GazeModel(self._rows, self._directions, self._weights, self._lid)
        self._model.correct(self._looks)

    def _save(self) -> bool:
        def plain(values):
            return [float(v) for v in values]

        try:
            store.save({
                "screen": list(self._saved_screen), "width_mm": self._geometry.width_mm,
                "normal": self._normal, "wide": self._wide,
                "straight": plain(self._straight), "home": plain(self._home),
                "lid": None if self._lid is None else plain(self._lid),
                "rows": [plain(r) for r in self._rows],
                "directions": [plain(d) for d in self._directions],
                "weights": plain(self._weights),
                "looks": [[plain(r), plain(t), e] for r, t, e in self._looks],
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
        self._geometry = Geometry(self._saved_screen, data["width_mm"])
        self._normal, self._wide = data["normal"], data["wide"]
        self._straight, self._home = tuple(data["straight"]), np.array(data["home"], float)
        self._lid = None if data["lid"] is None else np.array(data["lid"], float)
        self._rows = [np.array(r, float) for r in data["rows"]]
        self._directions = [np.array(d, float) for d in data["directions"]]
        self._weights = data["weights"]
        self._looks = [(np.array(r, float), np.array(t, float), e)
                       for r, t, e in data["looks"]]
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
