"""The (in page) mark on list lines (resolve.LIST_PAGE_MARK, off by default)."""

from freefall.live import agent, resolve


def el(role, name, x, y, w=80, h=24, **more):
    return {"role": role, "title": name, "x": x, "y": y, "w": w, "h": h, **more}


def browser():
    return [
        el("AXButton", "Back", 10, 50),
        el("AXTextField", "Address and search bar", 120, 50, 600, 28, value="C:/tmp/page"),
        el("AXLink", "Manage favorites now", 300, 90, 140, 20),
        el("document", "JM Live Test Page", 0, 120, 1200, 600),
        el("AXTextField", "Your name", 20, 160, 200, 24),
        el("AXLink", "Jump to the end", 20, 200, 120, 20),
        el("AXButton", "Start", 10, 740),
    ]


def roles(elements):
    return {resolve.element_role(c) for c in elements}


def test_the_elements_read_as_the_roles_the_test_means():
    assert {"button", "link", "document"} <= roles(browser())


def test_off_by_default_and_the_list_reads_as_before():
    assert resolve.LIST_PAGE_MARK is False
    text, _ = resolve.ScreenList().build(browser())
    assert "(in page)" not in text
    assert "(in page)" not in agent.live_prompt("windows")
    assert agent.PAGE_LINE in agent.live_prompt("windows")


def test_on_marks_what_is_inside_the_page_and_nothing_else(monkeypatch):
    monkeypatch.setattr(resolve, "LIST_PAGE_MARK", True)
    text, entries = resolve.ScreenList().build(browser())
    marked = [line.split(" ", 1)[1] for line in text.splitlines() if line.endswith("(in page)")]
    assert [m.split(" ", 1)[1] for m in marked] == ['"Your name" (in page)', '"Jump to the end" (in page)']
    for line in text.splitlines():
        if "Manage favorites" in line or "Address and search" in line or "Start" in line or "document" in line:
            assert "(in page)" not in line
    # The mark is wording only: numbers and positions are the same either way.
    monkeypatch.setattr(resolve, "LIST_PAGE_MARK", False)
    _, plain = resolve.ScreenList().build(browser())
    assert {n: (e.key, e.x, e.y) for n, e in entries.items()} == {n: (e.key, e.x, e.y) for n, e in plain.items()}


def test_a_small_document_is_a_field_not_a_page(monkeypatch):
    monkeypatch.setattr(resolve, "LIST_PAGE_MARK", True)
    elements = [el("document", "Note", 0, 0, 150, 40), el("AXButton", "Send", 20, 10, 40, 20)]
    text, _ = resolve.ScreenList().build(elements)
    assert "(in page)" not in text


def test_the_prompt_points_at_the_mark_only_when_it_is_on(monkeypatch):
    monkeypatch.setattr(resolve, "LIST_PAGE_MARK", True)
    prompt = agent.live_prompt("windows")
    assert agent.PAGE_MARK_LINE in prompt and agent.PAGE_LINE not in prompt
