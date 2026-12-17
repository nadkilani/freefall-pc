"""Where Guide marks and pinned answers land (#12, #13), checked on Linux.

pc/features/MarkGeometry.cs is pure arithmetic. This test compiles it with a
small driver (C# 5, .NET 8 SDK, offline) and checks it against numbers worked
out here: marks given in a frame's pixels land on the control at 100%, 125%,
150% and 200% scaling, follow a moved window and a scaling change, and are
removed (none) when the window was resized, the mark is outside the frame or
the shared window, or a number is not finite. The WPF drawing itself runs on
the Windows runner (Check_Marks in pc/features/Marks.cs)."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

PC = Path(__file__).resolve().parents[1]
DOTNET = os.environ.get("DOTNET") or shutil.which("dotnet") or "/opt/dotnet/dotnet"

PROJECT = """<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>net8.0</TargetFramework>
    <LangVersion>5</LangVersion>
    <UseAppHost>false</UseAppHost>
    <EnableDefaultCompileItems>false</EnableDefaultCompileItems>
    <GenerateAssemblyInfo>false</GenerateAssemblyInfo>
    <Nullable>disable</Nullable>
    <ImplicitUsings>disable</ImplicitUsings>
  </PropertyGroup>
  <ItemGroup>
    <Compile Include="{geometry}" />
    <Compile Include="Driver.cs" />
  </ItemGroup>
</Project>
"""

DRIVER = """using System;
using System.Globalization;

