"""From Gmail's Reply button to a saved draft (plan section 5). Nothing is sent.

At most one of this flow's screens is open at a time. ``open_keyboard(text,
on_done, on_close)`` must show the keyboard and close it again itself before it
calls on_done(text) or on_close().
"""
from __future__ import annotations

import time
from collections.abc import Callable, Mapping

from ..contracts import Ctx, Screen, Target
from ..screens.consent import ConsentScreen
from ..screens.draft import DraftScreen
from ..screens.replies import RepliesScreen
from . import gmail, provider, suggest

GENERAL_REPLIES = ("Thank you for your message. I will reply soon.",
                   "Yes, that works for me.",
                   "Sorry, I cannot do that.")

SAVED_MESSAGE = "Draft saved"
TYPED_MESSAGE = "Typed into Gmail. Check that the draft was saved."
PROBLEMS = {
    gmail.NOT_GMAIL: "Gmail is not in front. Nothing was typed.",
    gmail.NO_REPLY: "Could not find Reply. Nothing was typed.",
    gmail.NO_FOCUS: "Could not reach the reply box. Nothing was typed.",
}


class ReplyFlow:
    def __init__(self, ctx: Ctx, open_keyboard: Callable,
                 env: Mapping[str, str] | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.ctx = ctx
        self.open_keyboard = open_keyboard
        self.env = env
        self.sleep = sleep
        self.clock = clock
        self.timeout = suggest.TIMEOUT_SECONDS
        self._screen: Screen | None = None
        self._working = False
        self._forget()

    def handles(self, target: Target) -> bool:
        return (target.role in ("button", "link") and target.name.strip() == "Reply"
                and gmail.is_gmail(self.ctx.desktop.snapshot()))

    def start(self) -> None:
        if self._working:
            return
        self._close()
        self._forget()
        self.ctx.log("reply_start")
        if not self.ctx.settings.ai:
            self._write("", back=None)
        else:
            self._read()

    # --- steps ----------------------------------------------------------------

    def _forget(self) -> None:
        self._mail = ""                 # kept in memory only, never logged
        self._earlier: list[str] = []
        self._replies: list[str] = []

    def _show(self, screen: Screen) -> None:
        self._close()
        self._screen = screen
        self.ctx.open(screen)

    def _close(self) -> None:
        if self._screen is not None:
            screen, self._screen = self._screen, None
            self.ctx.close(screen)

    def _leave(self) -> None:
        self._close()
        self._forget()

    def _background(self, message: str, work: Callable, done: Callable,
                    failed: Callable) -> None:
        """Hide our screens, work on another thread, then resume."""
        def finish(callback: Callable, value) -> None:
            self._working = False
            self.ctx.busy(None)
            callback(value)

        self._working = True
        self._close()
        self.ctx.busy(message)
        self.ctx.run(work, lambda result: finish(done, result),
                     lambda error: finish(failed, error))

    def _read(self) -> None:
        def done(page) -> None:
            self._mail = gmail.mail_text(page)
            if self._mail:
                self._ask()
            else:
                self._general("Could not read the mail.")

        self._background("Reading the mail", self.ctx.desktop.read_page, done,
                         lambda error: self._general("Could not read the mail."))

    def _ask(self) -> None:
        """Get replies for the mail already read, after consent."""
        choice = provider.choose(self.env)
        chosen = choice.provider
        if chosen is None:
            self._general(choice.reason)
        elif self.ctx.settings.consent.get(chosen.name):
            self._fetch(chosen, "Writing three replies")
        else:
            def agree() -> None:
                self.ctx.settings.consent[chosen.name] = True
                try:
                    self.ctx.settings.save()
                except OSError:
                    self.ctx.say("Could not save your choice.")
                self._fetch(chosen, "Writing three replies")

            consent = ConsentScreen(chosen.label, agree,
                                    lambda: self._write("", back=None))
            self._show(consent)

    def _fetch(self, chosen: provider.Provider, message: str) -> None:
        mail, earlier, timeout = self._mail, tuple(self._earlier), self.timeout

        def done(replies: list[str]) -> None:
            self._replies = list(replies)
            self._earlier += self._replies
            self._show_replies()

        def failed(error: Exception) -> None:
            self._general(str(error) if isinstance(error, suggest.SuggestError)
                          else "The AI service did not work.")

        self._background(message,
                         lambda: suggest.suggest(chosen, mail, earlier, timeout),
                         done, failed)

    def _show_replies(self) -> None:
        def more() -> None:
            choice = provider.choose(self.env)
            if choice.provider is None:
                self._general(choice.reason)
            else:
                self._fetch(choice.provider, "Writing three new replies")

        self._show(RepliesScreen(self._replies, self._draft,
                                 lambda: self._write("", back=self._show_replies),
                                 self._leave, on_more=more))

    def _general(self, reason: str) -> None:
        def retry() -> None:
            if self._mail:
                self._ask()
            else:
                self._read()

        self._show(RepliesScreen(GENERAL_REPLIES, self._draft,
                                 lambda: self._write("", back=lambda: self._general(reason)),
                                 self._leave, on_retry=retry, ai=False, note=reason))

    def _write(self, text: str, back: Callable[[], None] | None) -> None:
        """The keyboard. back shows what to return to if it is closed."""
        self._close()
        self.open_keyboard(text, self._draft, back or self._leave)

    def _draft(self, text: str) -> None:
        self._show(DraftScreen(text,
                               lambda: self._write(text, back=lambda: self._draft(text)),
                               lambda: self._save(text)))

    def _save(self, text: str) -> None:
        if not text.strip():
            self._leave()
            self.ctx.say("Nothing to save.")
            return
        desktop = self.ctx.desktop

        def done(result: str) -> None:
            if result in (gmail.SAVED, gmail.TYPED):
                self.ctx.log("draft_saved", confirmed=int(result == gmail.SAVED))
                self._forget()
                self.ctx.say(SAVED_MESSAGE if result == gmail.SAVED else TYPED_MESSAGE)
            else:
                self.ctx.say(PROBLEMS[result])
                self._draft(text)      # keep the words

        def failed(error: Exception) -> None:
            self.ctx.say("Something went wrong. Check the reply in Gmail.")
            self._draft(text)

        self._background("Adding your reply to Gmail",
                         lambda: gmail.insert_draft(desktop, text, self.sleep, self.clock),
                         done, failed)
