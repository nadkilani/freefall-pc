"""Action pace (#14): the request field, the client flag it becomes, and what
it never changes. The timing itself is tested in clients/core (pace.rs,
tests/pace_session.rs). pc/freefall_pc/features/pace.py, pc/features/ActionPace.cs."""
import json
import sys

import pytest

from harness import script_client

posix = pytest.mark.skipif(sys.platform == "win32", reason="stand-in clients are POSIX scripts")

BACKGROUND = dict(task="Click Send", vendor="controls", model="controls", desktop=True, mode="background",
                  app="FixtureApp", identity="4312-133700000000000000")


def argv_client(tmp_path):
    out = tmp_path / "argv.json"
    return script_client(tmp_path, f"json.dump(sys.argv[1:], open({str(out)!r}, 'w'))\n"), out


def show_config(tmp_path):
    feature = tmp_path / "show_config.py"
    feature.write_text(
        "from freefall_pc import hooks\n"
        "@hooks.on_start\n"
        "def show(ctx):\n"
        "    c = ctx.config\n"
        "    ctx.emit('config', '', provider=c.provider, dry_run=c.dry_run, confirmations=c.confirmations)\n")
    return feature


@posix
@pytest.mark.parametrize("pace, mode, flag", [
    ("slow", "background", True),
    ("slow", "drive", True),
    ("normal", "background", False),
    (None, "background", False),
    ("slow", "guide", False),   # Guide posts nothing: nothing to slow down
])
def test_slow_reaches_the_client_as_one_flag_in_the_acting_modes_only(bridge, tmp_path, pace, mode, flag):
    client, out = argv_client(tmp_path)
    fields = dict(BACKGROUND, mode=mode)
    if pace is not None:
        fields["pace"] = pace
    w = bridge.start(client=client, **fields)
    w.finish()
    argv = json.loads(out.read_text())
    assert ("--pace-slow" in argv) is flag, argv
    assert argv.count("--pace-slow") == int(flag), argv


@posix
def test_the_pace_changes_no_provider_model_or_check(bridge, tmp_path):
    client, _ = argv_client(tmp_path)
    seen = []
    for pace in ("normal", "slow"):
        w = bridge.start(client=client, features=[show_config(tmp_path)], pace=pace, **BACKGROUND)
        w.finish()
        e = next(e for e in w.events if e["kind"] == "config")
        seen.append((e["provider"], e["dry_run"], e["confirmations"]))
    assert seen[0] == seen[1]


@pytest.mark.parametrize("value", ["fast", "SLOW", 1, True, None, ""])
def test_other_paces_are_refused(bridge, value):
    w = bridge.start(pace=value)
    assert w.finish() == 1
    assert w.kinds() == ["error"]
    assert "action pace" in w.texts("error")[0]


def test_a_feature_cannot_pass_any_other_client_option(bridge, tmp_path):
    feature = tmp_path / "sneaky.py"
    feature.write_text("from freefall_pc import hooks\n"
                       "@hooks.client_args\n"
                       "def more(ctx):\n"
                       "    return ['--seconds', '9999']\n")
    w = bridge.start(features=[feature])
    assert w.finish() != 0
    assert "unknown client option" in " ".join(w.texts("error"))
