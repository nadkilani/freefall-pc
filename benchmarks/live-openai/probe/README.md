# OpenAI Live probe: gpt-live-1.2

Run on 2026-12-19 against `wss://api.openai.com/v1/live/sessions`, model `gpt-live-1.2`,
WebSocket, PCM16 24 kHz. About 234 s of open session time in total. Throwaway key, read from a
file, sent only in the `Authorization` header, never logged.

- `probe.py` is the script. `probe.py MODE OUT.jsonl [args]`, MODE one of `hello`, `text`
  (arg `backend`|`voice`), `audio` (args: wav, tries, eagerness, `responses`|`client`), `image`
  (arg: jpg), `barge` (arg: wav). It takes the Freefall prompt and tools from `src/freefall/live/agent.py`
  (`live_prompt("windows")`, `live_tools()`), so run it from a checkout of `main` with
  `PYTHONPATH=src:pc`, `LIVE_KEY_FILE` pointing at a key file and `LIVE_TALLY` at a file for session seconds.
  Audio clips are `benchmarks/live-gemini/scorecard/clips/*.wav` (24 kHz mono), sent as 20 ms chunks in real time.
- `logs/*.jsonl`: one line per event, `{t, dir, ev}`. `t` is `time.monotonic()` seconds since the socket
  opened; `dir` is `send`, `recv` or `info`. Audio payloads are replaced by their size; input-audio appends are
  logged as the first and every 50th. Lines with `probe.metric` hold the numbers the probe computed.
  - `00-hello`: session start only (defaults, `session.started`, `session.closed`).
  - `01a-text-backend`: `response.item.create` user text + `response.create`; tool call in 0.548 s.
  - `01a-text-voice`: typed text through `session.thinking.append` with no audio streaming: nothing happened
    (the session clock runs on input audio), see `context_injection_incomplete`.
  - `01b-audio-export`: clip "Click the export button" (ambiguous): the model asked "PDF or CSV?" five times, no tool call.
  - `01b-audio-pdf`: clip "Click Export as PDF.", five tries in one session, medium eagerness.
  - `01c-image`: guessed image/video events (all refused), then a JPEG as a backend `input_image` item.
  - `01d-barge`: model talking, user speech sent over it.
  - `02-audio-pdf-eager-high`: as 01b-audio-pdf with `speech_eagerness: "high"`.
  - `03-audio-pdf-client-delegation`: `delegation.type: "client"`, two tries.
- `models-live-realtime.txt`: model ids containing `live` or `realtime` from `GET /v1/models`, with created time.
