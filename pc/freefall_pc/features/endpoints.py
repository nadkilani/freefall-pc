"""Custom server addresses and model lists (#38).

Request fields:
- `base_url`: the address of a custom OpenAI-compatible server (required for
  vendor openai-compatible), or of Ollama or LM Studio when it is not the
  default 127.0.0.1 port. https://, or http:// on this PC only; no user name,
  password, query or fragment (a key in the address would end up in logs).
- `key_for`: the address the saved key belongs to. A key is only ever sent to
  the address it was saved for: if the address changed, the task is refused
  until the key is entered again. Cloud services' keys go to their own fixed
  hosts only.

Settings query `catalog <vendor> <cache folder> [refresh]`: the public model
list of OpenRouter or Vercel AI Gateway, from their own documented host, with
no key, no cookie, no task and no screen. Models that take images only. Cached
with its date; offline, the cached list is shown with that date.
"""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from freefall.config import Config, check_base_url

from freefall_pc import hooks
from freefall_pc.request import CUSTOM, LOCAL

MAX_URL = 300


def normal(url):
    return url.strip().rstrip("/")


def check_url(value, req):
    if req.get("vendor") not in CUSTOM | LOCAL:
        raise ValueError("Only a custom server, Ollama or LM Studio takes an address.")
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_URL or not value.isprintable():
        raise ValueError("Enter the server address in Settings.")
    url = normal(value)
    try:
        parts = urlsplit(url)
        check_base_url(req["vendor"], url)  # credentials, scheme, cleartext to another computer
    except ValueError:
        raise ValueError("Use https:// for a server on another computer, or http:// on this PC, "
                         "with no name or password in the address.") from None
    if parts.query or parts.fragment or "?" in url or "#" in url:
        raise ValueError("The server address cannot have a query. Put the key in the key field.")


def check_key_for(value, req):
    if not isinstance(value, str) or len(value) > MAX_URL:
        raise ValueError("Enter the key for this address again in Settings.")


hooks.request_field("base_url", validate=check_url)
hooks.request_field("key_for", validate=check_key_for)


@hooks.on_core_config
def key_belongs_here(cfg, req):
    """Runs with the core checks: a custom server needs its address, and a key
    goes only to the address it was saved for."""
    vendor = req["vendor"]
    if vendor in CUSTOM and not req.get("base_url"):
        raise ValueError("Enter the server address in Settings.")
    key = req.get("key", "")
    if vendor in CUSTOM | LOCAL and isinstance(key, str) and key.strip():
        if vendor in LOCAL:
            # A key with Ollama or LM Studio is fine on this PC; it is never sent
            # to another computer.
            host = urlsplit(normal(req.get("base_url") or "http://localhost")).hostname or ""
            if host not in ("localhost", "127.0.0.1", "::1"):
                raise ValueError("Ollama and LM Studio take a key only on this PC.")
            return None
        if normal(req.get("key_for") or "") != normal(req["base_url"]):
            raise ValueError("The key was saved for another address. Enter the key for this address in Settings.")
    return None


@hooks.on_config
def address(cfg, req):
    if req.get("base_url"):
        cfg.base_urls[req["vendor"]] = normal(req["base_url"])
    return None


@hooks.on_start
def custom_key(ctx):
    req = ctx.request
    key = req.get("key", "")
    if req["vendor"] in CUSTOM and isinstance(key, str) and key.strip():
        ctx.state.setdefault("brain_keys", {})["OPENAI_COMPATIBLE_API_KEY"] = key.strip()


# ---------------------------------------------------------------- model lists
@hooks.settings_query("catalog")
def catalog(args):
    from freefall import catalog as cat

    if len(args) not in (2, 3) or args[0] not in cat.CATALOG_VENDORS or (len(args) == 3 and args[2] != "refresh"):
        raise ValueError("Model lists are available for OpenRouter and Vercel AI Gateway.")
    folder = Path(args[1])
    if not folder.is_absolute():
        raise ValueError("The cache folder must be an absolute path.")
    # A fresh Config: the env is scrubbed, so the list comes from the vendor's
    # own documented host (DEFAULT_BASE_URLS), never a custom address.
    cfg = Config(data_dir=str(folder))
    try:
        found = cat.load(args[0], cfg, refresh=len(args) == 3)
    except cat.CatalogError:
        raise ValueError("Could not load the model list, and no saved copy is on this PC.") from None
    images = found.filtered(vision=True)
    fetched = datetime.fromtimestamp(found.fetched_at, timezone.utc).strftime("%Y-%m-%d")
    return {
        "vendor": found.vendor,
        "fetched": fetched,
        "saved_copy": not found.source.startswith("network"),
        "models": [{"id": m.id, "name": m.name, "tested": m.tested} for m in images][:2000],
    }
