# Runbook: scoring Live against the real Gemini service

For a session with no memory of the earlier rounds. Everything below was used in rounds 9 to 13.

## Rules

- The key is in the environment as `GEMINI_API_KEY`. Never print it, write it to a file, or put it in a URL or a message. Check it is set with `[ -n "$GEMINI_API_KEY" ] && echo KEYSET`.
- Pipe every run's output through `sed "s/${GEMINI_API_KEY}/[KEY]/g"` before it reaches a file, and before a commit run `grep -rl "$GEMINI_API_KEY" <folder>` (it must print nothing).
- Push only to `bench/live`. Never to the working branch or main: a push there cancels the Windows run.
- Each run is one short Live session. A full scorecard is 310 runs and takes about 7 minutes at 10 jobs.

## Set up: the commit under test beside bench/live

`bench/live` branched from an old commit, so its own `src/` is stale. Export the commit under test to a scratch folder and copy the scorecard into it:

```sh
cd /home/user/freefall-pc
python3 -m venv /tmp/v && /tmp/v/bin/pip install -q websockets certifi pillow numpy httpx ruff
SHA=30df655                                   # the commit under test
git fetch -q origin claude/peaceful-goodall-4e4qc0 bench/live
rm -rf /tmp/ut && mkdir /tmp/ut && git archive $SHA | tar -x -C /tmp/ut
git worktree add -q /tmp/wt -B bench/live origin/bench/live 2>/dev/null || git worktree add -q /tmp/wt -B bench/live FETCH_HEAD
mkdir -p /tmp/ut/benchmarks/live-gemini && cp -r /tmp/wt/benchmarks/live-gemini/scorecard /tmp/ut/benchmarks/live-gemini/
cd /tmp/ut/benchmarks/live-gemini/scorecard
```

The driver reads `../../../src` relative to itself, so it measures whatever checkout it sits in. The export has no git, so always pass `SCORECARD_COMMIT`.

## The whole scorecard

```sh
SCORECARD_COMMIT=$SHA /tmp/v/bin/python scorecard.py --jobs 10 --compare 5b615d0 > /tmp/sc.log 2>&1; echo finished >> /tmp/sc.log
```

It takes longer than a 10-minute tool call allows: start it in the background and poll for `finished` in the log. It writes `runs/$SHA.jsonl` (appends: delete the file first if you re-run), `SCORECARD-$SHA.md` and `SCORECARD.md` (a copy of the table just written). `--compare <sha>` needs `runs/<sha>.jsonl` and adds the "moved by 2 or more" note. `--render` rebuilds the table from the saved runs without calling the service; add `SCORECARD_LATEST=1` to also refresh `SCORECARD.md`.

A switch for the whole pass goes in the environment and in the label, for example
`FREEFALL_LIVE_NUDGE=1 SCORECARD_COMMIT=$SHA-nudge /tmp/v/bin/python scorecard.py --jobs 10 --runs 5 --compare $SHA`.
That overwrites `SCORECARD.md` with the labelled pass; afterwards run
`SCORECARD_COMMIT=$SHA SCORECARD_LATEST=1 /tmp/v/bin/python scorecard.py --render --compare <previous>` to put the release table back, and fix line 3 of the labelled file, which still says "switches as shipped".

## One task at n=N

```sh
/tmp/v/bin/python scorecard.py --list                      # ids, names, what counts as right
/tmp/v/bin/python scorecard.py --worker 10 --runs 20 2>/tmp/err.txt | sed -u "s/${GEMINI_API_KEY}/[KEY]/g" > /tmp/t10.jsonl
```

One JSON line per run: `passed`, `note` (why), `tools` (time, tool, lines), `acts` (time, line as the app received it, what it hit), `said`, `heard`, `trace`, `skips` (repeat guard), `errors`. Times are seconds from the end of the last spoken request.

## An A/B that alternates a switch run by run

Cells measured one setting after the other swung by batch (round 8). Alternate inside the process, and start two processes on opposite settings:

```sh
w(){ out=$1; task=$2; n=$3; shift 3; env "$@" /tmp/v/bin/python scorecard.py --worker $task --runs $n 2>/tmp/err-$out.txt | sed -u "s/${GEMINI_API_KEY}/[KEY]/g" > /tmp/$out.jsonl; }
w n15-a 15 20 SCORECARD_ALT=nudge:0 & w n15-b 15 20 SCORECARD_ALT=nudge:1 & wait
```

Each process then has 10 runs per arm, 20 per arm in all; every line carries `variant`. Kinds: `nudge`, `wait`, `address`, `keys` (see `variant()` in the driver); `:0` and `:1` choose which setting goes first; a third part (`nudge:0:all`) keeps the second setting on for every run. These set the module attribute before each run, because the switches are read once at import. To add a switch, add a branch to `variant()`.

