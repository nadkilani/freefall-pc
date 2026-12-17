"""Resume after a closed or replaced app (#2) and changes of a running task (#7),
the app's decisions checked on Linux.

pc/features/TaskChangeRules.cs is pure; this test builds it with
pc/features/HandsFreeRules.cs and a small driver (C# 5, .NET 8 SDK, offline):
Resume continues only in the instance the task was paused in, and a closed or
replaced app (same name, new instance) asks for the app again; Stop instead of
Resume starts nothing; the record of a change; and a spoken change can never
approve anything. The WPF side runs on the Windows runner (Check_ResumeTarget,
Check_Correction)."""
import os
from pathlib import Path
import re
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
    <Compile Include="{rules}" />
    <Compile Include="{spoken}" />
    <Compile Include="Driver.cs" />
  </ItemGroup>
</Project>
"""

DRIVER = """using System;
using System.Globalization;

static class Driver {
    static string N(string s){return s=="-"?null:s;}
    static bool B(string s){return s=="1";}
    static int Main(){
        string line;
        while((line=Console.In.ReadLine())!=null){
            var p=line.Split('|');
            switch(p[0]){
                case "resume": Console.WriteLine(TaskChange.Resume(N(p[1]),N(p[2]),B(p[3]),B(p[4]))); break;
                case "record": Console.WriteLine(String.Join(" · ",TaskChange.Record(Int32.Parse(p[1]),Int32.Parse(p[2]),Int32.Parse(p[3])))); break;
                case "same": Console.WriteLine(TaskChange.SameTask(N(p[1]),Int32.Parse(p[2]),N(p[3]),Int32.Parse(p[4]))); break;
                case "heard":
                    string request;
                    var intent=Spoken.Classify(p[1],Single.Parse(p[2],CultureInfo.InvariantCulture),false,true,out request);
                    // listening, busy, reviewing, no draft, answering (a change is offered)
                    Console.WriteLine(intent+" "+Spoken.Decide(intent,true,true,B(p[3]),false,true)+" "+request);
                    break;
            }
        }
        return 0;
    }
}
"""


@pytest.fixture(scope="module")
def rules(tmp_path_factory):
    if not Path(DOTNET).exists() and not shutil.which(DOTNET):
        pytest.skip("no .NET SDK")
    work = tmp_path_factory.mktemp("resume")
    (work / "resume.csproj").write_text(PROJECT.format(rules=PC / "features" / "TaskChangeRules.cs",
                                                       spoken=PC / "features" / "HandsFreeRules.cs"), encoding="utf-8")
    (work / "Driver.cs").write_text(DRIVER, encoding="utf-8")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1")
    build = subprocess.run([DOTNET, "build", str(work / "resume.csproj"), "-v", "q", "-o", str(work / "out")],
                           capture_output=True, text=True, env=env, timeout=600)
    assert build.returncode == 0, build.stdout + build.stderr

    def run(*cases):
        out = subprocess.run([DOTNET, str(work / "out" / "resume.dll")], input="\n".join("|".join(map(str, c)) for c in cases) + "\n",
                             capture_output=True, text=True, env=env, timeout=60)
        assert out.returncode == 0, out.stderr
        return [s.strip() for s in out.stdout.split("\n") if s.strip()]
    return run


def test_resume_continues_only_in_the_instance_it_was_paused_in(rules):
    paused = "4242-1"
    out = rules(("resume", paused, paused, 1, 1),        # still running: approval as before
                ("resume", paused, paused, 0, 0),        # closed
                ("resume", paused, "4242-2", 0, 1),      # replaced: same name, new instance, chosen again
                ("resume", paused, "4242-2", 0, 0),      # the other choice closed too
                ("resume", paused, "-", 1, 0))           # nothing chosen
    assert out == ["Same", "Gone", "Other", "Gone", "None"]


def test_a_replaced_app_is_never_the_same_one(rules):
    # The new instance has the old one's name; only its identity counts, and the
    # paused identity is gone, so Resume cannot fall through to it by itself.
    assert rules(("resume", "4242-1", "4242-1", 0, 1)) == ["Gone"]


def test_the_record_of_a_change(rules):
    assert rules(("record", 1, 0, 1), ("record", 2, 1, 3), ("record", 0, 0, 0)) == [
        "1 step kept · 1 step dropped",
        "2 steps kept · 1 step to check on screen · 3 steps dropped",
        "No steps ran yet"]


def test_a_change_never_moves_the_task_to_another_app_or_mode(rules):
    assert rules(("same", "4242-1", 0, "4242-1", 0), ("same", "4242-1", 0, "5000-1", 0),
                 ("same", "4242-1", 0, "4242-1", 2), ("same", "-", 0, "-", 0)) == ["True", "False", "False", "False"]


def test_a_spoken_change_goes_the_typed_way_and_never_approves(rules):
    out = rules(("heard", "Jump Master put the legend on the right", 0.9, 0),
                # With no review open, a line that starts with "approve" is an ordinary task.
                ("heard", "Jump Master approve", 0.9, 0),
                ("heard", "Jump Master yes go ahead", 0.9, 0),
                ("heard", "Jump Master allow it", 0.9, 0),
                # While an approval or review is open nothing spoken is taken, not even a change.
                ("heard", "Jump Master put the legend on the right", 0.9, 1),
                ("heard", "Jump Master approve", 0.9, 1))
    assert out[:4] == ["Directed Answer put the legend on the right", "Directed Answer approve",
                       "Directed Answer yes go ahead", "Directed Answer allow it"]
    assert out[4].split()[:2] == ["Directed", "Ignore"]
    assert out[5].split()[:2] == ["Directed", "Ignore"], "speech never answers an open review"


def _code(name):
    text = (PC / "features" / name).read_text(encoding="utf-8")
    return re.sub(r"//[^\n]*", "", text)


@pytest.mark.parametrize("name", ["Correction.cs", "ResumeTarget.cs", "TaskChangeRules.cs"])
def test_these_features_have_no_way_to_approve(name):
    code = _code(name)
    for word in ("DialogResult=true", "DialogResult = true", "Approve(", "\"review\"", "\"approve\"", "Decide(true"):
        assert word not in code, (name, word)


def test_a_change_goes_out_only_as_the_correct_op():
    code = _code("Correction.cs")
    assert re.findall(r'Send\("(\w+)"', code) == ["correct"]


def test_stop_instead_of_resume_starts_nothing():
    # Stop on a paused task ends it in the app (Session.cs) and never runs it:
    # the resume check (ResumeTarget.cs) is only reached from Run(resume).
    code = _code("ResumeTarget.cs")
    assert "AddRunCheck(" in code and "Run(" not in code.replace("AddRunCheck(", "")
