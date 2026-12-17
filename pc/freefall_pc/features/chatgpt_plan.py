"""ChatGPT plan through the user's own Codex CLI (#19).

The brain's `chatgpt:` provider does the work (src/freefall/providers/chatgpt.py):
it runs only a Codex CLI that is already installed and that nobody else can
replace (Windows owners and ACLs, codex_trust_win.py), locked down to the one
`freefall_commands` tool, and every line it returns goes through the same
parser, safety gate and mode limits as any other model. Jump Master never
installs, updates or downloads Codex and never reads its sign-in files.

This feature adds:
- a check that a ChatGPT plan task carries no key or address (the CLI signs
  in by itself; nothing of ours is handed to it);
- settings query `codex-status`: whether a trusted Codex CLI was found and its
  sign-in kind ("chatgpt", "api-key", "signed-out", "unknown"), or why not
  ("not-found", "unchecked"). Only these words come back: no path, no account
  name, no output of the CLI.
"""
from freefall.config import Config

from freefall_pc import hooks
from freefall_pc.request import PLAN

STATUSES = ("chatgpt", "api-key", "signed-out", "unknown")


@hooks.on_core_config
def nothing_for_codex(cfg, req):
    if req.get("vendor") not in PLAN:
        return None
    if str(req.get("key", "")).strip():
        raise ValueError("A ChatGPT plan task takes no key. Sign in with codex login instead.")
    return None


@hooks.settings_query("codex-status")
def codex_status(args):
    from freefall.providers import chatgpt

    if args:
        raise ValueError("This question takes no details.")
    if chatgpt.ownership_issue():
        return {"found": False, "status": "unchecked"}
    codex = chatgpt.find_codex(Config())
    if not codex:
        return {"found": False, "status": "not-found"}
    status = chatgpt.login_status(codex)
    return {"found": True, "status": status if status in STATUSES else "unknown"}
