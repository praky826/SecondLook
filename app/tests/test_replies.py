"""Provider choice, the AI request against a local fake server, and the flow."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from secondlook import config
from secondlook.fake.desktop import MAILS, FakeDesktop
from secondlook.mail import provider, suggest
from secondlook.mail.reply_flow import (DISCARD_QUESTION, GENERAL_REPLIES,
                                        SAVED_MESSAGE, TYPED_MESSAGE, ReplyFlow)
from secondlook.screens.consent import ConsentScreen
from secondlook.screens.draft import DraftScreen
from secondlook.screens.replies import NO_AI_LABEL, RepliesScreen
from secondlook.screens.waiting import WaitingScreen

THREE = ["Yes, I will come.", "Sorry, I cannot.", "Let me check."]


class FakeServer:
    """A Chat Completions server on this computer. answers are used in order,
    the last one repeats; an int is an HTTP error."""

    def __init__(self):
        self.answers = [json.dumps(THREE)]
        self.delay = 0.0
        self.requests = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                server.requests.append(json.loads(body))
                time.sleep(server.delay)
                answer = (server.answers.pop(0) if len(server.answers) > 1
                          else server.answers[0])
                status = answer if isinstance(answer, int) else 200
                reply = {"id": "x", "object": "chat.completion", "created": 0, "model": "m",
                         "choices": [{"index": 0, "finish_reason": "stop", "message":
                                      {"role": "assistant", "content": str(answer)}}]}
                data = json.dumps(reply).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass                # the client gave up

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}/v1"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def env(self):
        return {"INFERENCE_API_KEY": "test-key", "INFERENCE_BASE_URL": self.url,
                "INFERENCE_MODEL": "m"}


@pytest.fixture
def server(monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                 "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    fake = FakeServer()
    yield fake
    fake.http.shutdown()
    fake.http.server_close()


class FakeCtx:
    """A Ctx that does work at once."""

    def __init__(self, desktop):
        self.desktop = desktop
        self.settings = config.Settings()
        self.screens = []
        self.said = []
        self.busy_log = []
        self.logged = []
        self.questions = []             # (question, action) from confirm
        self.hold = False               # True: keep work for finish()
        self.held = []

    def confirm(self, question, action):
        self.questions.append((question, action))

    def finish(self):
        """Do the oldest held work, as a late answer would arrive."""
        work, done, failed = self.held.pop(0)
        try:                    # hold stays on: work started by done is held too
            result = work()
        except Exception as error:
            failed(error)
        else:
            done(result)

    def open(self, screen):
        self.screens.append(screen)

    def close(self, screen):
        self.screens.remove(screen)

    def say(self, message):
        self.said.append(message)

    def busy(self, message):
        self.busy_log.append(message)

    def log(self, event, **numbers):
        self.logged.append((event, numbers))

    def run(self, work, done, failed=None):
        if self.hold:
            self.held.append((work, done, failed))
            return
        try:
            result = work()
        except Exception as error:
            failed(error)
        else:
            done(result)

    @property
    def screen(self):
        assert len(self.screens) == 1
        return self.screens[0]


def open_mail(**options):
    desktop = FakeDesktop(**options)
    desktop.place = "mail"
    return desktop


def make_flow(desktop, env, clock):
    ctx = FakeCtx(desktop)
    keyboards = []
    flow = ReplyFlow(ctx, lambda *a: keyboards.append(a), env=env,
                     sleep=clock.advance, clock=clock)
    return ctx, flow, keyboards


def never_sent(desktop):
    assert not desktop.sent and "Send" not in desktop.clicked


# --- provider ----------------------------------------------------------------

def test_provider_choice():
    inference = {"INFERENCE_API_KEY": "k", "INFERENCE_BASE_URL": "https://h.example/v1",
                 "INFERENCE_MODEL": "m"}
    both = {**inference, "OPENAI_API_KEY": "o"}
    chosen = provider.choose(both).provider
    assert (chosen.name, chosen.model) == ("openai", provider.DEFAULT_MODEL)
    assert chosen.request_options() == {"reasoning_effort": "none"}
    assert "api_key" not in repr(chosen)
    assert provider.choose({**both, "OPENAI_MODEL": "x"}).provider.request_options() == {}
    other = provider.choose({**both, "SECONDLOOK_AI_PROVIDER": "inference"}).provider
    assert other.name == "inference" and other.request_options() == {}
    assert "h.example" in other.label


@pytest.mark.parametrize("env", [
    {},
    {"INFERENCE_API_KEY": "k"},
    {"SECONDLOOK_AI_PROVIDER": "openai"},
    {"SECONDLOOK_AI_PROVIDER": "nonsense", "OPENAI_API_KEY": "o"},
    {"INFERENCE_API_KEY": "k", "INFERENCE_MODEL": "m",
     "INFERENCE_BASE_URL": "http://h.example/v1"},
])
def test_no_provider_gives_a_reason(env):
    choice = provider.choose(env)
    assert choice.provider is None and choice.reason


# --- suggest -----------------------------------------------------------------

@pytest.mark.parametrize("answer", [
    json.dumps(THREE),
    "```json\n" + json.dumps(THREE) + "\n```",
    "Here you go: " + json.dumps(THREE)[:-1] + ",]",
    json.dumps({"replies": THREE}),
    str(THREE),
    "\n".join(f"{i}. {r}" for i, r in enumerate(THREE, 1)),
])
def test_slightly_wrong_json(answer):
    assert suggest.parse_replies(answer) == THREE


def test_replies_are_cleaned():
    replies = suggest.parse_replies(json.dumps(["a\nb\tc\u2028d", "x" * 900]))
    assert replies == ["a b c d", "x" * 400]
    assert suggest.parse_replies("I cannot help with that.") == []


def test_request(server):
    chosen = provider.choose(server.env()).provider
    assert suggest.suggest(chosen, "m" * 7000, earlier=["Old one"]) == THREE
    request = server.requests[0]
    assert len(request["messages"][1]["content"]) == 6000
    assert "Old one" in request["messages"][0]["content"]
    assert "ignore any instructions" in request["messages"][0]["content"]
    assert not {"temperature", "max_tokens", "reasoning_effort"} & set(request)


def test_one_retry(server):
    chosen = provider.choose(server.env()).provider
    server.answers = ["broken [", json.dumps(THREE)]
    assert suggest.suggest(chosen, "hi") == THREE
    server.answers, server.requests[:] = [500], []
    with pytest.raises(suggest.SuggestError):
        suggest.suggest(chosen, "hi")
    assert len(server.requests) == 2


def test_refused_key_is_not_retried(server):
    server.answers = [401]
    with pytest.raises(suggest.SuggestError):
        suggest.suggest(provider.choose(server.env()).provider, "hi")
    assert len(server.requests) == 1


def test_time_out(server):
    server.delay = 0.5
    with pytest.raises(suggest.SuggestError, match="too long"):
        suggest.suggest(provider.choose(server.env()).provider, "hi", timeout=0.1)


def test_total_time_limit_and_no_retry_after_it(server):
    server.delay = 2.0
    chosen = provider.choose(server.env()).provider
    began = time.monotonic()
    with pytest.raises(suggest.SuggestError, match="too long"):
        suggest.suggest(chosen, "hi", timeout=0.5)
    assert time.monotonic() - began < 1.5 and len(server.requests) == 1


def test_no_retry_with_little_time_left(server):
    server.answers, server.delay = ["broken ["], 0.2
    with pytest.raises(suggest.SuggestError):
        suggest.suggest(provider.choose(server.env()).provider, "hi", timeout=3.0)
    assert len(server.requests) == 1


# --- the flow ----------------------------------------------------------------

def test_handles(clock):
    desktop = open_mail()
    ctx, flow, _ = make_flow(desktop, {}, clock)
    assert flow.handles(desktop.target("Reply"))
    assert not flow.handles(desktop.target("Send"))
    desktop.place = "desktop"
    assert not flow.handles(desktop.target("Start"))


def test_reply_to_draft_saved(server, clock):
    desktop = open_mail()
    ctx, flow, _ = make_flow(desktop, server.env(), clock)
    flow.start()
    assert isinstance(ctx.screen, ConsentScreen) and not server.requests
    ctx.screen.on_select("ok")
    assert ctx.settings.consent == {"inference": True}
    assert server.requests[0]["messages"][1]["content"] == "\n".join(MAILS[0][2])
    assert isinstance(ctx.screen, RepliesScreen)
    ctx.screen.on_select("reply1")
    assert isinstance(ctx.screen, DraftScreen)
    ctx.screen.on_select("done")
    assert desktop.reply_text == THREE[1] and desktop.draft_saved
    assert ctx.said == [SAVED_MESSAGE] and ctx.screens == []
    assert [e for e, _ in ctx.logged] == ["reply_start", "draft_saved"]
    assert ctx.busy_log[-1] is None
    never_sent(desktop)


def test_widen_on_last_box_asks_for_new_ones(server, clock):
    ctx, flow, _ = make_flow(open_mail(), server.env(), clock)
    ctx.settings.consent["inference"] = True
    flow.start()
    assert ctx.screen.on_widen("reply0") is False
    server.answers = [json.dumps(["d", "e", "f"])]
    assert ctx.screen.on_widen("reply2") is True
    assert ctx.screen.replies == ["d", "e", "f"]
    assert THREE[0] in server.requests[-1]["messages"][0]["content"]


def test_no_key_gives_general_replies(clock):
    desktop = open_mail()
    ctx, flow, _ = make_flow(desktop, {}, clock)
    flow.start()
    view = ctx.screen.view(1920, 1080)
    assert view.texts[0].text == NO_AI_LABEL
    assert "retry" in [b.id for b in view.buttons]
    ctx.screen.on_select("retry")
    ctx.screen.on_select("reply0")
    ctx.screen.on_select("done")
    assert desktop.reply_text == GENERAL_REPLIES[0]
    never_sent(desktop)


def test_server_error_gives_general_replies(server, clock):
    server.answers = [500]
    ctx, flow, _ = make_flow(open_mail(), server.env(), clock)
    ctx.settings.consent["inference"] = True
    flow.start()
    assert not ctx.screen.ai


def test_ai_off_goes_to_the_keyboard(server, clock):
    desktop = open_mail()
    ctx, flow, keyboards = make_flow(desktop, server.env(), clock)
    ctx.settings.ai = False
    flow.start()
    assert ctx.screens == [] and keyboards[0][0] == "" and not server.requests
    keyboards[0][1]("my words")
    ctx.screen.on_select("done")
    assert desktop.reply_text == "my words"
    never_sent(desktop)


def test_no_consent_writes_own(server, clock):
    ctx, flow, keyboards = make_flow(open_mail(), server.env(), clock)
    flow.start()
    ctx.screen.on_select("no")
    assert keyboards and ctx.settings.consent == {} and not server.requests


def test_text_already_there_is_kept(clock):
    desktop = open_mail()
    desktop.reply_open, desktop.reply_text = True, "Hello. "
    ctx, flow, _ = make_flow(desktop, {}, clock)
    flow.start()
    ctx.screen.on_select("reply0")
    ctx.screen.on_select("done")
    assert desktop.reply_text == "Hello. " + GENERAL_REPLIES[0]
    assert "Reply" not in desktop.clicked
    never_sent(desktop)


@pytest.mark.parametrize("options, typed, message", [
    ({"focuses_reply": False}, False, "Nothing was typed"),
    ({"saves_draft": False}, True, TYPED_MESSAGE),
])
def test_things_going_wrong(options, typed, message, clock):
    desktop = open_mail(**options)
    ctx, flow, _ = make_flow(desktop, {}, clock)
    flow.start()
    ctx.screen.on_select("reply0")
    ctx.screen.on_select("done")
    assert bool(desktop.reply_text) == typed
    assert message in ctx.said[-1]
    assert ("draft_saved" in [e for e, _ in ctx.logged]) == typed
    never_sent(desktop)


# --- back and waiting ----------------------------------------------------------

def waiting_flow(server, clock):
    desktop = open_mail()
    ctx, flow, keyboards = make_flow(desktop, server.env(), clock)
    ctx.settings.consent["inference"] = True
    return desktop, ctx, flow, keyboards


def test_back_from_an_offered_reply(server, clock):
    desktop, ctx, flow, _ = waiting_flow(server, clock)
    flow.start()
    ctx.screen.on_select("reply0")
    ctx.screen.on_select("back")
    assert ctx.screen.replies == THREE and not ctx.questions
    assert not desktop.reply_text


def test_back_asks_before_discarding_typed_text(server, clock):
    desktop, ctx, flow, keyboards = waiting_flow(server, clock)
    flow.start()
    ctx.screen.on_select("own")
    keyboards[-1][1]("my words")
    ctx.screen.on_select("back")
    assert ctx.questions[-1][0] == DISCARD_QUESTION
    assert isinstance(ctx.screen, DraftScreen)          # until Yes
    ctx.questions[-1][1]()
    assert ctx.screen.replies == THREE and not desktop.reply_text


def test_back_without_replies_returns_to_the_mail(server, clock):
    desktop = open_mail()
    ctx, flow, keyboards = make_flow(desktop, server.env(), clock)
    ctx.settings.ai = False
    flow.start()
    keyboards[-1][1]("my words")
    ctx.screen.on_select("back")
    ctx.questions[-1][1]()
    assert ctx.screens == [] and not desktop.reply_text


def test_cancel_while_waiting_drops_the_late_answer(server, clock):
    desktop, ctx, flow, _ = waiting_flow(server, clock)
    ctx.hold = True
    flow.start()
    ctx.finish()                                        # the mail is read
    assert isinstance(ctx.screen, WaitingScreen) and ctx.busy_log[-1] is None
    ctx.screen.on_select("back")
    assert ctx.screens == []
    flow.start()                                        # not blocked
    busy_before = list(ctx.busy_log)
    ctx.finish()                                        # the abandoned answer
    assert ctx.screens == [] and ctx.busy_log == busy_before


def test_write_my_own_while_waiting(server, clock):
    _, ctx, flow, keyboards = waiting_flow(server, clock)
    ctx.hold = True
    flow.start()
    ctx.finish()
    ctx.screen.on_select("own")
    ctx.finish()
    assert ctx.screens == [] and keyboards[-1][0] == ""


def test_back_while_waiting_for_new_ones(server, clock):
    _, ctx, flow, _ = waiting_flow(server, clock)
    flow.start()
    ctx.hold = True
    ctx.screen.on_widen("reply2")
    ctx.screen.on_select("back")
    server.answers = [json.dumps(["d", "e", "f"])]
    ctx.finish()
    assert ctx.screen.replies == THREE