static class Driver {
    static Box B(double[] n,int i){return new Box(n[i],n[i+1],n[i+2],n[i+3]);}
    static int Main(){
        string line;
        while((line=Console.In.ReadLine())!=null){
            var p=line.Split(' ');
            var n=new double[p.Length-1];
            for(int i=1;i<p.Length;i++)n[i-1]=Double.Parse(p[i],CultureInfo.InvariantCulture);
            Box r=null;
            switch(p[0]){
                case "place": r=MarkGeometry.Place(n[0],n[1],B(n,2),B(n,6),B(n,10),n[14],B(n,15),n[19]); break;
                case "follow": r=MarkGeometry.Follow(B(n,0),B(n,4),n[8],B(n,9),n[13]); break;
                case "screen": r=MarkGeometry.FrameToScreen(n[0],n[1],B(n,2),B(n,6)); break;
                case "anchor": r=MarkGeometry.Anchor(n[0],n[1],B(n,2),B(n,6),B(n,10)); break;
                case "beside": r=MarkGeometry.Beside(B(n,0),B(n,4),n[8],n[9],n[10],n[11]); break;
                case "label":
                    var avoid=new System.Collections.Generic.List<Box>();
                    for(int i=11;i<n.Length;i+=4)avoid.Add(B(n,i));
                    r=MarkGeometry.Label(B(n,0),n[4],n[5],n[6],B(n,7),avoid);
                    break;
                case "stack":
                    var boxes=new System.Collections.Generic.List<Box>();
                    for(int i=11;i<n.Length;i+=4)boxes.Add(B(n,i));
                    r=MarkGeometry.StackBeside(B(n,0),B(n,4),n[8],n[9],n[10],boxes);
                    break;
            }
            Console.WriteLine(r==null?"none":r.ToString());
        }
        return 0;
    }
}
"""


@pytest.fixture(scope="module")
def geometry(tmp_path_factory):
    csc = Path(os.environ.get("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    windows = os.name == "nt" and csc.is_file()
    if not windows and not Path(DOTNET).exists() and not shutil.which(DOTNET):
        pytest.skip("no .NET SDK")
    work = tmp_path_factory.mktemp("geometry")
    (work / "geometry.csproj").write_text(PROJECT.format(geometry=PC / "features" / "MarkGeometry.cs"), encoding="utf-8")
    (work / "Driver.cs").write_text(DRIVER, encoding="utf-8")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    if windows:
        command = [str(work / "geometry.exe")]
        compile_args = [str(csc), "/nologo", "/out:" + command[0],
                        str(PC / "features" / "MarkGeometry.cs"), str(work / "Driver.cs")]
    else:
        command = [DOTNET, str(work / "out" / "geometry.dll")]
        compile_args = [DOTNET, "build", str(work / "geometry.csproj"), "-v", "q", "-o", str(work / "out")]
    build = subprocess.run(compile_args, capture_output=True, text=True, env=env, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr

    def run(*cases):
        def num(v):
            v = float(v)
            return "NaN" if v != v else "Infinity" if v == float("inf") else "-Infinity" if v == -float("inf") else repr(v)
        lines = "\n".join(" ".join([c[0]] + [num(v) for v in c[1:]]) for c in cases)
        out = subprocess.run(command, input=lines + "\n",
                             capture_output=True, text=True, env=env, timeout=60)
        assert out.returncode == 0, out.stderr
        return [None if s == "none" else [float(v) for v in s.split()] for s in out.stdout.split("\n") if s]
    return run


def near(got, want):
    assert got is not None and want is not None, (got, want)
    assert all(abs(a - b) < 0.011 for a, b in zip(got, want)), (got, want)


# A 1000 x 600 window (physical pixels) at 200, 100 on the primary screen; the
# client captured it with 16 px padding and sent the frame at `frame` size.
@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 2.0])
@pytest.mark.parametrize("frame", [(1032, 632), (800, 490)])
def test_a_mark_lands_on_its_control_at_every_scaling(geometry, scale, frame):
    window = [200 * scale, 100 * scale, 1000 * scale, 600 * scale]
    region = [window[0] - 16, window[1] - 16, window[2] + 32, window[3] + 32]
    fw, fh = frame
    # The control: physical 40 x 20 at window offset (300, 50) * scale.
    control = [window[0] + 300 * scale, window[1] + 50 * scale, 40 * scale, 20 * scale]
    sx, sy = fw / region[2], fh / region[3]
    mark = [(control[0] - region[0]) * sx, (control[1] - region[1]) * sy, control[2] * sx, control[3] * sy]
    got = geometry(("place", fw, fh, *region, *mark, *window, scale, *window, scale))[0]
    near(got, [v / scale for v in control])
    # In device independent pixels the control is where WPF draws it at 100%.
    near(got, [200 + 300, 100 + 50, 40, 20])


def test_a_mark_follows_a_moved_window_and_a_scaling_change(geometry):
    window = [200, 100, 1000, 600]
    mark = [500, 150, 40, 20]
    moved, rescaled, resized = [260, 40, 1000, 600], [300, 150, 1500, 900], [200, 100, 1200, 600]
    out = geometry(("follow", *mark, *window, 1.0, *moved, 1.0),
                   ("follow", *mark, *window, 1.0, *rescaled, 1.5),
                   ("follow", *mark, *window, 1.0, *resized, 1.0),
                   ("follow", *mark, *window, 1.0, *rescaled, 1.0),
                   ("follow", *mark, *window, 1.0, 200, 100, 1001, 599, 1.0))
    near(out[0], [560, 90, 40, 20])
    near(out[1], [300 + 300 * 1.5, 150 + 50 * 1.5, 60, 30])
    assert out[2] is None and out[3] is None, "a resize the scaling does not explain removes the mark"
    near(out[4], [500, 150, 40, 20])  # a pixel of rounding is not a resize


def test_marks_outside_the_frame_or_the_shared_app_are_refused(geometry):
    region, window = [184, 84, 1032, 632], [200, 100, 1000, 600]
    out = geometry(("anchor", 1032, 632, *region, 1020, 600, 30, 10, *window),   # runs past the frame
                   ("anchor", 1032, 632, *region, 2, 2, 8, 8, *window),          # in the padding, not the app
                   ("anchor", 1032, 632, *region, 10, 10, 40, 40, *window),      # centre inside: clipped to the app
                   ("anchor", 1032, 632, *region, -1, 5, 4, 4, *window),
                   ("anchor", 0, 632, *region, 10, 10, 4, 4, *window),
                   ("anchor", 1032, 632, *region, float("nan"), 5, 4, 4, *window),
                   ("anchor", 1032, 632, *region, 10, 10, -4, 4, *window))
    assert out[0] is None and out[1] is None
    near(out[2], [200, 100, 34, 34])
    assert out[3:] == [None, None, None, None]


def test_a_step_is_a_point(geometry):
    region, window = [0, 0, 1920, 1080], [0, 0, 1920, 1080]
    got = geometry(("place", 1280, 720, *region, 640, 360, 0, 0, *window, 1.5, *window, 1.5))[0]
    near(got, [640, 360, 0, 0])


def test_scales_out_of_range_are_refused(geometry):
    window = [0, 0, 100, 100]
    out = geometry(("follow", 1, 1, 2, 2, *window, 0.0, *window, 1.0),
                   ("follow", 1, 1, 2, 2, *window, 1.0, *window, float("inf")),
                   ("screen", 100, 100, 0, 0, 0, 100, 1, 1, 2, 2))
    assert out == [None, None, None]


def test_a_pinned_answer_goes_beside_the_window_in_the_work_area(geometry):
    work = [0, 0, 1920, 1040]
    out = geometry(("beside", 100, 100, 800, 600, *work, 320, 200, 0, 12),       # room on the right
                   ("beside", 1100, 100, 800, 600, *work, 320, 200, 0, 12),      # only on the left
                   ("beside", 0, 0, 1920, 1040, *work, 320, 200, 0, 12),         # maximized: inside the right edge
                   ("beside", 100, 100, 800, 600, *work, 320, 200, 400, 12),     # below the cards already there
                   ("beside", 100, 100, 800, 600, *work, 320, 200, 1000, 12))    # never past the bottom
    near(out[0], [912, 100, 320, 200])
    near(out[1], [768, 100, 320, 200])
    near(out[2], [1588, 0, 320, 200])
    near(out[3], [912, 400, 320, 200])
    near(out[4], [912, 840, 320, 200])


def test_stack_uses_free_space_instead_of_clamping_onto_another_answer(geometry):
    stack = ("stack", 96, 96, 560, 320, 0, 0, 1280, 400, 320, 58, 12)
    first = [668, 96, 320, 58]
    last = [668, 236, 320, 164]
    out = geometry((*stack, *first),
                   (*stack, *last, *first),
                   (*stack, 668, 96, 320, 304),
                   (*stack, 668, 0, 320, 400),
                   (*stack, 10, 96, 320, 304))
    near(out[0], [668, 166, 320, 58])
    near(out[1], [668, 166, 320, 58])
    near(out[2], [668, 0, 320, 58])
    assert out[3] is None
    near(out[4], first)


def test_full_right_column_uses_the_left_before_closing_a_card(geometry):
    stack = ("stack", 400, 20, 400, 300, 0, 0, 1280, 400, 320, 58, 12)
    right = [812, 0, 320, 400]
    out = geometry((*stack, *right), (*stack, *right, 68, 20, 320, 58),
                   (*stack, *right, 68, 0, 320, 400))
    near(out[0], [68, 20, 320, 58])
    near(out[1], [68, 90, 320, 58])
    assert out[2] is None


def label(geometry, target, w, h, screen, avoid):
    return geometry(("label", *target, w, h, 8, *screen, *[v for b in avoid for v in b]))[0]


def overlaps(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def test_labels_of_three_adjacent_steps_never_cover_a_target_ring_or_label(geometry):
    screen = [0, 0, 1920, 1080]
    # Three toolbar buttons side by side, a ring with its badge on each, and a
    # boxed chart right below them (another mark's target).
    rings = [[96, 120, 38, 38], [176, 120, 38, 38], [256, 120, 38, 38]]
    chart = [80, 170, 500, 200]
    sizes = [(120, 28), (116, 28), (70, 28)]
    placed = []
    for k, ring in enumerate(rings):
        others = [r for j, r in enumerate(rings) if j != k] + [chart] + placed
        got = label(geometry, ring, *sizes[k], screen, others)
        assert got is not None
        for other in [ring] + others:
            assert not overlaps(got, other), (k, got, other)
        assert 0 <= got[0] and got[0] + got[2] <= 1920 and 0 <= got[1] and got[1] + got[3] <= 1080
        placed.append(got)
    # The chart is below, so no label goes under the toolbar.
    assert all(p[1] + p[3] <= 120 or p[0] >= 294 for p in placed)


def test_a_label_goes_below_when_free_and_stays_on_screen_at_the_edges(geometry):
    screen = [0, 0, 1920, 1080]
    near(label(geometry, [400, 400, 40, 40], 100, 28, screen, []), [400, 448, 100, 28])
    # Bottom right corner: no room below or right. Left fits without a slide,
    # above only slid 60 px left into the screen, so left.
    got = label(geometry, [1880, 1040, 40, 40], 100, 28, screen, [])
    near(got, [1772, 1046, 100, 28])
    # Top edge with the target filling the height: right of it.
    got = label(geometry, [0, 0, 40, 1080], 100, 28, screen, [])
    assert got[0] == 48 and 0 <= got[1] <= 1052


def test_a_label_with_no_free_place_is_left_out(geometry):
    screen = [0, 0, 200, 100]
    assert label(geometry, [50, 30, 100, 40], 100, 28, screen, [[0, 0, 200, 30], [0, 70, 200, 30]]) is None
    assert label(geometry, [0, 0, 10, 10], 300, 28, screen, []) is None


def test_a_free_place_just_above_beats_a_long_slide_below(geometry):
    # The practice scene's first step: the Format button (outline and badge)
    # with the boxed chart right under the toolbar. Below is free only after
    # sliding left past the chart's edge, outside the whole app; just above
    # the button is free, so the label goes there.
    screen = [0, 0, 1920, 1080]
    target = [102, 140, 70, 40]
    chart = [112, 196, 500, 200]
    got = label(geometry, target, 90, 24, screen, [chart])
    near(got, [102, 108, 90, 24])
    # With the space above taken, the nearest free place is to the right.
    heading = [0, 60, 600, 72]
    got = label(geometry, target, 90, 24, screen, [chart, heading])
    near(got, [180, 148, 90, 24])
