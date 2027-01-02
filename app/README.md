# SecondLook

Control a Windows laptop with only your eyes and an ordinary webcam.

- **Look:** the likely button glows. Looking alone does nothing.
- **Long blink:** click it.
- **Widen your eyes:** "no, not that one"; the glow moves to the next.

**State of the project: nothing here has been tried on Windows or with a real
camera.** It has only been run on Linux, on a made-up desktop, with scripted eye
events. Everything below about Windows is what the code is written to do. See
[Where it stands](#where-it-stands).

Other guides: [DEMO.md](DEMO.md) (the five-minute demo) and
[TROUBLESHOOTING.md](TROUBLESHOOTING.md) (what to do when something goes wrong).

## Who it is for

People who can control their eyes but cannot use their hands or voice, such as
some people living with ALS, multiple sclerosis and other sclerosis variants,
brainstem stroke or cerebral palsy. Not everyone can blink or widen their eyes
on purpose, so it will not work for all. User research so far is desk research
only. A helper with a mouse is needed to install it.

## What you need

- A Windows 11 laptop with a webcam. It is written for a 1920x1080 screen at
  125% scaling.
- Google Chrome.
- Internet: for installing, for Gmail and for AI replies.
- For the Gmail part, an ordinary **@gmail.com test account** with Gmail in
  **English**. Do not use your own mail.

## Install (Windows 11)

1. Open https://github.com/praky826/SecondLook
2. Press **Code**, then **Download ZIP**.
3. Unzip it to a folder where it can stay (the shortcuts point there) and open
   its `app` folder.
4. Double-click `install.bat`. Windows may ask whether to run a downloaded
   file. It uses Python 3.12 or 3.11, and offers to install 3.12 if neither is
   there. It downloads the packages and, once, the face model from Google.
5. Wait for "Installed. Two shortcuts are on your desktop: SecondLook and Gmail
   (SecondLook)." Press a key to close the window.

There is no `.exe` installer yet.

## Keys for AI replies (optional)

Double-click `set_keys.bat` and answer the prompts. Give either:

- an OpenAI key, or
- all three of an OpenAI-compatible provider's key, base URL (https) and model.

OpenAI is used when both are set. The keys are stored **unencrypted** in your
Windows user settings. Type them only into that window; never put one in a file
here or in a chat. Without a key you get three general replies.

## The test Gmail account

1. Make an ordinary @gmail.com account used for nothing else. A work or college
   account is not recognised as Gmail.
2. Double-click **Gmail (SecondLook)** on the desktop. Chrome opens with its
   own separate profile. Sign in to the test account.
3. In Gmail's settings set the language to **English** and the density to
   **Compact**.
4. Leave only **1 to 3 short mails** in the inbox. Send them from another
   account of your own.

Always open this Gmail through that shortcut (or `gmail.bat`). It starts Chrome
so that SecondLook can read the page.

## Check the laptop

Double-click `check.bat`, then within 5 seconds switch to the window you want
checked (for example a test mail open in "Gmail (SecondLook)"). It prints what
it could find, how long a scan took, whether the mail text was read and whether
the camera opens.

It also prints the **width of the screen** that Windows reports. Measure the lit
part of the screen from left to right with a ruler and compare. SecondLook uses
this width to work out where you look when your head has moved. If it is wrong,
head movement is corrected wrongly and the aim can get worse. There is no
setting for it yet, so please report both numbers if they differ by more than
1 cm. This has not been tried on Windows.

## First run

Double-click **SecondLook** on the desktop (or `run.bat`). Sit as you will sit
when using it, with light in front of you.

1. **Welcome:** long blink to start.
2. **Camera check:** face found, enough light, eyes visible. Long blink to
   continue.
3. **Setup game:** look at 13 dots, then one long blink and one widen. It is
   designed to take about 30 seconds. Keep your head still. If the dots make no
   sense together, it says so, and a long blink starts the dots again.
4. **Practice:** click a box, then reject one with a widen. After 20 seconds
   without success in a step you can skip it.

At later starts there is one box in the middle: look at it and long blink to
correct the aim.

**After this update you do setup once more.** The way SecondLook works out your
gaze has changed, and a setup saved by an older version is not used. The same
happens when you change to a screen of another size.

The camera should sit above the middle of the screen you use, as on most
laptops. The calculation assumes this.

## Using it

- A bar on the right edge has **Scroll up**, **Scroll down**, **Back**,
  **Right click**, **Pause** and **Settings**.
- Scroll: long blink on Scroll up or down, then each long blink scrolls a step.
  Widen to leave.
- Pause: only Resume works.
- After 2 misses the area zooms in. After 5 misses in a row one box appears to
  correct the aim.
- A long blink on a text box opens an on-screen keyboard.
- Before a button, link or menu item with a word such as send, delete or pay in
  its name, a card asks for a second long blink on **Yes**. Widen to cancel. It
  cancels itself after 5 seconds.
- Reply in Gmail: long blink on Gmail's **Reply**, pick one of three replies
  (or **Write my own**), check the draft, then **Done**. SecondLook types it
  into Gmail as a draft. Its own screens have no Send button.
- Settings (usable with eyes): blink length, widen strength, glow colour, glow
  size, AI replies, Start with Windows, Redo setup.

## Files to double-click

| File | What it does |
|---|---|
| `run.bat` | SecondLook with the webcam |
| `run_dev.bat` | Developer mode: mouse = gaze, B = long blink, W = widen |
| `gmail.bat` | The same as the Gmail shortcut |
| `check.bat` | What works on this laptop |
| `gaze_check.bat` | How far off the gaze is (set up first; quit SecondLook first) |
| `report.bat` | Counts from your past runs: eye actions, widens, corrections, drafts |
| `set_keys.bat` | Save the AI keys |
| `install.bat` | Install, or repair an installation |

`run.bat`, `run_dev.bat` and the desktop shortcut keep their console window
minimised, so that it does not cover the desktop icons. Leave it there: closing
it ends SecondLook. While developer mode runs, B and W are taken system-wide, so
they cannot be typed in other programs.

`check.bat --save` also writes a file with **text from your screen** into the
data folder. Do not share it; delete it when done.

## Quit, and the Helper button

A helper with a mouse can:

- click the SecondLook icon (an eye) near the clock, or
- on any full screen of SecondLook, press **Helper** in the top right corner.

Both open the same menu: **Open settings**, **Pause** or **Resume**, **Redo
setup**, **Quit**. Windows may hide the icon behind the **^** arrow near the
clock; drag it onto the taskbar so that it stays in view.

The Helper button cannot be used by eye, and there is no eye-operated Quit: one
false blink would leave the user with no control.

## What leaves the laptop

- **Camera pictures do not.** They are processed on the laptop and not saved.
- **AI replies:** the text of the open mail (not its subject; at most 6000
  characters) goes to the AI provider you set up. When you ask for new replies,
  the ones already offered go too. A notice names the provider and asks before
  the first time. You can answer "No, write my own", or switch AI replies off in
  Settings. SecondLook does not save or log the mail text.
- **Installing** downloads Python packages, and the face model from Google.
- **Gmail** is ordinary Gmail in Chrome.

Kept on the laptop, in `%LOCALAPPDATA%\SecondLook`: settings, calibration
(numbers only), counts of eye actions (names and numbers only), an error log,
the face model and the Chrome profile with the test account signed in.

## Remove it

1. If you turned on **Start with Windows**, turn it off in Settings.
2. Quit SecondLook and close the "Gmail (SecondLook)" window.
3. Delete the two desktop shortcuts.
4. Delete the SecondLook folder you unzipped.
5. Press Windows + R, type `%LOCALAPPDATA%` and delete the `SecondLook` folder.
6. If you saved keys: search the Start menu for "Edit environment variables for
   your account" and delete `OPENAI_API_KEY`, `OPENAI_MODEL`,
   `INFERENCE_API_KEY`, `INFERENCE_BASE_URL` and `INFERENCE_MODEL`.

Python stays installed; remove it from Windows settings if you want.

## Known limits

**Eyes and aim**
- Webcam gaze is rough: about 2.4 to 4.5 cm in one study
  (arxiv.org/pdf/2611.04946). Small, closely packed targets are hard.
- Lighting and glasses affect it. A turned head pauses blink and widen detection.
- SecondLook now measures where your head is and corrects for it. In simulations
  this helped; **it has not been tried on a real face**, so nobody knows yet
  whether the aim is better. It depends on the right screen width (see
  `check.bat`) and on a camera above the middle of the screen. Small head turns
  are probably corrected only in part.
- "You moved" shows only after a large change, because smaller ones are
  calculated.
- Setup leaves out one or two dots that do not fit the others. It does not tell
  you.
- Setup can be refused when the dots make no sense together. You can only try
  again or ask a helper to quit; the earlier setup is kept for the next start.
- Accidental blinks and widens can happen. Widening often can tire the eyes.
- A weak widen may be hard to detect; setup warns about it.
- Learning keeps one small correction from your last 20 clicks on small targets.
  Redoing setup starts again, and so does the one-box correction.

**What it can control**
- The main screen only. The lock screen and administrator prompts probably
  cannot be controlled; input blocked by Windows fails without a message.
- The pointer jumps to the target for a moment at each click.
- Targets under the side bar cannot glow. While zoomed, the side bar cannot
  glow. With a right-click menu open, only its items glow.
- A click is refused if the screen was not read in the last 2.5 seconds. If the
  screen changes just before a blink, the click can land on the wrong thing.
- The extra "Yes" works on English words only. A risky button with no name, or
  only a picture, is not recognised. List rows and icons are not checked.
- A Gmail inbox row is one target: to star or delete a mail, open it first.
- The keyboard has no Enter key (only Rename ends with Enter). Its suggested
  words come from a small built-in English list.

**Gmail and replies**
- Gmail is recognised by "- Gmail" in the window title, in English, for an
  ordinary account. Otherwise Reply is just an ordinary click.
- If the mail cannot be read you get general replies.
- The newest open mail in a thread is the one used.
- An old draft that already shows "Draft saved" may be taken as confirmation of
  the new one. Check the draft.
- If another screen is opened while replies are being written, they appear on
  top of it when they arrive.

**App**
- While a full screen shows, the taskbar and tray icon are covered; use Helper.
- The minimised window still has a taskbar button. A start problem can show two
  message boxes.
- After an unexpected error SecondLook stops, so that the mouse and keyboard
  stay usable. If this happens while starting with Windows there may be no
  message.
- Start with Windows refuses a very long folder path, and does not notice if
  you disable it in Task Manager.
- Settings cannot be opened during setup.

**Numbers**
- `gaze_check.bat` does not do the one-box aim correction first, so it may read
  worse than normal use.
- `report.bat` counts developer-mode runs like real ones, does not count blinks
  that did nothing, and does not know how many people took part (add
  `--people N`).

## Where it stands

**Tested:** automated tests on Linux (218 passed at the last full run, before
the new gaze calculation and the tests for it and for these guides were added),
on a made-up desktop and inbox with
scripted eye events, and made-up AI and Gmail pages.

**Not tested:** Windows, the `.bat` files, a webcam, real eyes, real Chrome and
Gmail, a real AI service, 125% scaling.

**An earlier test script, not this app,** on the builder's own face and webcam
(one person only): blink and widen detection worked, with an occasional false
widen. The gaze cursor was fairly close for 5 to 10 seconds and then badly wrong
(average miss 199 px on 1920x1080). Since then the way the gaze is worked out
has been replaced. The new way was tested only in simulations.

## Related work

iPhone and iPad Eye Tracking (stare to click), Windows Eye Control (needs an eye
tracker), Chromebook Face control (head movement and face gestures), Glance (a
hackathon project: eyes, long blink, AI-suggested actions) and X2T (research:
gaze typing that learns from corrections). We found no earlier system where
widening your eyes means "no, next one" and also teaches the computer where
you're really looking.

## For development

Without Windows: `python -m secondlook --dev --fake` (a made-up desktop).

Tests: `pip install -r requirements-dev.txt`, then `python -m pytest -q` in this
folder.
