"""Find a moment in a video (#16): pc/freefall_pc/features/video_search.py.

The search runs here against a simulated player: a 60 second clip in which a
dialog is visible only from 0:24 to 0:28, whose accessibility table has a
timeline slider, the position and duration as text and a Play/Pause button.
The controller's lines are applied to the player the way the client would
apply them; the model answers from the player's real position. What needs a
real player on Windows (its accessibility names, how a click on its timeline
seeks) is not checked here."""
import asyncio

import pytest

from freefall_pc import model_calls
from freefall_pc.features import video_search as vs

WIDTH, HEIGHT = 1000, 600
SLIDER = dict(x=100, y=500, w=803, h=20)


class Clip:
    def __init__(self, duration=60, position=10, playing=True, visible=(24, 28), timeline=True):
        self.duration, self.position, self.playing = duration, position, playing
        self.visible, self.timeline = visible, timeline
        self.seq = 0
        self.done = None
        self.clicks = 0

    def table(self):
        self.seq += 1
        els = [dict(n=4, role="button", title="Pause" if self.playing else "Play", x=480, y=540, w=40, h=30)]
        if self.timeline:
            els += [dict(n=1, role="slider", title="Seek", **SLIDER),
                    dict(n=2, role="text", title=vs.clock(self.position), x=40, y=500, w=50, h=20),
                    dict(n=3, role="text", title=vs.clock(self.duration), x=910, y=500, w=50, h=20)]
        return {"table": "t%d" % self.seq, "frame_seq": self.seq, "frame": [WIDTH, HEIGHT], "elements": els}

    def apply(self, text, space="pixels"):
        for line in text.splitlines():
            verb, *args = line.split(" ", 1)
            if verb == "click":
                x, y = (int(v) for v in args[0].split())
                if space == vs.NORM1000:
                    x, y = x * WIDTH / 1000, y * HEIGHT / 1000
                assert SLIDER["y"] <= y <= SLIDER["y"] + SLIDER["h"], line
                frac = (x - SLIDER["x"] - 1) / (SLIDER["w"] - 3)
                assert 0 <= frac <= 1, line
                self.position = round(frac * self.duration)    # the player shows whole seconds
                self.clicks += 1
            elif verb == "press":
                assert args == ["#4"], line
                self.playing = not self.playing
            elif verb == "done":
                self.done = args[0].strip('"')
            else:
                assert verb in ("wait", "say"), line


class Model:
    """Answers from what the clip shows at its current position."""

    def __init__(self, clip, space="pixels", answer=None, fail_after=None):
        self.clip, self.coordinate_space, self.answer = clip, space, answer
        self.requests, self.fail_after = 0, fail_after

    async def request(self, messages, images=(), max_tokens=800):
        assert len(images) == 1    # one frame per question
        if self.fail_after is not None and self.requests >= self.fail_after:
            raise model_calls.LimitReached("limit")
        self.requests += 1
        lo, hi = self.clip.visible
        if self.answer is not None:
            yield self.answer
        elif lo <= self.clip.position <= hi:
            yield "Yes, the settings dialog is open."
        else:
            yield "no - only the video"


class Ctx:
    def __init__(self):
        self.stopping = False
        self.state = {}
        self.emitted = []

    def emit(self, kind, text="", **fields):
        self.emitted.append(dict(kind=kind, text=text, **fields))


def run(clip, model, spec, stop_after=None, turns=40):
    ctx = Ctx()
    c = vs.Controller(ctx, spec)
    texts = []

    async def go():
        for i in range(turns):
            if stop_after is not None and i == stop_after:
                ctx.stopping = True
            c.table_message(clip.table())
            text = await c.turn(model, [object()])
            texts.append(text)
            if not text:
                return
            clip.apply(text, model.coordinate_space)
            if clip.done is not None:
                return
    asyncio.run(go())
    return ctx, c, texts


def test_finds_the_first_moment_and_leaves_the_video_paused_there():
    clip = Clip()
    model = Model(clip)
    ctx, c, _ = run(clip, model, {"what": "the settings dialog", "from": None, "to": None})
    assert clip.done is not None and clip.done.startswith("Found at 0:2"), clip.done
    assert 24 <= clip.position <= 28 and not clip.playing
    moment = [e for e in ctx.emitted if e["kind"] == "video_moment"]
    assert len(moment) == 1 and moment[0]["found"] is True and 24 <= moment[0]["at"] <= 28
    assert moment[0]["start"] == 10 and moment[0]["reason"] == "the settings dialog is open."
    # The start position was said before the first seek.
    assert ctx.emitted[0] == dict(kind="video_start", text="", start=10)
    assert model.requests <= vs.MAX_FRAMES and clip.clicks <= vs.MAX_FRAMES + 2


def test_a_selected_range_finds_a_short_moment_in_a_long_video():
    clip = Clip(duration=3600, position=600, visible=(1824, 1828))
    model = Model(clip)
    run(clip, model, {"what": "the settings dialog", "from": 1800, "to": 1840})
    assert clip.done.startswith("Found at 30:2"), clip.done
    assert 1824 <= clip.position <= 1828


