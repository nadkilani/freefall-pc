"""Colours, fonts, font sizes, spacing, radii and shadows are written only in
pc/Theme.cs (tokens) and used through pc/Ui.cs (the kit). This check fails on a
literal anywhere else in pc/**/*.cs or pc/Main.xaml.

What could not move yet is listed in token_allowlist.txt as `path rule count`.
Counts only go down: a file over its count fails, and so does one under it
(lower the count in the same change)."""
from pathlib import Path
import re

PC = Path(__file__).resolve().parents[1]
ALLOWLIST = Path(__file__).with_name("token_allowlist.txt")
EXEMPT = {"Theme.cs", "Ui.cs"}

RULES = {
    # "#1A2B3C" and friends, in C# strings and XAML attributes.
    "hex-colour": re.compile(r"""["']#(?:[0-9A-Fa-f]{3,4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})["']"""),
    # Brushes.White, Colors.Black, Color.FromArgb(...): Transparent is not a colour choice.
    "named-colour": re.compile(r"\b(?:Brushes|Colors)\.(?!Transparent\b)[A-Z]\w*|\bColor\.From(?:Argb|Rgb|ScRgb)\("),
    # XAML: Background="White" (anything but a resource or Transparent).
    "xaml-colour": re.compile(r'\b(?:Background|Foreground|Fill|Stroke|BorderBrush|CaretBrush)="(?!\{)(?!Transparent")[^"]*"'),
    # FontSize=15, FontSize="15", FontSize=symbol?15:13
    "font-size": re.compile(r"""FontSize\s*=\s*[^;,}\n)]*?(?<![\w.#])\d"""),
    "font-family": re.compile(r"""new\s+FontFamily\(|FontFamily="(?!\{)"""),
    "thickness": re.compile(r"new\s+Thickness\(\s*[-\d.]"),
    "corner-radius": re.compile(r"""CornerRadius\(\s*[-\d.]|CornerRadius="\s*\d"""),
    # XAML: Margin="8,0,0,0" (a token: Margin="{DynamicResource HeaderGap}").
    "xaml-spacing": re.compile(r'\b(?:Margin|Padding|BorderThickness)="(?!\{)[^"]*"'),
    "shadow": re.compile(r"new\s+(?:System\.Windows\.Media\.Effects\.)?(?:DropShadowEffect|BlurEffect)\b"),
}


def sources():
    files = [p for p in PC.rglob("*.cs") if "check" not in p.relative_to(PC).parts[:1] and p.name not in EXEMPT]
    return sorted(files + [PC / "Main.xaml"])


def counts():
    found = {}
    for path in sources():
        text = path.read_text(encoding="utf-8")
        for rule, pattern in RULES.items():
            n = len(pattern.findall(text))
            if n:
                found[(path.relative_to(PC).as_posix(), rule)] = n
    return found


def allowed():
    out = {}
    for line in ALLOWLIST.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            path, rule, n = line.split()
            assert rule in RULES, f"unknown rule in {ALLOWLIST.name}: {rule}"
            out[(path, rule)] = int(n)
    return out


def test_literals_only_in_the_theme():
    found, allow = counts(), allowed()
    over = {k: (n, allow.get(k, 0)) for k, n in found.items() if n > allow.get(k, 0)}
    under = {k: (found.get(k, 0), n) for k, n in allow.items() if found.get(k, 0) < n}
    assert not over, ("Use a token from pc/Theme.cs or a builder from pc/Ui.cs instead of these literals "
                      "(file, rule: found, allowed): " + repr(over))
    assert not under, f"Fewer literals than {ALLOWLIST.name} allows: lower these counts (found, allowed): {under!r}"


def test_the_rules_catch_literals():
    samples = {
        "hex-colour": 'Ink("#1A2B3C")', "named-colour": "Brushes.White", "xaml-colour": 'Fill="White"',
        "font-size": "FontSize=symbol?15:13", "font-family": 'new FontFamily("Segoe UI")',
        "thickness": "new Thickness(1,2,3,4)", "xaml-spacing": 'Margin="8,0,0,0"', "corner-radius": 'CornerRadius="9"',
        "shadow": "new DropShadowEffect{",
    }
    for rule, text in samples.items():
        assert RULES[rule].search(text), rule
    for clean in ("FontSize=Theme.SizeBody", 'FontSize="{DynamicResource SizeBody}"', "Brushes.Transparent",
                  'Background="{DynamicResource Paper}"', 'Margin="{DynamicResource HeaderGap}"', "new Thickness(Theme.S2)",
                  'Text="&#xE70D;"'):
        assert not any(p.search(clean) for p in RULES.values()), clean
