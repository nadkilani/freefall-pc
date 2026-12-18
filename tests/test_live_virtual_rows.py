"""LIST_OUT_OF_VIEW and lists that make their rows only when scrolled to
(File Explorer's): a click on a named row that is neither on screen nor
listed out of view looks for it in the app's lists (ax.query `find_item`),
and clicks it where it shows once scrolled into view. Off, or with the row
on screen, the client is never asked."""

import asyncio
import functools
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.elements import AxAnswer
from freefall.live import resolve
from freefall.live.agent import OUT_OF_VIEW_LINE, LiveAgent, live_prompt
from freefall.live.fake import FakeLiveBackend
from freefall.live.resolve import Resolver, pick_item, weak_row
from freefall.server.session import FIND_ITEM_WAIT_S, Session
from freefall.types import Frame


def el(role, title, x, y, w=300, h=24, **more):
    return dict(role=role, title=title, x=x, y=y, w=w, h=h, **more)


NAMES = [f"jm-file-{i:03d}.txt" for i in range(150)]
# What File Explorer shows of a folder of 150 files: the first 20 rows, and
# nothing of the rest in its tree.
SHOWN = [el("row", n, 40, 100 + 30 * i) for i, n in enumerate(NAMES[:20])]
BUTTONS = [el("button", "Back", 10, 40, 40, 24), el("button", "New folder", 60, 40, 90, 24)]


def answer(shown, hidden=()):
    out = AxAnswer(dict(e) for e in shown)
    out.out_of_view = tuple(dict(e) for e in hidden)
    return out


@pytest.fixture
def switch(monkeypatch):
    def turn(on: bool):
        monkeypatch.setattr(resolve, "LIST_OUT_OF_VIEW", on)

    return turn


def _jpeg(w=1280, h=831):
    buf = BytesIO()
    Image.new("RGB", (w, h), "black").save(buf, "JPEG")
    return buf.getvalue()


def in_list(names, at=(40, 500)):
    """A client whose app has a virtualized list of `names`: an exact name
    is made and scrolled to `at`; any other answers the names walked."""

    def find(name):
        if name in names:
            out = answer([*SHOWN, el("row", name, *at)])
            out.revealed = el("row", name, *at)
            return out
        out = answer(SHOWN)
        out.reveal_error = "no item named that in the app's lists: nothing was clicked"
        out.item_names = tuple(names)
        return out

    return find


def agent(shown, *, find=None, mode="drive"):
    """A Live agent whose client answers ax.query with `shown` (nothing out
    of view) and `find_item` with `find(name)`; every call to the client
    is logged in order."""
    log = []

    async def ax_query():
        log.append("query")
        return answer(shown)

    async def ax_out_of_view():
        log.append("query+out_of_view")
        return answer(shown)

    async def ax_reveal(c):
        pytest.fail("nothing is listed out of view here")

    async def ax_find_item(name):
        log.append(("find", name))
        if find is None:
            pytest.fail("no lookup in the app's lists here")
        return find(name)

    async def act(lines, rects=None):
        log.append(("act", list(lines)))
        return [f"{line} (ok)" for line in lines]

    @contextmanager
    def live_turn():
        yield True

    ring = FrameRing()
    clock = SessionClock()
    ring.push(Frame(_jpeg(), 1280, 831, clock.now()))
    session = SimpleNamespace(
        ring=ring,
        clock=clock,
        live_act=AsyncMock(side_effect=act),
        live_turn=live_turn,
        emit=AsyncMock(),
        frames_held=None,
        mode=mode,
    )
    resolver = Resolver(
        ax_query,
        None,
        ring.newest,
        ring=ring,
        ax_out_of_view=ax_out_of_view,
        ax_reveal=ax_reveal,
        ax_find_item=ax_find_item,
    )
    return LiveAgent(session, FakeLiveBackend(), resolver, None), log


def acts(log):
    return [x for x in log if isinstance(x, tuple)]


def run_act(a, lines, *, frame_after=True):
    async def run():
        await a.refresh_list()
        if frame_after:
            a.s.ring.push(Frame(_jpeg(), 1280, 831, a.s.clock.now()))  # the frame after the scroll
        return await a.tool_act(lines)

    return asyncio.run(run())


# ---------------------------------------------------------------- not asked


def test_off_nothing_is_looked_up_and_the_prompt_is_as_before(switch):
    switch(False)
    a, log = agent(SHOWN, find=None)
    run_act(a, ['click @"jm-file-140.txt"', 'double @"quarterly report.docx"'])
    assert not any(x[0] == "find" for x in acts(log))
    assert "query+out_of_view" not in log
    assert OUT_OF_VIEW_LINE not in live_prompt("windows")
    assert not a.resolver.finds_items


