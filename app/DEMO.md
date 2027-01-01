# The five-minute demo

Open Gmail, read a mail, draft a reply, with the eyes only.

**This script has never been rehearsed: SecondLook has not been tried on
Windows or with a real camera.** Do the whole of it at home several times first.
If a step does not work there, change the script, not the claims.

## The day before

- Run `check.bat` twice: on the desktop, and with a test mail open.
- Do the script three times against a clock.
- Test Gmail account: ordinary @gmail.com, English, **Compact** density, **1 to
  3 mails**. Never your own mail on a projector.
- The demo mail is short and asks a simple question, for example "Can we meet
  on Friday at 4?", so that Reply is visible without scrolling. Put it at the
  top of the inbox.
- Delete old drafts in that account.
- Set Chrome's zoom in the "Gmail (SecondLook)" window to **125 to 150%**
  (Ctrl and +).
- Keys saved with `set_keys.bat`, if you want AI replies.
- Keep a copy of the clickable simulation page on the laptop (the last backup;
  it is not part of this download), and open it once without internet.

## Beforehand, at the venue

1. **Plug in** the laptop. Turn off sleep, notifications and other apps that
   use the camera.
2. **Light** in front of your face, not behind you.
3. **Sit** as you will sit for the whole demo, laptop where it will stay.
4. Join Wi-Fi. Have a phone hotspot ready.
5. Close every "Gmail (SecondLook)" window, so the demo can open it.
6. Start **SecondLook**, **redo setup on the spot** (Helper or tray menu,
   **Redo setup**), then check that the glow follows you.
7. Quit SecondLook (so the demo can start it), and leave the desktop clear with
   the two shortcuts visible.

## The script (5:00)

| Time | Do | Say |
|---|---|---|
| 0:00 | Nothing yet | "SecondLook lets someone who can move their eyes, but not use hands or voice, control a Windows laptop with an ordinary webcam. Some people with ALS, multiple sclerosis, brainstem stroke or cerebral palsy. Not everyone can blink or widen on purpose, so not everyone." |
| 0:30 | Start SecondLook with the mouse. Look at the box in the middle, long blink | "One look to correct the aim. The camera picture stays on this laptop." |
| 0:55 | Look around the desktop. Widen once | "Look, and it glows. Nothing happens by looking. Widen means: not that one." |
| 1:30 | Look at **Gmail (SecondLook)**, long blink | "A long blink is a click. Ordinary blinks are meant to do nothing." |
| 2:00 | Look at the test mail, long blink | "Reading the mail." |
| 2:30 | Look at Gmail's **Reply**, long blink. If the notice appears, blink **OK** | "Only the text of this mail goes to the AI, and it asks first." |
| 2:55 | Read the three replies. Look at one, long blink | "Three replies, or write my own with an eye keyboard." |
| 3:30 | On the draft, look at **Done (save draft)**, long blink | "A draft, not a sent mail." |
| 3:55 | Show the draft in Gmail. **Do not blink on Send** | "I send nothing here. A send button it recognises by name needs a second blink." |
| 4:15 | Blink **Pause** on the side bar, then talk | "We found no earlier system where widening your eyes means 'no, next one' and also teaches the computer where you're really looking." |
| 4:35 | Stop | "It is early: tested on one person at most, and webcam gaze is rough, so it uses big targets, next-one, zoom and learning." |

Adjust the last line to what you have really seen by then. "Tested" may only
mean what you did yourself.

To resume after Pause, long blink: only Resume can glow then.

While something is going wrong, say what it is. Widen, try again once, then move
down the list below. Do not spend more than 30 seconds on one step.

## If something fails

### The aim (gaze)

1. **One-dot fix:** widen 5 times in a row until the box appears (or quit and
   start SecondLook again, which shows it). Look at it, long blink.
2. **Full setup:** Helper or tray menu, **Redo setup**.
3. **Developer mode:** Quit, then `run_dev.bat`. Mouse = gaze, B = long blink,
   W = widen. **Say openly that the mouse now stands in for the eyes.**
4. **The simulation:** open your copy of the page and say it is a simulation
   with no camera.

### Wi-Fi

- Switch to the phone hotspot.
- Without internet Gmail will not load. If the mail is already open, Reply
  still gives general replies. Otherwise show the simulation and say why.

### AI

- The screen says **No AI: general replies** with the reason. Pick one and go
  on; say the AI service is not answering. **Try again** asks once more.
- Or blink **Write my own** and type a short word.

### SecondLook stops

- Read the message, then start it again. The mouse and keyboard work as usual
  after it stops.
- A second failure: go to developer mode or the simulation.

## If a question comes up

- Does it work for everyone? No. Blinking and widening on purpose are needed.
- How accurate is it? Webcam gaze is rough: about 2.4 to 4.5 cm in one study.
  Give your own `gaze_check.bat` number only if you measured it.
- Who tried it? Only what you have done. User research is desk research only.
- What is different from others? iPhone and iPad Eye Tracking is stare to
  click; Windows Eye Control needs an eye tracker; Chromebook Face control uses
  the head and face gestures; Glance uses eyes, long blink and AI suggestions.