def test_no_match_restores_the_position_and_playback():
    clip = Clip()
    model = Model(clip, answer="no")
    ctx, _, _ = run(clip, model, {"what": "a purple elephant"})
    assert clip.done == "No reliable match. The video is back at 0:10."
    assert clip.position == 10 and clip.playing is True
    assert [e["found"] for e in ctx.emitted if e["kind"] == "video_moment"] == [False]
    assert model.requests <= vs.MAX_FRAMES


def test_unsure_answers_are_not_a_match():
    clip = Clip(playing=False)
    run(clip, Model(clip, answer="Unsure, it is blurry"), {"what": "the settings dialog"})
    assert clip.done.startswith("No reliable match") and clip.position == 10 and clip.playing is False


def test_stop_ends_the_search_at_once_without_more_steps():
    clip = Clip()
    model = Model(clip)
    _, c, texts = run(clip, model, {"what": "the settings dialog"}, stop_after=3)
    assert texts[-1] == "" and clip.done is None
    assert model.requests == 2


def test_the_usage_limit_ends_the_search_before_the_next_request():
    clip = Clip()
    model = Model(clip, fail_after=2)
    with pytest.raises(model_calls.LimitReached):
        run(clip, model, {"what": "the settings dialog"})
    assert model.requests == 2


def test_no_timeline_means_no_steps_that_act():
    clip = Clip(timeline=False)
    _, _, texts = run(clip, Model(clip), {"what": "x"})
    assert clip.done == "No timeline found. Nothing was changed."
    assert clip.clicks == 0 and clip.playing is True
    assert "press" not in texts[0] and "click" not in texts[0]


def test_jump_back_seeks_once():
    clip = Clip(position=27, playing=False)
    model = Model(clip, space=vs.NORM1000)
    run(clip, model, {"seek": 10})
    assert clip.done == "Moved to 0:10." and clip.position == 10 and model.requests == 0 and clip.clicks == 1


def test_a_range_outside_the_video_changes_nothing():
    clip = Clip()
    run(clip, Model(clip), {"what": "x", "from": 120, "to": 300})
    assert clip.done.startswith("The time range is outside") and clip.clicks == 0 and clip.playing


def test_reading_the_player():
    from freefall.elements import parse_table
    clip = Clip(position=83, duration=3723)
    p = vs.read_player(parse_table(clip.table()))
    assert (p.position, p.duration, p.slider["n"], p.toggle, p.playing) == (83, 3723, 1, 4, True)
    one = {"table": "a", "frame_seq": 1, "frame": [WIDTH, HEIGHT], "elements": [
        dict(n=1, role="slider", title="Seek slider", value="0:24 of 10:00", **SLIDER),
        dict(n=2, role="slider", title="Volume", x=10, y=10, w=900, h=10)]}
    p = vs.read_player(parse_table(one))
    assert (p.position, p.duration, p.slider["n"], p.playing) == (24, 600, 1, None)
    assert vs.read_player(parse_table({**one, "elements": one["elements"][1:]})) is None


def test_times_and_answers():
    assert vs.parse_clock("0:24") == 24 and vs.parse_clock("1:02:03") == 3723 and vs.parse_clock("10:5") is None
    assert vs.parse_clock("1:60") is None and vs.parse_clock("abc") is None and vs.parse_clock(None) is None
    assert vs.clock(24) == "0:24" and vs.clock(3723) == "1:02:03" and vs.clock(605.4) == "10:05"
    assert vs.verdict_of("YES. it is there") == ("yes", "it is there")
    assert vs.verdict_of('No "quoted" \\ text') == ("no", "quoted  text")
    assert vs.verdict_of("I think so") == ("unsure", "")


@pytest.mark.parametrize("fields", [dict(mode="dry-run"), dict(mode="guide", vendor="ollama", model="m"),
                                    dict(mode="dry-run", vendor="ollama", model="m", app="vlc", identity="1-2")])
def test_only_background_may_search(bridge, fields):
    w = bridge.start(video_search={"what": "the settings dialog"}, **fields)
    assert w.finish() == 1
    assert w.texts("error") == ["Searching a video moves it, so it runs only in Background with one app."]
    assert w.commands() == []


@pytest.mark.parametrize("spec", [{"what": ""}, {"what": "x", "from": 10, "to": 5}, {"what": "x", "extra": 1},
                                  {"seek": -1}, {"what": "x", "from": "1:30"}, "find it"])
def test_bad_searches_are_refused(spec):
    req = dict(mode="background", app="Microsoft.Media.Player", vendor="openai")
    with pytest.raises(ValueError):
        vs.check_search(spec, req)
    vs.check_search({"what": "the settings dialog", "from": 0, "to": 60}, req)
    vs.check_search({"seek": 10}, req)