Other experiment options, never set for the scorecard itself: `SCORECARD_DIALOG_AFTER_S` (task 29), `SCORECARD_MANUAL_END_MS` (the client ends the turn), `FF_SILENCE_MS`, `SCORECARD_MODEL`.

## Where things are

- `scorecard/scorecard.py`: everything. `Sim` is the simulated screen (elements, click/type/press/scroll handlers, a drawn picture); `Run` wires a real `LiveAgent`, `GeminiLiveBackend` and `Resolver` to it and feeds the clip in real time, then silence; `TASKS` near the end is the task table.
- `scorecard/clips/*.wav`: the spoken requests, 24 kHz mono, made with the Live model's own voice (ask a session to "Repeat after me: <sentence>", save its audio, trim the silence; check the transcript came back as written, because it sometimes answers instead of repeating).
- `scorecard/lists/*.txt`: screen lists saved by the Windows runner (Edge, Chrome, Firefox, Notepad, Explorer, Settings). `real8()` turns each line into an element with a made-up position; lines marked `(in page)` or `out of view` are placed accordingly. Newer lists: `gh api repos/nadkilani/jump-master/actions/runs/<run>/artifacts`, then `.../actions/artifacts/<id>/zip`, files under `shots/lists/`.
- Earlier rounds: `round5` to `round13`, each with a report and `runs/`. `round11/MISSES.md` sorts every miss by kind.

## How a run is judged, and where to change it

Each entry of `TASKS` is `id: (name, (SimClass, script, judge), "what counts as right")`. The script speaks the clips and waits; the judge returns `(right, note)` from the simulated app's state (`sim.st`) and the result. To change a rule, edit that task's judge function (`j15`, `j19`, the `jreal(lambda ...)` for real-list tasks) and its text in the same entry, then `--render` to rebuild old tables only if the saved fields are enough; otherwise re-run the task. Ids from 100 up are shown under the table and left out of the total. Tasks in `MULTI` have two requests: their time counts from the second.

The rules are strict on purpose: an extra click fails a run even when the screen ends up right. Read the failure lines before calling something a model fault; several "failures" in earlier rounds were the simulation (a key name it did not accept, a caption drawn on screen that was not an element, a combo box that ignored arrow keys).

## A new round

`benchmarks/live-gemini/roundNN/REPORT.md` first, then a short message to the session that asked. State the commit, model, date, n per cell, and whether a quota error occurred. Put raw runs in `roundNN/runs/`. `runs/` is in the repository's .gitignore, so use `git add -f`; without it the runs silently stay out (this happened for rounds 6 to 9). Commit from the worktree and push:

```sh
cd /tmp/wt && git add -f benchmarks/live-gemini && git commit -q -m "Round NN: ..." && git push -u origin bench/live
```

If the push is rejected, `git fetch origin bench/live && git rebase FETCH_HEAD` and push again.

## A quota error

It looks like `Gemini Live WebSocket closed (code=1011, reason=You exceeded your current quota, please check your plan and billing details...)` in `errors` or in a `run error:` note, and runs that go silent with `audio send ... 1011`. The driver stops launching tasks when it sees `quota`. Stop, push what you have with a note saying which cells are incomplete, and tell the owner. Do not count those runs: filter lines whose text contains `quota` or `run error`. It was hit once, after roughly 1,500 runs in a day.

## Mistakes that cost time

- A patch script whose `assert` failed left the file unpatched and I ran a whole batch on the old code. After any scripted edit, check the change is there before running.
- Several processes appending to one output file interleaved their lines. One file per process.
- Editing `scorecard.py` while a background pass is running: later workers start from the edited file. Edit a copy and swap it in afterwards.
- `cd dir && ( long job ) &` puts the `cd` in the background too; the foreground then runs in the old directory.
- `sed` buffers: use `sed -u` when you want to watch a file fill.
- Round 17: without `--tasks` the full pass runs every task in `TASKS`, including the speed-options pause tasks (360 ... 28120), about 100 runs more than the 33 of the card. Pass `--tasks 1,2,...,30,115,129,200`.
- Round 17: a worker that meets a quota answer sleeps and retries for up to 30 tries and prints nothing until it ends, so a stalled worker can be a quota wait. Its output is lost if it is killed.
- Counting from memory in a report. Recount from the files; I had to correct three reports.
- A foreground command over 10 minutes is killed or backgrounded; anything above about 250 runs must be started in the background.
- send_message can sit behind a permission prompt for hours. Push the report first; the other session reads the branch.
- Scratch files under /tmp survived worker restarts in this session, but the container is ephemeral: nothing counts until it is pushed.
