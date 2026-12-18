<!-- One purpose per pull request. Rules: CONTRIBUTING.md, and AGENTS.md for agents. Keep it short. -->

## What and why

<!-- One sentence a reviewer can hold the diff against, then the reason. -->

## What changed

<!-- By area. Say where to start reading. If this is one part of a stack, name the part before it. -->

## How it was checked

<!-- Commands, counts, and where each ran (Linux, or the Windows run and its link). Name the test that fails without this change. -->

## Not checked

<!-- What nobody has run or seen yet. "Nothing" is an answer. Leaving this empty is not. -->

## Risk and undo

<!-- What could change for people already using it, and how to back this out. -->

## Not asked for

<!-- Anything here the request did not name: a dependency, a CI step, a process, a network destination, a changed default. "Nothing" is an answer. -->

---

- [ ] `make ci` passes, and `pc/check.sh` if `pc/` changed
- [ ] No check was skipped, loosened or removed to get here
- [ ] Written with an AI agent: <!-- its name, or "no" -->. I have read every line and I answer for it