def test_on_a_row_on_screen_is_clicked_without_a_lookup(switch):
    switch(True)
    a, log = agent([*BUTTONS, *SHOWN], find=None)
    result = run_act(a, ['click @"jm-file-005.txt"', 'double @"jm-file-007.txt"', 'click @"New folder"'])
    assert result["ok"] is True, result
    assert acts(log) == [("act", ["click 190 262"]), ("act", ["double 190 322"]), ("act", ["click 105 52"])]
    # find never scrolls: no lookup either.
    found = asyncio.run(a.tool_find("jm-file-140.txt"))
    assert not any(x[0] == "find" for x in acts(log)), found


def test_on_the_prompt_says_a_named_row_can_be_clicked_by_name(switch):
    switch(True)
    p = live_prompt("windows", out_of_view=True)
    assert 'click @"name"' in OUT_OF_VIEW_LINE and 'double @"name"' in OUT_OF_VIEW_LINE
    assert "scrolled away" in OUT_OF_VIEW_LINE and OUT_OF_VIEW_LINE in p
    assert "press pagedown (or pageup)" in p
    assert "\u2014" not in OUT_OF_VIEW_LINE and "!" not in OUT_OF_VIEW_LINE


# ------------------------------------------------------------- looked for


def test_a_named_row_far_below_is_found_revealed_and_clicked_where_it_shows(switch):
    switch(True)
    a, log = agent(SHOWN, find=in_list(NAMES, at=(40, 500)))
    result = run_act(a, ['click @"jm-file-140.txt"'])
    assert result["ok"] is True, result
    # Rows that share some words show, but the name is asked for at once:
    # no AX retries before it, one lookup, then the click at the place
    # read after the scroll.
    assert acts(log) == [("find", "jm-file-140.txt"), ("act", ["click 190 512"])]
    assert a.item_lookups == 1 and a.items_found == 1


def test_double_on_a_name_no_row_shares_words_with_is_looked_for_after_the_retries(switch):
    switch(True)
    a, log = agent(BUTTONS, find=in_list(["Desktop", "Budget 2026.xlsx"], at=(40, 300)))
    result = run_act(a, ['double @"Budget 2026.xlsx"'])
    assert result["ok"] is True, result
    assert acts(log) == [("find", "Budget 2026.xlsx"), ("act", ["double 190 312"])]
    # The usual retries ran first: the lookup is where a miss is certain.
    assert log.count("query+out_of_view") >= 2


def test_a_partial_name_is_chosen_from_the_names_walked_then_asked_for_exactly(switch):
    switch(True)
    a, log = agent(SHOWN, find=in_list(NAMES, at=(40, 600)))
    result = run_act(a, ['click @"file 141"'])
    assert result["ok"] is True, result
    assert acts(log) == [("find", "file 141"), ("find", "jm-file-141.txt"), ("act", ["click 190 612"])]


def test_a_row_the_list_does_not_have_is_not_ok_and_nothing_is_clicked(switch):
    switch(True)
    a, log = agent(BUTTONS, find=in_list(NAMES))
    result = run_act(a, ['click @"quarterly report.docx"'])
    assert result["ok"] is False and "could not find 'quarterly report.docx' on screen" in result["error"]
    assert not any(x[0] == "act" for x in acts(log))
    assert acts(log) == [("find", "quarterly report.docx")]
    assert a.items_found == 0


def test_a_name_that_fits_many_rows_equally_is_never_a_guess(switch):
    switch(True)
    a, log = agent(SHOWN, find=in_list(NAMES))
    # "txt" is in every row: neither a row on screen nor one in the list.
    result = run_act(a, ['click @"zebra.txt"'])
    assert result["ok"] is False and "could not find" in result["error"], result
    assert not any(x[0] == "act" for x in acts(log))


def test_a_row_found_that_cannot_be_shown_is_not_ok(switch):
    switch(True)

    def fails(name):
        out = answer(SHOWN)
        out.reveal_error = "not in view after 8 tries: nothing was clicked"
        return out

    a, log = agent(SHOWN, find=fails)
    result = run_act(a, ['click @"jm-file-140.txt"'])
    assert result["ok"] is False
    assert "could not be brought into view from the app's list: not in view after 8 tries" in result["error"]
    assert not any(x[0] == "act" for x in acts(log))


def test_a_client_that_does_not_know_the_question_clicks_one_weak_row_and_never_one_of_many(switch):
    switch(True)
    # No revealed, no reveal_error, no item_names. One row fits in part and
    # no other fits as well: it is the row meant.
    one = [el("row", "beta notes", 40, 100), el("row", "alpha report", 40, 130), *BUTTONS]
    a, log = agent(one, find=lambda name: answer(one))
    result = run_act(a, ['click @"beta notes file"'])
    assert result["ok"] is True and acts(log)[-1] == ("act", ["click 190 112"]), result
    # Twenty rows each hold three of the four words: on a real File
    # Explorer the first of them was clicked for a file far below.
    a, log = agent(SHOWN, find=lambda name: answer(SHOWN))
    result = run_act(a, ['click @"jm-file-140.txt"'])
    assert result["ok"] is False and "20 rows on screen fit only in part" in result["error"], result
    assert not any(x[0] == "act" for x in acts(log))


