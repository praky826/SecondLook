"""Numbers read from the face landmarks."""
from __future__ import annotations

import math

import numpy as np

from . import headpose

# Landmarks for each eye: two corners, then two (top, bottom) pairs.
EYES = [
    (33, 133, (159, 145), (158, 153)),
    (362, 263, (386, 374), (385, 380)),
]
IRIS = (468, 473)

LOOK_SHAPES = ["eyeLookDownLeft", "eyeLookDownRight", "eyeLookUpLeft", "eyeLookUpRight",
               "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight"]

# How far the iris and the eyelids lie in front of the eye corners. MediaPipe does not
# know this (its iris depth is the average of the eyelids), so it is a fixed number.
EYE_DEPTH = -7.0               # mm
EYE_WIDTH = 30.0               # mm, only to keep the numbers near those of openness


def openness(landmarks, width, height):
    """Eye height divided by eye width, averaged over both eyes."""
    def dist(a, b):
        # Depth (z) is on the same scale as x, so this holds up when the head turns.
        return math.dist((landmarks[a].x * width, landmarks[a].y * height,
                          landmarks[a].z * width),
                         (landmarks[b].x * width, landmarks[b].y * height,
                          landmarks[b].z * width))

    values = []
    for left, right, pair1, pair2 in EYES:
        values.append((dist(*pair1) + dist(*pair2)) / (2 * dist(left, right)))
    return sum(values) / 2


def head_pose(landmarks, width, height):
    """Where the nose sits compared with the eyes: (left-right, up-down)."""
    def point(i):
        return landmarks[i].x * width, landmarks[i].y * height

    (ax, ay), (bx, by), (nx, ny) = point(33), point(263), point(1)
    ex, ey = bx - ax, by - ay
    size = ex * ex + ey * ey
    turn = ((nx - ax) * ex + (ny - ay) * ey) / size
    nod = ((ny - ay) * ex - (nx - ax) * ey) / size
    return turn, nod


def rays(landmarks, ids, width, height):
    """Directions (x/z, y/z) from the camera to these landmarks."""
    focal = headpose.focal(width)
    return np.array([((landmarks[i].x - 0.5) * width / focal,
                      (landmarks[i].y - 0.5) * height / focal) for i in ids])


def head(landmarks, width, height):
    """Turn (rotation vector) and place (mm) of the head in six numbers, or None."""
    solved = headpose.solve(rays(landmarks, headpose.RIGID, width, height))
    return None if solved is None else np.concatenate(solved)


def features(landmarks, shapes, width, height, head):
    """Numbers that change when your eyes move in your head, not when the head moves:
    the iris and the eyelids as they would look from straight in front of the face.
    The head's nod and turn come last; the model hardly trusts them (see MIN_SPREAD)."""
    turn, place = headpose.rotation(head[:3]), head[3:]
    view = np.array([place[0], place[1]]) / place[2]
    # How a step in the head (mm) moves a landmark in the picture (mm at this distance).
    shown = turn[:2] - np.outer(view, turn[2])
    back = np.linalg.inv(shown[:, :2])
    irises, lids = [], []
    for iris, (a, b, pair1, pair2) in zip(IRIS, EYES):
        p = rays(landmarks, (iris, a, b, pair1[0], pair2[0], pair1[1], pair2[1]),
                 width, height) * place[2]
        middle = (p[1] + p[2]) / 2
        seen = np.array([p[0], (p[3] + p[4]) / 2, (p[5] + p[6]) / 2]) - middle
        flat = (seen - shown[:, 2] * EYE_DEPTH) @ back.T / EYE_WIDTH
        irises += list(flat[0])
        lids.append(flat[1:, 1])
    return np.array(irises + list(np.mean(lids, axis=0))
                    + [shapes.get(name, 0.0) for name in LOOK_SHAPES]
                    + list(head[:2]))


FEATURE_COUNT = 4 + 2 + len(LOOK_SHAPES) + 2
