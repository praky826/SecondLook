"""Where the head is, in millimetres and as a rotation, from face landmarks.

Only the places of the landmarks in the picture are used. MediaPipe's depth (z) is a
guess by the model, and its depth for the iris is just the average of the eyelids.

Axes: x right, y down, z from the camera into the room, in the mirrored picture. The
camera sits at the origin and the screen is taken to lie in the plane z = 0.
"""
from __future__ import annotations

import math

import numpy as np

# Points that stay put when the eyes, brows, mouth or jaw move, with their places on
# MediaPipe's canonical face in cm (canonical_face_model.obj; x right, y up, z forward).
CANONICAL = {
    33: (-4.445859, 2.663991, 3.173422), 133: (-1.856432, 2.585245, 3.757904),
    362: (1.856432, 2.585245, 3.757904), 263: (4.445859, 2.663991, 3.173422),
    168: (0.0, 3.271027, 5.236015), 6: (0.0, 2.473255, 5.788627),
    1: (0.0, -1.126865, 7.475604), 4: (0.0, -0.463170, 7.586580),
    2: (0.0, -2.089024, 6.058267), 10: (0.0, 8.261778, 4.481535),
    234: (-7.664182, 0.673132, -2.435867), 454: (7.664182, 0.673132, -2.435867),
}
RIGID = tuple(CANONICAL)
CAMERA_ANGLE = 68.0            # degrees across the picture; typical laptop camera

_BETWEEN = np.array([0.0, 2.663991, 3.173422])          # between the outer eye corners
MODEL = (np.array([CANONICAL[i] for i in RIGID]) - _BETWEEN) * [10.0, -10.0, -10.0]
WEIGHT = np.array([0.5 if i in (10, 234, 454) else 1.0 for i in RIGID])  # seen less exactly
STEPS = 4


def rotation(vector) -> np.ndarray:
    """Rotation vector (radians) -> matrix."""
    angle = math.sqrt(float(vector @ vector))
    if angle < 1e-9:
        return np.eye(3)
    x, y, z = vector / angle
    k = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + math.sin(angle) * k + (1 - math.cos(angle)) * (k @ k)


def rotation_vector(matrix) -> np.ndarray:
    """Matrix -> rotation vector, for turns well below 180 degrees."""
    axis = np.array([matrix[2, 1] - matrix[1, 2], matrix[0, 2] - matrix[2, 0],
                     matrix[1, 0] - matrix[0, 1]]) / 2
    sine = math.sqrt(float(axis @ axis))
    if sine < 1e-9:
        return axis
    return axis / sine * math.atan2(sine, (np.trace(matrix) - 1) / 2)


def focal(width: int) -> float:
    return width / 2 / math.tan(math.radians(CAMERA_ANGLE / 2))


def solve(rays: np.ndarray) -> tuple[np.ndarray, np.ndarray] | None:
    """(rotation vector, place in mm) that puts the face on rays (n, 2), where
    a ray is (x/z, y/z). None if it cannot be solved."""
    place = np.array([0.0, 0.0, 1.0])
    eyes = rays[[RIGID.index(33), RIGID.index(263)]]
    across = eyes[1] - eyes[0]
    size = math.hypot(*across)
    if not size > 1e-4:
        return None
    place = np.append(eyes.mean(0), 1.0) * (MODEL[3, 0] - MODEL[0, 0]) / size
    turn = rotation(np.array([0.0, 0.0, math.atan2(across[1], across[0])]))
    for _ in range(STEPS):
        points = MODEL @ turn.T
        x, y, z = (points + place).T
        if z.min() < 50:
            return None
        u, v = x / z, y / z
        px, py, pz = points.T
        o = np.zeros(len(z))
        # How (u, v) change with a small turn (about the camera's axes) and a small move.
        ju = np.stack([-u * py, pz + u * px, -py, o + 1, o, -u], 1) / z[:, None]
        jv = np.stack([-pz - v * py, v * px, px, o, o + 1, -v], 1) / z[:, None]
        w = np.concatenate([WEIGHT, WEIGHT])
        jac = np.concatenate([ju, jv]) * w[:, None]
        miss = np.concatenate([rays[:, 0] - u, rays[:, 1] - v]) * w
        try:
            step = np.linalg.solve(jac.T @ jac, jac.T @ miss)
        except np.linalg.LinAlgError:
            return None
        turn, place = rotation(step[:3]) @ turn, place + step[3:]
    vector = rotation_vector(turn)
    if not (np.isfinite(vector).all() and np.isfinite(place).all() and place[2] > 50):
        return None
    return vector, place
