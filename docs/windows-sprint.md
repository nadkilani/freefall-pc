# A faster first task on Windows

The experiment starts from commit `6724766` on Windows 11 x64. Competitor parity is an open question. This experiment measures a specific strength we can verify on a Windows PC, acting on a named control in one app without taking over the pointer.

## Three-hour plan

| Time | Work | Passing evidence |
| --- | --- | --- |
| First hour | Build the current desktop and native client in a separate directory. Exercise a real practice window using local commands. Compare fresh processes with workers given two seconds to initialize. | Twenty rounds of five checks, with a separate timing for each operation. Count every unexpected input as a failure. |
| Second hour | Reduce the delay between pressing Run and seeing the first result. Put a key-free path to the real sample on the initial screen. | Target a median under 500 ms for a preloaded Guide point and a single local button press. Verify empty drafts, saved settings, target identity and the absence of automatic input. |
| Third hour | Run the integrated desktop, practice, package and recovery checks. Exercise the extracted preview and inspect CI. | Reproduce timing results, include tail latency, record misses and publish the tested revisions. Keep any release or upgrade separate. |

At the two-hour review, compare the baseline with the candidate, address the most important failure and repeat the failed case. Stop on unexpected input. Limit every action to the disposable practice process. Use synthetic speech and no model credentials.

## Reproduce the measurements

Build the Windows package first. From the repository root on an unlocked interactive Windows desktop, run

```powershell
python pc/bench_practice.py dist/JumpMaster --rounds 20 --compare
```

Each round uses a separate packaged Python worker per request. All target the same disposable sample by process ID and start time. The sample records every button event. The test checks Guide, Add star, decline Send, approve Send once and Reset. It never approves a request for a user-selected app. Declining must leave the sample unchanged.

Cold timings start before process creation. Warm timings start after the preload interval. The response is the first Guide point emitted to the UI or the sample application's receipt of a button press. A declined step is timed to worker completion. The automated approval has no human think time. End-to-end speech, visual rendering, remote service latency and performance in other apps require their own tests.

Run `python pc/live_start_bench.py` for the local part of Live startup. Its offline service receives synthetic audio. Results are independent of the practice timings.

## Comparing with Skydive

Use the same source documents and equivalent tasks on both platforms. Include at least a form fill, a spreadsheet correction, a guided setting change, a draft with a declined send and recovery after an interruption. For each, record time from the end of speech to first visible feedback, correct final state, intervention count and any unapproved action. Publish all attempts including failures, model tiers and machine specifications. A Windows fixture run alone cannot establish a head-to-head result.
