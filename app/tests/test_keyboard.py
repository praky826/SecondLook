"""The eye keyboard, driven through on_select."""
import itertools

from secondlook.screens.keyboard import Keyboard, shown_text
from secondlook.screens.words import WORDS, suggest


class Ctx:
    def __init__(self, calls):
        self.calls = calls

    def close(self, screen):
        self.calls.append(("closed",))


def make(text=""):
    calls = []
    keyboard = Keyboard(text, lambda t: calls.append(("done", t)),
                        lambda: calls.append(("close",)))
    keyboard.on_open(Ctx(calls))
    return keyboard, calls


def buttons(keyboard):
    return keyboard.view(1920, 1080).buttons


def press(keyboard, label):
    """Select the key that shows label (suggestions are not keys)."""
    found = [b for b in buttons(keyboard)
             if b.label == label and not (b.id.startswith("s") and b.id[1:].isdigit())]
    assert found, f"no key {label!r}"
    keyboard.on_select(found[0].id)


def test_type_a_sentence_and_done():
    keyboard, calls = make()
    press(keyboard, "H")                    # Shift is on for a new sentence
    press(keyboard, "i")
    press(keyboard, ".")
    press(keyboard, "Space")
    press(keyboard, "O")
    press(keyboard, "k")
    press(keyboard, "Done")
    assert calls == [("closed",), ("done", "Hi. Ok")]


def test_suggestion_replaces_the_half_typed_word():
    keyboard, _ = make("See you tomo")
    first = buttons(keyboard)[0]
    assert first.label == "tomorrow"
    keyboard.on_select("s0")
    assert keyboard.text == "See you tomorrow "


def test_suggestion_at_the_start_is_capitalised():
    keyboard, _ = make()
    keyboard.on_select("s1")
    assert keyboard.text == "Yes "


def test_shift_lasts_one_letter():
    keyboard, _ = make("a ")
    assert not keyboard.shift
    press(keyboard, "Shift")
    press(keyboard, "B")
    press(keyboard, "c")
    assert keyboard.text == "a Bc"


def test_numbers_and_signs():
    keyboard, _ = make("at ")
    press(keyboard, "123")
    press(keyboard, "5")
    press(keyboard, "%")
    press(keyboard, "ABC")
    press(keyboard, "x")
    assert keyboard.text == "at 5%x"


def test_delete_removes_one_character():
    keyboard, _ = make("Hi")
    press(keyboard, "Delete")
    assert keyboard.text == "H"
    press(keyboard, "Delete")
    press(keyboard, "Delete")
    assert keyboard.text == "" and keyboard.shift


def test_close_only_closes():
    keyboard, calls = make("draft")
    press(keyboard, "Close")
    assert calls == [("closed",), ("close",)]


def test_long_text_shows_the_end():
    shown = shown_text("start " + "word " * 200 + "end")
    assert shown.startswith("…") and shown.endswith("end|")
    assert "start" not in shown


def test_words_and_suggestions():
    assert len(WORDS) >= 1000
    assert len({w.lower() for w in WORDS}) == len(WORDS)
    for text in ("", "I", "zzzq", "Thank ", "see you "):
        assert len(suggest(text)) == 3
    assert suggest("Thank ")[0] == "you"


def test_boxes_fit_the_screen_and_do_not_overlap():
    keyboard, _ = make("x " * 300)
    for numbers in (False, True):
        keyboard.numbers = numbers
        view = keyboard.view(1920, 1080)
        rects = [b.rect for b in view.buttons] + [t.rect for t in view.texts]
        for r in rects:
            assert r.x >= 0 and r.y >= 0 and r.right <= 1920.01 and r.bottom <= 1080.01
        for a, b in itertools.combinations(rects, 2):
            assert (a.right <= b.x or b.right <= a.x
                    or a.bottom <= b.y or b.bottom <= a.y)
