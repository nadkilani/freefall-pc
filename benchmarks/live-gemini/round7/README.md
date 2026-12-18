# Round seven: harder requests and real Windows lists

`round7.patch` is the winning change against src/freefall/live/agent.py at ff083ff: three prompt lines (scroll to find, "the link" is in the page, show where with draw), spoken stop on every backend, and `type \\"text\\"` read as `type "text"`. `flagged.patch` is the same behind FF_FIX letters (p, l, d, s, q), which is what was run. `scen.py <scenario> [runs]` is the driver (scenarios 1 to 13 and 14e1..14g2); it reads the real lists from LISTS (shots/lists/*.txt of run 50099026318, not copied here). runs/: base, base2, base3 are three baselines on ff083ff, b14 the real lists, fix the patched agent, set the end-of-speech settings.

Added later: runs/v8 is commit 244624a as it is (stop, talk-over, scroll, regression); v8fix and v8fix2 are 244624a with two versions of the scroll change; `scroll-244624a.patch` is the second one (the new list inside the scroll result), against agent.py at 244624a.

runs/v9 is commit 72d8dbf: a (storm, scroll, link, the other one), b700 and b300 (silence default against 300 ms), c and c2 (LIST_DIFFS off and on with a ticking desktop; c2 reruns the off runs that hit the key quota).
