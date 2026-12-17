"""Read-only search of the selected app's current accessibility table."""
from collections import Counter
import re

# Windows maps the UI Automation name to title and help text to label.
# Never read edit values, document content, rows or automation ids.
FIELDS = ("title", "label", "placeholder")
ROLES = {"button", "link", "tab", "menuitem", "checkbox", "radio", "combobox", "slider", "field"}
LIMIT = 5


def available(el):
    return (el.get("enabled", True) is True and not el.get("secure")
            and type(el.get("n")) is int and el["n"] > 0
            and el.get("role") not in {"text", "password", "secure", "image"})


def names(el):
    return {v.strip().casefold() for field in FIELDS
            if isinstance(v := el.get(field), str) and v.strip()}


def discover(text, elements):
    command = text.strip().rstrip(".!?")
    if not command.isprintable() or len(command) > 200:
        return None
    match = re.fullmatch(r"(?:list controls|find controls (.+))", command, re.I)
    if not match:
        return None
    query = (match[1] or "").strip().casefold()
    controls = [el for el in elements if available(el)]
    # Uniqueness has to hold across all aliases, even on roles we don't list.
    counts = Counter(name for el in controls for name in names(el))
    matches = []
    for el in controls:
        if el.get("role") not in ROLES:
            continue
        best = None
        for field in FIELDS:
            value = el.get(field)
            if not isinstance(value, str):
                continue
            name = value.strip()
            # Match WPF string.Length so a dropped emoji never shifts the numbers.
            if (not name or not name.isprintable() or len(name.encode("utf-16-le")) > 96
                    or name.endswith((".", "!", "?")) or counts[name.casefold()] != 1
                    or query not in name.casefold()):
                continue
            if name.casefold() == query:
                best = name
                break
            if best is None:
                best = name
        if best is not None:
            matches.append((el["n"], best, el["role"]))
    matches.sort(key=lambda item: item[1].casefold() != query)
    return matches


def guide_script(matches, mode):
    # Control names are untrusted. Only integer table references and our
    # own captions cross the command parser. The picker gets labels as data.
    lines = []
    if mode == "guide":
        for i, (n, _, _) in enumerate(matches[:LIMIT], 1):
            lines.append(f'point #{n} "{i}"')
    if not matches:
        lines.append('say "No unique controls matched. Try list controls."')
    elif len(matches) > LIMIT:
        lines.append('say "Showing five matches. Try find controls followed by part of a name."')
    else:
        lines.append('say "Use show me followed by a name from the list."')
    return "\n".join(lines) + '\ndone "Control search finished"\n'
