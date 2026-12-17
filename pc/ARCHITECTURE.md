# Freefall PC: how it fits together and how to add a feature

For engineers adding features. The user guide is [README.md](README.md); release gates are in [PLAN.md](../PLAN.md).

## Processes

```
FreefallPC.exe (WPF, pc/*.cs)            one per user session
  │ stdin: request line, then control lines {"op": ...}
  │ stdout: event lines {"kind": ..., "text": ...}       (stderr: diagnostics, never shown)
  ▼
runtime\python.exe -I -B bridge.py       one per task (pc/bridge.py + pc/freefall_pc)
  │ hosts the brain (src/freefall, Hub) on ws://127.0.0.1:<random>/v1/session
  │ starts the native client with a one-time token proof
  ▼
freefall-windows.exe                     one per task (clients/windows, clients/core)
     screen capture, UI Automation, input; Esc twice stops it
```

- The UI starts a new worker for every task and writes one JSON request line. The worker validates it (`freefall_pc/request.py`), builds the brain `Config`, starts the brain and the client, and prints event lines until the task ends.
- Only the worker gets the selected provider's key. It removes every `FREEFALL_*` variable and every provider key from its environment first. The client gets the task and the owner proofs, never a key.
- End of stdin means the UI is gone: the worker ends its client and exits at once. On Windows the worker also sits in a job object that kills the client with it.
- The worker sees every message between brain and client (`freefall_pc/activity.py`). Feature hooks run there.

## The control protocol

UI to worker, on stdin: the first line is the request, every later line is one JSON object `{"op": "<name>", ...}`. The worker ignores (and logs to stderr) unknown ops, malformed lines and handlers that fail.

Worker to UI, on stdout: one JSON object per line with `kind` and `text` and any other fields. The UI ignores kinds nobody registered.

Add a row when you add an op or a kind.

| Direction | Name | Fields | Meaning | Owner |
|---|---|---|---|---|
| UI to worker | `stop` | | Stop gracefully: the brain stops the task, the client ends, then `stopped`. The UI kills the worker if it has not exited 1.5 s later | core |
| worker to UI | `step` | `text` | A planned or performed command line | core |
| worker to UI | `summary` | `text` | The task's last note when it is done | core |
| worker to UI | `reply` | `text` | What the assistant said | core |
| worker to UI | `point` | `text`, `x`, `y` | A pointer on display 1, screen pixels | core |
| worker to UI | `error` | `text` | Something failed; shown as an Issue | core |
| worker to UI | `stopped` | `text` | The task was stopped (Stop, Esc twice) | core |
| worker to UI | `done` | `text` | The task finished | core |

Request fields today: `vendor model key task context instructions desktop mode app identity approved`. Any other field is refused unless a Python feature declares it with `hooks.request_field`.

## Adding a feature

One feature is one Python file and one C# file, both new:

- `pc/freefall_pc/features/<name>.py`: imported at worker startup in sorted name order.
- `pc/features/<Name>.cs`: a `partial class Desktop` part (plus your own classes). `Init_<Name>()` runs at startup; `Check_<Name>()` runs in the `--check` self-test.
- `pc/tests/test_<name>.py`: its tests.

### Python: `freefall_pc.hooks`

| Register | Signature | Use |
|---|---|---|
| `request_field(name, validate=None)` | `validate(value, req)` raises `ValueError` | Accept a request field. Runs after the core checks |
| `@on_config` | `fn(cfg, req)`, may return a new `Config` | Adjust the brain `Config`. Provider, dry run, confirmations, Drive, logs, notes, keys and the allowed lists cannot be weakened (`request.GUARDED`) |
| `@on_op("name")` | `fn(ctx, msg)`, sync or async | Handle a control line. `stop` is reserved |
| `@on_client_message(types)` | `fn(ctx, event)` | Client to brain. `types`: a type, a list, or nothing for all |
| `@on_brain_message(types)` | `fn(ctx, event)` | Brain to client |
| `@memory_lines` | `fn(ctx)` returns `str`, a list or `None` | Extra lines for the brain's memory text (not for Local commands) |
| `@on_start` | `fn(ctx)` | The request is accepted, before the client starts |
| `@on_end` | `fn(ctx, outcome)` | `"done"`, `"stopped"` or `"error"` |

