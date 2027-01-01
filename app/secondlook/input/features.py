"""Numbers read from the face landmarks (moved unchanged from the proven scripts)."""
from __future__ import annotations

import math

import numpy as np

# Landmarks for each eye: two corners, then two (top, bottom) pairs.
EYES = [
    (33, 133, (159, 145), (158, 153)),
    (362, 263, (386, 374), (385, 380)),
]

LOOK_SHAPES = ["eyeLookDownLeft", "eyeLookDownRight", "eyeLookUpLeft", "eyeLookUpRight",
               "eyeLookInLeft", "eyeLookInRight", "eyeLookOutLeft", "eyeLookOutRight"]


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


def features(landmarks, shapes, width, height):
    """Numbers that change when your eyes or head move."""
    def point(i):
        return np.array([landmarks[i].x * width, landmarks[i].y * height])

    values = []
    # (iris centre, left corner, right corner) for each eye, as seen on screen
    for iris, a, b in ((468, 33, 133), (473, 362, 263)):
        start, end = point(a), point(b)
        axis = end - start
        length = np.linalg.norm(axis)
        axis /= length
        normal = np.array([-axis[1], axis[0]])
        offset = point(iris) - (start + end) / 2
        values += [offset @ axis / length, offset @ normal / length]
    values.append(openness(landmarks, width, height))
    values += list(head_pose(landmarks, width, height))
    values += [shapes.get(name, 0.0) for name in LOOK_SHAPES]
    return np.array(values)


FEATURE_COUNT = 4 + 1 + 2 + len(LOOK_SHAPES)