def test_a_lookup_that_gives_nothing_says_why_and_no_row_is_guessed(switch):
    switch(True)
    cells = [el("field", "Name", 40, 100 + 30 * i, value=n[:-4]) for i, n in enumerate(NAMES[127:142])]
    a, log = agent(cells, find=lambda name: None)
    result = run_act(a, ['click @"file 075"'])
    assert result["ok"] is False, result
    assert "15 rows on screen fit only in part" in result["error"] and "the client gave no answer" in result["error"]
    assert not any(x[0] == "act" for x in acts(log))


@pytest.mark.parametrize("mode", ["dry-run", "guide"])
def test_modes_that_never_act_never_look_in_lists(switch, mode):
    switch(True)
    a, log = agent(BUTTONS, find=None, mode=mode)

    async def run():
        await a.refresh_list()
        return await a._resolve_line('click @"jm-file-140.txt"', reveal=True)

    line, err = asyncio.run(run())
    assert line is None and "could not find" in err
    assert not any(x[0] == "find" for x in acts(log))


# ---------------------------------------------------------------- matching


def test_pick_item_takes_the_same_name_or_one_clear_best():
    assert pick_item("JM-File-141.TXT", NAMES) == "jm-file-141.txt"
    assert pick_item("file 141", NAMES) == "jm-file-141.txt"
    assert pick_item("the budget file", ["Desktop", "budget.xlsx", "notes.txt"]) == "budget.xlsx"
    assert pick_item("budget", ["budget.xlsx", "budget 2.xlsx"]) is None, "two fit as well"
    assert pick_item("zebra.txt", NAMES) is None
    assert pick_item("second file", NAMES) is None
    assert pick_item("file 141", []) is None


def test_only_a_list_row_missing_some_words_is_a_weak_match():
    row = el("row", "jm-file-001.txt", 0, 0)
    assert weak_row("jm-file-140.txt", row)
    assert not weak_row("jm-file-001.txt", row)
    assert not weak_row("the second row", row)
    assert not weak_row("blue Save button", el("button", "Save", 0, 0))
    # File Explorer's details view: each row's name is a field's value.
    cell = el("field", "Name", 270, 171, value="jm-file-140.txt")
    assert weak_row("file 075", cell)  # one shared word: another file's cell
    assert not weak_row("file 140", cell) and not weak_row("jm-file-140.txt", cell)
    assert not weak_row("Name", cell) and not weak_row("Name field", cell)
    assert not weak_row("cheap flights", el("field", "Search", 0, 0, value="cheap flights to rome"))
    # A column header whose internal AutomationId or help text mentions "file"
    # must not mask a virtualized row when asking for "file 075".
    header_id = el("button", "Name", 400, 170, id="System.FileName")
    header_label = el("button", "Name", 400, 170, label="Sort by file name")
    assert weak_row("file 075", header_id)
    assert weak_row("file 075", header_label)
    from freefall.live.resolve import match_ax

    assert match_ax("file 075", [header_id, el("row", "jm-file-127", 400, 210)])[0]["title"] == "jm-file-127"
    assert match_ax("file 075", [header_id]) is None



# ---------------------------------------------------------------- the wire


def test_the_session_sends_find_item_and_reads_the_names():
    sent = []

    async def request(key, kind, timeout, **fields):
        sent.append((kind, timeout, fields))
        reply = {"elements": [dict(e) for e in SHOWN], "frame": [1280, 831]}
        if fields["find_item"] == "jm-file-140.txt":
            reply["revealed"] = el("row", "jm-file-140.txt", 40, 500)
        else:
            reply["reveal_error"] = "no item named that in the app's lists: nothing was clicked"
            reply["item_names"] = ["jm-file-141.txt", 7, "", "Desktop"]
        return reply

    s = SimpleNamespace(request=request, frame_guard=None)
    s._ax_reply = functools.partial(Session._ax_reply, s)

    async def run():
        return await Session.ax_find_item(s, "jm-file-140.txt"), await Session.ax_find_item(s, "file 141")

    found, missed = asyncio.run(run())
    kind, timeout, fields = sent[0]
    assert kind == "ax.query" and timeout == FIND_ITEM_WAIT_S
    assert fields["find_item"] == "jm-file-140.txt" and fields["out_of_view"] is True
    assert found.revealed["y"] == 500 and found.item_names is None and found.reveal_error is None
    assert missed.revealed is None and missed.item_names == ("jm-file-141.txt", "Desktop")
    assert "no item named that" in missed.reveal_error