A message hook returns `None` to pass the event on, `hooks.DROP` (or `[]`) to drop it, a dict to replace it, or a list of dicts to replace it with several (inject before or after). To hold a message, drop it, keep it in `ctx.state`, and send it later. Binary frames and the first `session.create` are never hooked. A hook that raises is logged and the message goes on unchanged, so a safety hook must not raise: catch and return `DROP`.

The context (`freefall_pc.context.TaskContext`): `ctx.request`, `ctx.config`, `ctx.state` (a dict; use your feature name as the key), `ctx.task_id`, `ctx.stopping`, `ctx.emit(kind, text, **fields)`, `ctx.send_to_brain(type, data)`, `ctx.send_to_client(type, data)` (returns an awaitable) and `ctx.stop()`.

Worked example, `pc/freefall_pc/features/step_limit.py`:

```python
"""Step limit: stop a task after N planned steps, and tell the UI how many ran."""
from freefall_pc import hooks


def check_limit(value, req):
    if type(value) is not int or not 1 <= value <= 200:
        raise ValueError("Choose a step limit from 1 to 200.")


hooks.request_field("step_limit", validate=check_limit)


@hooks.on_start
def start(ctx):
    ctx.state["step_limit"] = {"limit": ctx.request.get("step_limit"), "steps": 0}


@hooks.on_brain_message("computer.commands")
def count(ctx, event):
    s = ctx.state["step_limit"]
    s["steps"] += len(event["data"]["cmds"])
    ctx.emit("progress", f"{s['steps']} step" + ("" if s["steps"] == 1 else "s"), steps=s["steps"])
    if s["limit"] and s["steps"] > s["limit"]:
        ctx.stop()          # graceful: the brain stops the task, the UI gets `stopped`
        return hooks.DROP   # and this batch never reaches the client


@hooks.on_op("step_limit")
def change(ctx, msg):
    check_limit(msg.get("value"), ctx.request)
    ctx.state["step_limit"]["limit"] = msg["value"]
```

### C#: extension points on `Desktop`

All in `pc/Extensions.cs` unless noted. Call the `Add*` methods from your `Init_<Name>()`.

| Point | Signature | Use |
|---|---|---|
| Startup | `void Init_<Name>()` | Called once, in ordinal name order, after the window and settings load and before the settings page is built. An exception is shown as an Issue (fails `--check`) |
| Self-test | `Task Check_<Name>()` | Awaited in order at the end of `--check`. Throw to fail; the exception goes to check.log |
| Settings data | `public partial class Profile { public T Field; }` (pc/Profile.cs) | Saved with DPAPI in settings.dat. Public fields with defaults; old files keep the defaults |
| Settings page | `AddSettingsSection(title, order, build, load, save, validate)` | `Func<FrameworkElement> build`, `Action<Profile> load`, `Action<Profile> save`, `Func<string> validate` (an error or null). Core orders: provider 100, dictation 200, instructions 300, toggles 400 to 420 |
| Request | `AddRequestFields(Action<RunPlan,Dictionary<string,object>>)` | Add fields; declare each one in Python |
| Review | `AddApprovalLine(Func<RunPlan,string>)` | A paragraph in the approval dialog |
| Before a run | `AddRunCheck(Func<RunPlan,string>)` | Return an error to show as an Issue and not start; may change `plan.Task` |
| Worker events | `On("kind", Action<WorkerEvent>)` | `e.Kind`, `e.Text`, `e.Data` (the whole line) |
| Control lines | `bool Send(string op, Dictionary<string,object> fields = null)` | To the running worker; false when idle |
| Dashboard | `AddDashboardCard(int order, Func<FrameworkElement> build)` | Between the mode buttons and Session activity. Wrap in `Ui.Card` |
| Companion | `AddCompanionCard(int order, Func<FrameworkElement> build)` | Under the reply in the expanded companion; built when it first opens. Wrap in `Ui.Card(x, Theme.Float)` |
| Caption | `SetState(source, text, priority)`, `ClearState(source)` | The companion caption shows the highest state. Core: `StateIdle` 0, `StateAttention` 100, `StateBusy` 200, `StateListening` 300 |
| Tray | `AddTrayItem(string text, Action click)` | Above Exit. No tray in `--check` |
| Lifecycle | `TaskStarting` (`RunPlan`), `TaskEnded` (`TaskResult`: Task, Mode, Answer, Outcome done/stopped/failed), `ScopeChanged`, `SettingsSaved`, `AppClosing` | C# events: `TaskEnded += r => ...` |

