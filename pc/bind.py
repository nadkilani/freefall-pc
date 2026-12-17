"""Generate Bind.cs from pc/Main.xaml: one field per named element and a Bind() that fills them.

Used by pc/ui.ps1 for the real build and by pc/check.sh for the compile check,
so both see the same fields. Usage: python pc/bind.py pc/Main.xaml OUT.cs
"""
import sys
import xml.etree.ElementTree as ET

SHAPES = {"Ellipse", "Rectangle", "Path", "Line", "Polyline", "Polygon"}
PRIMITIVES = {"ToggleButton", "Popup", "ScrollBar", "Thumb", "RepeatButton", "UniformGrid", "TabPanel", "StatusBar"}
DOCUMENTS = {"Run", "Hyperlink", "Paragraph", "Span", "Bold", "Italic"}


def type_of(local):
    if local in SHAPES:
        return "System.Windows.Shapes." + local
    if local in PRIMITIVES:
        return "System.Windows.Controls.Primitives." + local
    if local in DOCUMENTS:
        return "System.Windows.Documents." + local
    return "System.Windows.Controls." + local


def main(xaml, out):
    fields, bindings, seen = "", "", set()
    for node in ET.parse(xaml).iter():
        name = node.get("Name")
        if not name:
            continue
        if name in seen:
            raise SystemExit(f"duplicate Name in {xaml}: {name}")
        seen.add(name)
        typ = type_of(node.tag.split("}")[-1])
        fields += f"{typ} {name}; "
        bindings += f'{name}=({typ})win.FindName("{name}"); '
    with open(out, "w", encoding="utf-8") as f:
        f.write("partial class Desktop { " + fields + " void Bind(){ " + bindings + " } }\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
