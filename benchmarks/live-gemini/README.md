# Gemini Live: time from the request to the click

Measured against the real service on 2026-12-17 with `scripts/bench_live_gemini.py`, from a Linux cloud container through an HTTPS proxy. One drawn 1280x800 "New message" window, the app's own `LIVE_PROMPT` and `TOOLS`, and a harness that answers every tool call at once. Times are seconds from the request (typed: when sent; voice: the last speech chunk) to the first tool call.

These are small samples (3 or 5 runs per cell). Differences under about 0.15 s are within the run-to-run spread.

```sh
GEMINI_API_KEY=... python scripts/bench_live_gemini.py gemini-live-1 D --runs 5
```

This calls the service and costs money, so it is not part of `make bench-speed` or CI.

## Results

Median seconds to the first tool call, 5 runs per cell (cells are described in the script):

| Cell | What is sent before the typed request | gemini-live-1 | gemini-4-live |
|---|---|---:|---:|
| A | image | 0.57 | 0.59 |
| B | image; element list in the same turn as the request | 0.63 | 0.40 |
| C | image; element list first, `turnComplete` false | 0.58 | 0.47 |
| D | element list only, no image | 0.27 | 0.29 |
| E | as A, with a stricter act result | 0.62 | 0.62 |
| F | image 5 s before; element list | 0.51 | 0.52 |
| G | image every second, last 1.5 s before; element list | 0.61 | 0.41 |
| H | image every second, last 0.2 s before; element list | 0.37 | 0.56 |
| I | 150-element list, no image | 0.32 | 0.37 |
| J | 150-element list, image 5 s before | 0.40 | 0.38 |
| K | voice request; element list, no image | 0.76 | 0.73 |

First voice audio came 0.6 to 1.4 s after the request in every cell (medians are in the raw files).

Round 1, 3 runs per cell, with an earlier harness: typed request with an image 0.60 / 0.61 s; the spoken fixture `en_open_type.wav` ("Open the notes fixture and type hello.", which asks for something not on the drawn screen) 1.19 / 1.19 s to the first tool call and 4.06 / 3.13 s to first voice audio.

## What the numbers say

- **Text only is fastest.** With the element list and no image, both models click about 0.3 s sooner than with an image (D against A), and the click was right in 10 of 10 runs.
- **Any image in the session costs time, even an old one.** An image sent 5 s earlier still costs about 0.23 s with the short list (F against D) and 0.01 to 0.08 s with the long list (J against I). D was run about an hour before F, so that gap also carries any drift in the service.
- **Streaming the image costs nothing measurable on top.** G and H move in opposite directions on the two models, and an image 0.2 s before the request did not delay the click.
- **A 150-element list costs about 0.05 to 0.08 s** against the 4-element list (I against D), with the right target in 10 of 10 runs. That list has no near-miss names such as "Send later"; a real one is harder.
- **Voice adds about 0.45 s** over the typed equivalent (K against D). The backend's 300 ms end-of-turn silence accounts for most of it.
- **Element text sent as realtime text starts a turn of its own.** In round 1 the model clicked Send before any request in 5 of 6 runs. Sent as `clientContent` with `turnComplete` false it never acted early (0 of 80 runs).
- **The same click is sometimes issued twice**, 0.35 to 1.0 s after the first and after the harness had answered it: 3 of 50 runs in round 2, 14 of 60 in round 3, most often on gemini-live-1 with the long list. The stricter act result (E) had no repeats in 10 runs, but neither did the baseline in that round, so it is not shown to help.
- **Refs come back in many forms**: `@"Send"`, `#4`, `@4`, `@#4`, `"930,633"`, `@930,633`, `@"button 'Send'"`, and once a malformed `@t4`. Twice a model with an image clicked near 725,791, which is not the Send button.
- **`gemini-live-duplex-1` does not connect** over this socket, with or without NON_BLOCKING tools: `Gemini Live WebSocket closed (code=1007, reason=This model only supports Interactions API.)`

## Files

- `round1.txt`: event logs of round 1 (typed, voice, and element text as its own turn; 3 runs each).
- `round2.jsonl`: cells A to E, one JSON line per run.
- `round3.jsonl`: cells F to K.
- `click_send.wav`: "Click the Send button.", 1.27 s at 24 kHz, spoken by gemini-live-1 itself; the service transcribes it as "Click the send button."

Rounds 2 and 3 were recorded with earlier copies of the harness; `scripts/bench_live_gemini.py` is the same cells in one file. It also counts frames the backend's 1 fps cap dropped, which in cells G and H includes the frame sent right after the act.
