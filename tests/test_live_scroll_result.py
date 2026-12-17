"""A scroll's result carries the new screen list, and the words the Live
models use for scrolling are accepted."""

from freefall.live import agent as live_agent


def test_scroll_words_become_page_keys():
    f = live_agent._scroll_words
    assert f("scroll down") == "press pagedown"
    assert f("Scroll Up") == "press pageup"
    assert f("pagedown") == "press pagedown"
    assert f("press page up") == "press pageup"
    assert f("scroll #4 0 600") == "scroll #4 0 600"
    assert f("press down") == "press down"
    assert f('type "scroll down"') == 'type "scroll down"'


def test_only_scrolling_lines_ask_for_the_new_list():
    m = live_agent._SCROLL_LINE.match
    assert m("press pagedown") and m("press end") and m("scroll 10 10 0 600")
    assert not m("press tab") and not m("wait 1") and not m("press down") and not m("click #3")


def test_escaped_quotes_around_typed_text_are_read_as_quotes():
    def sub(line):
        return live_agent._ESCAPED_ONLY.sub(live_agent._unescape, line)

    assert sub('type \\"hello there\\"') == 'type "hello there"'
    assert sub('type "hello"') == 'type "hello"'
    assert sub('click #3') == 'click #3'
