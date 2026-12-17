"""A model reply that stopped at its token limit."""

from __future__ import annotations


class ReplyCutOff(Exception):
    """Raised by a provider's stream, after it has yielded all the text it received,
    when the model stopped because it hit its output limit. The last line of the text
    may be unfinished and must not be run."""
