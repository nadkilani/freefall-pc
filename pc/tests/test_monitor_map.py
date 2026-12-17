"""Guide pointers, marks and pinned answers on any display (#23), checked on Linux.

pc/features/MonitorMap.cs maps physical screen pixels (the native client's,
DWM's, the worker's `point` and `mark_frame`) to the device independent
pixels a window of the app is placed in, per display. This test compiles it
(with MarkGeometry.cs for `Box`) and checks it on the issue's desk: display 2
at origin [-1920, 0] with 150% scaling beside a 100% primary, then the other
way round, for the app as it runs (system DPI aware) and for a per-monitor
aware process, and that every mapping goes back to the same physical pixels.
The Win32 reads around it run on Windows (Check_DisplayShare)."""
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
    <Compile Include="{map}" />
    <Compile Include="Driver.cs" />
  </ItemGroup>
</Project>
"""

# One request per line, fields separated by tabs. A desk is displays separated
# by ";", each "px py pw ph|lx ly lw lh|scale|dip" (physical, logical as the
# process sees it, the display's scale, logical pixels per DIP). Boxes are "x y w h".
DRIVER = """using System;
using System.Globalization;
using System.Linq;

static class Driver {
    static double D(string s){return Double.Parse(s,CultureInfo.InvariantCulture);}
    static Box B(string s){
        if(s=="null")return null;
        var n=s.Split(' ').Select(D).ToArray();return new Box(n[0],n[1],n[2],n[3]);
    }
    static MonitorArea M(string s,int i){
        var p=s.Split('|');
        return new MonitorArea(B(p[0]),B(p[1]),B(p[0]),D(p[2]),D(p[3]),i==0);
    }
    static MonitorArea[] Desk(string s){return s==""?new MonitorArea[0]:s.Split(';').Select((x,i)=>M(x,i)).ToArray();}
    static string O(Box b){return b==null?"null":b.ToString();}
    static int Main(){
        string line;
        while((line=Console.In.ReadLine())!=null){
            var p=line.Split('\\t');
            string r="";
            switch(p[0]){
                case "dip": r=O(MonitorMap.ToDip(Desk(p[1]),B(p[2]))); break;
                case "back": {var desk=Desk(p[1]);var m=MonitorMap.Holding(desk,B(p[2]));r=O(MonitorMap.ToPhysical(m,MonitorMap.ToDip(m,B(p[2])))); break;}
                case "at": r=MonitorMap.At(Desk(p[1]),D(p[2]),D(p[3])).ToString(); break;
                case "scale": r=MonitorMap.ScaleAt(Desk(p[1]),B(p[2])).ToString(CultureInfo.InvariantCulture); break;
                case "whole": r=O(MonitorMap.Whole(Desk(p[1])[Int32.Parse(p[2])])); break;
                case "find": r=MonitorMap.Find(Desk(p[1]),B(p[2])).ToString(); break;
                case "entry": r=MonitorMap.Entry(Int32.Parse(p[1]),B(p[2])); break;
                case "id": r=MonitorMap.Identity(Int32.Parse(p[1]),B(p[2])); break;
                case "parse": {int n;Box b;r=MonitorMap.ParseIdentity(p[1],out n,out b)?n+" "+b:"no"; break;}
            }
            Console.WriteLine(r);
        }
        return 0;
    }
}
"""

# The issue's desk, for the app as it runs: system DPI aware at 100%.
# Display 1: 1920 x 1080 at 100%, the primary. Display 2: 1920 x 1080
# physical pixels at 150%, left of it at [-1920, 0]. A system-aware process
# sees display 2 as 1280 x 720 logical pixels from its origin.
PRIMARY = "0 0 1920 1080|0 0 1920 1080|1|1"
SECOND = "-1920 0 1920 1080|-1920 0 1280 720|1.5|1"
DESK = f"{PRIMARY};{SECOND}"
# The same desk seen by a per-monitor aware process: logical = physical, and
# one DIP is each display's own scale.
DESK_PM = "0 0 1920 1080|0 0 1920 1080|1|1;-1920 0 1920 1080|-1920 0 1920 1080|1.5|1.5"
# The other way round: a 150% primary (the system scale) and a 100% display 2
# at [-1920, 0]. The system-aware process sees display 2 larger than it is.
PRIMARY_150 = "0 0 2880 1620|0 0 2880 1620|1.5|1.5"
SECOND_100 = "-1920 0 1920 1080|-1920 0 2880 1620|1|1.5"
DESK_150 = f"{PRIMARY_150};{SECOND_100}"


@pytest.fixture(scope="module")
def monitors(tmp_path_factory):
    if not Path(DOTNET).exists() and not shutil.which(DOTNET):
        pytest.skip("no .NET SDK")
    work = tmp_path_factory.mktemp("monitors")
    (work / "map.csproj").write_text(PROJECT.format(geometry=PC / "features" / "MarkGeometry.cs",
                                                    map=PC / "features" / "MonitorMap.cs"), encoding="utf-8")
    (work / "Driver.cs").write_text(DRIVER, encoding="utf-8")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    build = subprocess.run([DOTNET, "build", str(work / "map.csproj"), "-v", "q", "-o", str(work / "out")],
                           capture_output=True, text=True, env=env, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr

    def run(*requests):
        text = "".join("\t".join(str(x) for x in r) + "\n" for r in requests)
        out = subprocess.run([DOTNET, str(work / "out" / "map.dll")], input=text, capture_output=True,
                             text=True, env=env, timeout=120, encoding="utf-8")
        assert out.returncode == 0, out.stderr
        return out.stdout.splitlines()
    return run


def test_the_issue_desk_maps_pixels_to_dips_exactly(monitors):
    assert monitors(
        ("dip", DESK, "960 540 0 0"),          # display 1's centre: 1:1 at 100%
        ("dip", DESK, "-960 540 0 0"),         # display 2's centre
        ("dip", DESK, "-1920 0 0 0"),          # display 2's top-left corner
        ("dip", DESK, "-15 1065 0 0"),         # near display 2's bottom-right corner
        ("dip", DESK, "-1200 300 150 90"),     # a 150 x 90 pixel mark on display 2: 100 x 60 DIPs
        ("dip", DESK, "100 100 150 90"),       # the same mark on display 1: unchanged
    ) == ["960 540 0 0", "-1280 360 0 0", "-1920 0 0 0", "-650 710 0 0", "-1440 200 100 60", "100 100 150 90"]


def test_a_per_monitor_aware_process_gets_the_same_pixels(monitors):
    # Different DIPs (one DIP is 1.5 pixels on display 2), the same physical place.
    assert monitors(("dip", DESK_PM, "-960 540 0 0"),
                    ("dip", DESK_PM, "-1200 300 150 90"),
                    ("dip", DESK_PM, "960 540 0 0")) == ["-640 360 0 0", "-800 200 100 60", "960 540 0 0"]


def test_a_150_percent_primary_with_a_100_percent_second_display(monitors):
    assert monitors(("dip", DESK_150, "1440 810 0 0"),       # primary centre: pixels / 1.5
                    ("dip", DESK_150, "-960 540 0 0"),       # display 2's centre
                    ("dip", DESK_150, "-1200 300 150 90"),   # 150 pixels at 100%: 150 DIPs wide
                    ) == ["960 540 0 0", "-320 540 0 0", "-560 300 150 90"]


@pytest.mark.parametrize("desk", [DESK, DESK_PM, DESK_150])
@pytest.mark.parametrize("box", ["-1920 0 1 1", "-1200 300 150 90", "-30 1000 30 80", "0 0 64 64", "1700 900 200 100"])
def test_every_mapping_goes_back_to_the_same_pixels(monitors, desk, box):
    assert monitors(("back", desk, box)) == [box]


def test_which_display_holds_a_point_and_its_scale(monitors):
    assert monitors(("at", DESK, -1, 500), ("at", DESK, 0, 500), ("at", DESK, 1920, 500),
                    ("at", DESK, -1921, 500), ("at", DESK, -5, 1080)) == ["1", "0", "-1", "-1", "-1"]
    assert monitors(("scale", DESK, "-1500 100 400 300"), ("scale", DESK, "100 100 400 300"),
                    ("scale", DESK, "5000 0 10 10")) == ["1.5", "1", "NaN"]


def test_a_rectangle_goes_by_the_display_that_holds_its_centre(monitors):
    # A window across the shared edge, mostly on display 2: mapped through display 2.
    assert monitors(("dip", DESK, "-600 0 900 300")) == ["-1040 0 600 200"]


def test_nothing_is_placed_where_no_display_is(monitors):
    assert monitors(("dip", DESK, "5000 5000 10 10"), ("dip", f"{PRIMARY}", "-960 540 0 0"),
                    ("dip", "", "10 10 10 10")) == ["null", "null", "null"]


@pytest.mark.parametrize("bad", [
    "-1920 0 1920 1080|-1920 0 1280 720|0|1",       # no scale
    "-1920 0 1920 1080|-1920 0 1280 720|1.5|0",     # no DIP size
    "-1920 0 1920 1080|-1920 0 0 720|1.5|1",        # an empty logical rectangle
    "-1920 0 1920 1080|-1920 0 25600 720|1.5|1",    # a wild ratio
    "-1920 0 1920 1080|-1920 0 1280 720|NaN|1",
])
def test_a_display_with_unusable_numbers_places_nothing(monitors, bad):
    assert monitors(("dip", f"{PRIMARY};{bad}", "-960 540 10 10")) == ["null"]


def test_whole_displays_in_dips(monitors):
    assert monitors(("whole", DESK, 1), ("whole", DESK, 0), ("whole", DESK_PM, 1)) == [
        "-1920 0 1280 720", "0 0 1920 1080", "-1280 0 1280 720"]


def test_the_list_names_each_display_with_its_number_and_resolution(monitors):
    assert monitors(("entry", 2, "-1920 0 1920 1080"), ("entry", 1, "0 0 2560 1440")) == [
        "Display 2   \u00b7   1920 \u00d7 1080", "Display 1   \u00b7   2560 \u00d7 1440"]


def test_a_display_identity_names_its_place_and_reads_back(monitors):
    assert monitors(("id", 2, "-1920 0 1920 1080")) == ["display:2:-1920,0,1920,1080"]
    assert monitors(("parse", "display:2:-1920,0,1920,1080"), ("parse", "display:2:-1920,0,0,1080"),
                    ("parse", "display:0:0,0,1,1"), ("parse", "display:17:0,0,1,1"),
                    ("parse", "display:2:a,0,1,1"), ("parse", "4312-1337"), ("parse", "display:2:0,0,1"),
                    ("parse", "display:+2:0,0,1,1")) == [
        "2 -1920 0 1920 1080", "no", "no", "no", "no", "no", "no", "no"]


def test_a_chosen_display_is_found_only_where_it_was(monitors):
    assert monitors(("find", DESK, "-1920 0 1920 1080"), ("find", DESK, "0 0 1920 1080"),
                    ("find", DESK, "1920 0 1920 1080"), ("find", PRIMARY, "-1920 0 1920 1080")) == ["1", "0", "-1", "-1"]
