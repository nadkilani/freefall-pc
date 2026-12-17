# Round six: wrong repeats in a long session

`winning-v7.patch` is the fix against src/freefall/live/agent.py at f97ec14: new ACT_DONE wording, one prompt line, the repeat window at 8 s, and each skipped repeat restarting the window. `all-variants-flagged.patch` is the scratch agent with every variant behind FF_VARIANT (w wording, e evidence, g 8 s guard, s sliding window). `rep_session.py` is the driver; `runs/` has every session with its trace.
