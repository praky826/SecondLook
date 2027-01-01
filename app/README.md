# SecondLook

Control a Windows laptop with only your eyes and an ordinary webcam: look and
the likely button glows, long blink to click, widen your eyes for "not that
one". Still being built; not yet tried on Windows.

## Install (Windows 11)

1. Double-click `install.bat`. It uses Python 3.12 or 3.11 (and offers to
   install 3.12), downloads the face model once, and puts two shortcuts on the
   desktop: **SecondLook** and **Gmail (SecondLook)**.
2. Open **Gmail (SecondLook)** and sign in with a **test** account. It is a
   separate Chrome profile.
3. Run `check.bat` to see what works on your laptop.

## Keys for AI replies

Run `set_keys.bat`. Either an OpenAI key, or all three of an OpenAI-compatible
provider's key, base URL and model. They are stored unencrypted in your Windows
user settings. Never put a key in a file here. Without a key you get three
general replies.

## Run

- `run.bat` - with the webcam.
- `run_dev.bat` - developer mode: mouse = gaze, B = long blink, W = widen.
- `gmail.bat` - the same as the Gmail shortcut.

Without Windows: `python -m secondlook --dev --fake` (a made-up desktop).

## Tests (for development)

`pip install -r requirements-dev.txt`, then `python -m pytest -q` in this folder.