Worked example, `pc/features/StepLimit.cs` (pairs with the Python file above):

```csharp
using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Controls;

partial class Desktop {
    public partial class Profile { public int StepLimit; }   // 0: no limit

    TextBox stepLimitBox;
    TextBlock stepFacts;

    void Init_StepLimit(){
        AddSettingsSection("Most steps per task",500,delegate{
            return stepLimitBox=Ui.TextField("Most steps per task",3);
        },delegate(Profile p){stepLimitBox.Text=p.StepLimit==0?"":p.StepLimit.ToString();},
        delegate(Profile p){int n;p.StepLimit=Int32.TryParse(stepLimitBox.Text,out n)?n:0;},
        delegate{int n;return stepLimitBox.Text=="" || (Int32.TryParse(stepLimitBox.Text,out n) && n>=1 && n<=200)?null:"Choose a step limit from 1 to 200.";});
        AddRequestFields(delegate(RunPlan plan,Dictionary<string,object> request){
            if(cfg.StepLimit>0)request["step_limit"]=cfg.StepLimit;
        });
        AddApprovalLine(delegate(RunPlan plan){return cfg.StepLimit>0?"Stops after "+cfg.StepLimit+" steps.":null;});
        stepFacts=Ui.FactLine();
        AddDashboardCard(500,delegate{return Ui.Card(stepFacts);});
        On("progress",e=>stepFacts.Text=Ui.Facts("This task",e.Text));
    }
    async Task Check_StepLimit(){
        stepLimitBox.Text="500";
        if(ValidateSettings()==null)throw new Exception("Step limit accepted 500");
        stepLimitBox.Text="";
        await Task.Yield();
    }
}
```

## Testing

```
uv venv .venv && uv pip install --python .venv/bin/python -e '.[dev]'   # once
pc/check.sh            # XAML, C# 5 compile check, every test under pc/
pc/check.sh --rust     # also the Rust client tests and the Windows-target lint
.venv/bin/python -m pytest -p no:cacheprovider -q --no-header pc/tests/test_worker.py -k stop
```

- `pc/tests/test_policy.py`: request policy, guarded config, hooks and the control channel, in plain `unittest` so the Windows embedded runtime runs it (`verify.ps1`). Use `Isolated` as the base class for a test that registers hooks: it swaps in an empty registry.
- `pc/tests/test_worker.py`: end to end. The `bridge` fixture (pc/tests/conftest.py, harness.py) builds the Linux `freefall-windows` once and runs `bridge.py` exactly as the UI does, with the fake provider and the client's `--fake` backends.
- `pc/tests/test_tokens.py`: no colour, font, size, spacing or radius literal outside Theme.cs and Ui.cs.
- `pc/fixture_test.py`: Windows only (verify.ps1 `-Fixture`), drives a real Win32 window.

Harness helpers (`harness.py`):

| Helper | What it does |
|---|---|
| `w = bridge.start(scripts=..., features=..., control=..., client=..., env=..., **fields)` | Start a task. Fields override the demo request. `scripts={"demo": reply or [replies]}` scripts the fake model (one reply per turn, the last repeats). `features=[path]` loads extra feature files after the real ones. `control=[{"op": ...}]` writes control lines before the task starts. `client=script_client(dir, code)` replaces the native client with a Python script (POSIX) |
| `w.wait_for(pred, timeout)`, `w.wait_kind("reply")` | Read events until one matches |
| `w.send("op", **fields)`, `w.send_raw(line)`, `w.close_stdin()` | Control lines, and the UI going away |
| `w.finish()` | Exit code; collects all events. Then `w.events`, `w.kinds()`, `w.texts("step")`, `w.stderr` |
| `w.commands()`, `w.results()`, `w.trace(direction, type)` | What the brain sent the client, what the client answered, every message both ways |
| `w.ended()` | Outcome and the names of `FREEFALL_*` and key variables left in the worker |

