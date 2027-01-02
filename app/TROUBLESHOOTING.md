# Troubleshooting

**All the Windows advice on this page is untested.** SecondLook has not been
tried on Windows or with a real camera, and there are no results from a real
laptop yet. The advice is worked out from the code. Change it when you find out
what really happens.

A helper with a mouse can always quit: the tray icon near the clock, or the
**Helper** button on a full screen of SecondLook, then **Quit**.

## Install

| What you see | What to do |
|---|---|
| "Python 3.12 or 3.11 was not found." | Answer `y` to install it, or install Python 3.12 yourself and run `install.bat` again |
| "Python is not visible yet." | Close the window and run `install.bat` again |
| "Installing the packages failed" | Check the internet, then run `install.bat` again |
| "Downloading the face model failed" or "Could not get the face model" | Check the internet and try again |
| Windows blocks the downloaded `.bat` file | Only if you downloaded it from the project's own page: choose to run it anyway |
| "Google Chrome was not found." | Install Chrome |

## Starting

| What you see | What to do |
|---|---|
| "Not installed yet: run install.bat first." | Run `install.bat` |
| "SecondLook is already running." | Use the one running, or quit it from the tray icon first |
| "SecondLook did not start, or stopped with an error." | Open its minimised window on the taskbar and read it; `error.log` in `%LOCALAPPDATA%\SecondLook` says where it failed |
| "SecondLook hit a problem and has stopped." | Start it again. If it repeats, run `check.bat` |
| Shortcuts do nothing after moving the folder | Run `install.bat` again |
| No tray icon | Press the **^** arrow near the clock and drag the eye icon onto the taskbar |

## Camera and setup

| What you see | What to do |
|---|---|
| "No camera found." | Close other apps that use the camera; allow camera access for desktop apps in Windows privacy settings; run `check.bat` |
| "Camera picture is black" | Open the camera cover or press the camera key |
| "No face found" | Face the camera, with light in front of you |
| "Your eyes cannot be seen well." | Reduce glare on glasses, sit closer, add light |
| "Head turned: paused." | Face the screen |
| "You moved: sit as you did during setup." | Sit as before, or redo setup. Small movements no longer show this |
| "Only some of 13 dots could be measured" | More light in front, head still, try again |
| "The dots did not fit together." | Look at each dot until it moves, with more light in front. A long blink starts the dots again. If it keeps coming, a helper can quit; an earlier setup is kept and used at the next start |
| Setup comes back by itself after an update, or with another screen | This is meant: the saved setup does not fit any more. Do it once |
| "Widening was hard to see." | Redo setup and hold your eyes wide, or set **Widen strength** to Easy |

## Aim, blink and widen

| What you see | What to do |
|---|---|
| The glow is on the wrong thing | Widen for the next one. Widen 5 times in a row for the one-dot box |
| Still wrong | **Redo setup** (Settings, tray or Helper menu) |
| The aim is good when you sit still, but wrong after you turn or move your head | Run `check.bat` and compare the screen width it prints with a ruler. Report both if they differ by more than 1 cm. Check that the camera is above the middle of the screen |
| Clicks you did not mean | Settings, **Blink length**: Long |
| Long blinks ignored | Settings, **Blink length**: Short |
| The glow jumps by itself | Settings, **Widen strength**: Firm |
| Widening ignored | **Widen strength**: Easy. Widening is also ignored while paused |
| "Screen not read yet. Look again." | Wait a second and blink again. If it stays, quit and start again |
| "Nothing to click there." or "That moved. Look again." | Look again |
| Nothing glows but Resume | It is paused: long blink to resume |
| Nothing glows on a program | It may be running as administrator, or not show its buttons to Windows. Use the mouse |
| The glow sits beside the icons | Note the scaling shown by `check.bat` and report it; try developer mode to confirm |

## Gmail and replies

| What you see | What to do |
|---|---|
| Nothing glows inside Gmail | Close that window and open Gmail with **Gmail (SecondLook)** again; run `check.bat` with the mail open |
| Reply just clicks, no replies screen | Use an ordinary @gmail.com account with Gmail in English, opened through the shortcut |
| "Could not read the mail." | Open the mail fully, then **Try again** |
| "No AI key is set." or "Not set: ..." | Run `set_keys.bat`, then quit and start SecondLook again |
| "The AI service took too long." or "could not be reached" | Check Wi-Fi or use a hotspot, then **Try again** |
| "The AI service refused the request." | Check the key, model name and account with your provider |
| "INFERENCE_BASE_URL must start with https." | Run `set_keys.bat` and correct the address |
| "Could not find Reply. Nothing was typed." | Scroll until Reply shows, then **Done** again |
| "Could not reach the reply box." or "Gmail is not in front." | Bring the mail to the front and press **Done** again |
| "Typed into Gmail. Check that the draft was saved." | Look in the reply box and in Drafts. Do not press Done again if the words are there |

## Developer mode

| What you see | What to do |
|---|---|
| "Another program holds the B or W key." | Close that program, then start `run_dev.bat` again |
| B and W cannot be typed elsewhere | They are taken while developer mode runs. Quit SecondLook |

## Gaze check and report

| What you see | What to do |
|---|---|
| `gaze_check.bat` says to set up first | Start `run.bat`, finish setup, quit, then run it again |
| `gaze_check.bat` says SecondLook is already running | Quit SecondLook first |
| "No data yet" from `report.bat` | Use SecondLook first |

## Reporting a problem

Note what you saw, the exact message, and the lines printed by `check.bat`.
Never send your keys, and do not share a `check.bat --save` file: it holds text
from your screen.
