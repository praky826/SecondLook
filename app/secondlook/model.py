"""The face model: downloaded once from Google into the data folder.

Run ``python -m secondlook.model`` to fetch it.
"""
from __future__ import annotations

import os
import shutil
import urllib.request
from pathlib import Path

from . import paths

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_NAME = "face_landmarker.task"


def model_path() -> Path:
    return paths.data_dir() / MODEL_NAME


def ensure_model() -> Path:
    """Return the model file, downloading it first if it is not there."""
    target = model_path()
    if target.exists():
        return target
    print("Downloading the face model from Google (one time only)...")
    part = target.with_name(target.name + ".part")
    with urllib.request.urlopen(MODEL_URL, timeout=60) as response, open(part, "wb") as out:
        shutil.copyfileobj(response, out)
        expected = response.headers.get("Content-Length")
    if expected and part.stat().st_size != int(expected):
        part.unlink()
        raise OSError("The face model download was cut off. Try again.")
    os.replace(part, target)
    return target


def main() -> int:
    try:
        print(f"Face model ready: {ensure_model()}")
    except OSError as error:
        print(f"Could not get the face model: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
