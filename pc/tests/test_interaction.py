"""Run the offline Workspace calculations without WPF or desktop access."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


def test_interaction_rules(tmp_path):
    dotnet = os.environ.get("DOTNET") or shutil.which("dotnet")
    if not dotnet and Path("/opt/dotnet/dotnet").exists():
        dotnet = "/opt/dotnet/dotnet"
    if not dotnet:
        pytest.skip("requires the .NET SDK")
    env = dict(os.environ, DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_NOLOGO="1", NuGetAudit="false")
    project = Path(__file__).resolve().parents[1] / "check/interaction/interaction.csproj"
    subprocess.run(
        [dotnet, "build", str(project), "--artifacts-path", str(tmp_path), "-v", "q"],
        env=env,
        check=True,
        timeout=180,
    )
    subprocess.run(
        [dotnet, str(tmp_path / "bin/interaction/debug/interaction.dll")],
        env=env,
        check=True,
        cwd=tmp_path,
        timeout=30,
    )
