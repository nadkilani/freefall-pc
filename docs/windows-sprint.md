# A faster first task on Windows

The experiment starts from commit `6724766` on Windows 11 x64. Competitor parity is an open question. This experiment measures a specific strength we can verify on a Windows PC, acting on a named control in one app without taking over the pointer.

## Three-hour plan

| Time | Work | Passing evidence |
| --- | --- | --- |
| First hour | Build the current desktop and native client in a separate directory. Exercise a real practice window using local commands. Compare fresh processes with workers given two seconds to initialize. | Twenty rounds of five checks, with a separate timing for each operation. Count every unexpected input as a failure. |
| Second hour | Use the preloaded worker and make the common path shorter. Let people switch apps, recover from misheard names, point by number and approve a single action without retyping the task. | Each change should remove a user step or fix a specific failure. Exercise only the affected path. |
| Third hour | Improve the most frustrating remaining interaction. Package the combined preview beside the installed version. | Record the included revisions, one example someone can try, and any remaining gaps. Keep any release or upgrade separate. |

At the two-hour review, use the existing results and PR feedback to choose the next change. Avoid repeating the benchmark. Stop on unexpected input. Limit automated input to the disposable practice process. Use synthetic speech and no model credentials.

## First Windows run

The sample recorded the expected outcomes across 20 rounds of five tasks on one Windows PC. Each column below summarizes 10 observations per task. The worker was given two seconds to start before the warm requests. These are fixture timings at the start of the sprint. They do not include speech or human decision time.

| Response | Cold median | Warm median | Warm p95 |
| --- | ---: | ---: | ---: |
| Guide pointer | 1,257 ms | 439 ms | 477 ms |
| Add star | 1,302 ms | 493 ms | 521 ms |
| Approved sample send | 1,567 ms | 737 ms | 796 ms |

Try the flow in the [desktop preview build](https://github.com/nadkilani/jump-master/pull/96) with [the practice launcher](https://github.com/nadkilani/jump-master/pull/91) and [one-step review](https://github.com/nadkilani/jump-master/pull/93) included. Choose **Try real controls**, accept Local commands, and run **Show me Add star**. The count should stay at zero until you choose **Review step** and **Allow once**.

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