A Python feature test usually looks like `test_a_test_feature_sees_both_directions` in test_worker.py. A C# feature adds `Check_<Name>()`; the Windows CI runs it in `FreefallPC.exe --check` after the home, settings, companion, demo and stop checks. Snapshots (home.png, settings.png, companion.png, result.png) from that run are uploaded by CI: that is how a look is reviewed.

## C# 5 only

`pc/ui.ps1` compiles with the .NET Framework 4.8 `csc.exe`, which accepts C# 5. `pc/check.sh` enforces the same on Linux. Not available: string interpolation (`$"..."`), `?.`, `nameof`, expression-bodied members (`=>` on a member), `out var`, auto-property initializers, `using static`, exception filters (`when`), tuples syntax, local functions, pattern matching. Lambdas, `async`/`await`, LINQ, optional parameters and object initializers are fine. Every `.cs` under `pc/` except `pc/check/` is compiled, so a new file needs no build change. A named element in Main.xaml becomes a field through `pc/bind.py`.

## Merge rules

Many features are built in parallel and merged. To keep merges clean:

- Put a feature in new files. Do not edit `App.cs`, `Companion.cs`, `Native.cs`, `Extensions.cs`, `Main.xaml`, `worker.py`, `activity.py` or `request.py` unless an extension point is missing; then add the point in its own commit, append-only, and say so.
- Never reorder, rename or reformat code in a shared file. Append new tokens at the end of their group in Theme.cs; append rows to the tables in this file.
- Pick a settings order, dashboard order and companion order not used by another feature, in steps of 10.
- Prefix your request fields, ops, event kinds, `ctx.state` keys and caption sources with the feature name when the name alone could collide.

## Looks and words

The look is set in two files. Feature code never writes a colour, font, font size, spacing value, radius or shadow.

- **Tokens** (`pc/Theme.cs`), named by job: `Theme.Desk` is the main window palette (dark), `Theme.Float` the companion and screen-mark palette (light). Brushes are frozen and shared. Type: `Theme.Title`, `Heading`, `Body`, `Label`, `Entry`, `Small`, `Caption`, `Tiny`, `Mono` and the `Size*` constants. Spacing scale `S1`=4, `S2`=8, `S3`=12, `S4`=16, `S6`=24, `S8`=32; radii `Radius*`. Today's exact layout values are named too; new work uses the scale. `Theme.Startup` picks the palettes: `"default"` today, `"system"` maps every token to Windows `SystemColors` for contrast themes. Main.xaml reads tokens as `{DynamicResource Name}`.
- **Kit** (`pc/Ui.cs`): `Ui.Primary`, `Ui.Secondary`, `Ui.Plain`, `Ui.Glyph` (every button takes an accessible name), `Ui.TextField`, `Ui.TextArea`, `Ui.SecretField`, `Ui.Toggle`, `Ui.Choice`, `Ui.Section`, `Ui.Card`, `Ui.FactLine`, `Ui.Facts`, `Ui.Note`, `Ui.Text`, `Ui.FieldLabel`. Pass `Theme.Float` for companion controls.
- **At most one Primary button is visible in a window at a time.** It is the one main action. Everything else is Secondary or Plain.
- `pc/tests/test_tokens.py` fails on a literal anywhere else. `token_allowlist.txt` lists what could not move yet, with counts that only go down. It is empty: keep it that way.

Words (from the design brief):

- Sentence case. Numerals for counts ("3 steps"). No exclamation marks. No em dashes.
- Buttons say what they do ("Save settings", "Stop task", never "OK"). Labels say what the value is ("Most steps per task", not "Limit").
- One word per thing: a task is a task everywhere, not a job in one place and a run in another.
- Plain and friendly, not hyped and not clipped. No "AI-powered", no "insights".

Less text, fewer boxes:

- Prefer one `Ui.FactLine` ("This task · 3 steps · Guide") to a grid of labelled tiles or chips.
- No helper line that only repeats what the screen shows. A note stays only if it changes a choice the person makes.
- No heading over a single item. No card inside a card (`Ui.Card` with `Theme.Float` draws no box for that reason).
- Show less, done fully. A thin section is hidden, not left half empty.

Honesty:

- A sample looks like a sample. The Demo stays visibly marked as a simulation ("Simulated screen", "Running offline demo").
- Unknown is never shown as zero or as done. Leave a value out, or say it is unknown.
- An estimate looks like an estimate, and loading names the real work. No invented percentages.
