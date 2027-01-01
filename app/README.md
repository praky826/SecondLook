# SecondLook

Control a Windows laptop with only your eyes and an ordinary webcam: look and
the likely button glows, long blink to click, widen your eyes for "not that
one". Still being built; not yet tried on Windows.

## Download

Open https://github.com/praky826/SecondLook, press **Code**, then
**Download ZIP**. Unzip it to a folder where it can stay (the shortcuts point
there) and open its `app` folder.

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

`run.bat`, `run_dev.bat` and the desktop shortcut keep their window minimised,
so that it does not cover the desktop icons. Leave it there: closing it ends
SecondLook. If SecondLook fails to start, a message box appears.

## Quit, and the tray icon

With a mouse, click the SecondLook icon (an eye) near the clock and choose
**Quit**. While a full screen of SecondLook is showing, the **Helper** button in
its top right corner opens the same menu.

Windows may hide the icon behind the **^** arrow near the clock. Drag it from
there onto the taskbar so that it stays in view.

Without Windows: `python -m secondlook --dev --fake` (a made-up desktop).

## Tests (for development)

`pip install -r requirements-dev.txt`, then `python -m pytest -q` in this folder.
