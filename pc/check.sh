#!/usr/bin/env bash
# Checks for the Windows app that run on Linux or macOS. The real build and the
# fixture test need Windows: see .github/workflows/windows.yml.
#   pc/check.sh            C# compile check, XAML parse, bridge tests
#   pc/check.sh --rust     also Rust client tests and the Windows-target lint
#   pc/check.sh --all      also the whole Python suite
set -euo pipefail
cd "$(dirname "$0")/.."
DOTNET="${DOTNET:-$(command -v dotnet || echo /opt/dotnet/dotnet)}"
PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
mkdir -p .tools/check
echo "== XAML and bindings"
python3 pc/bind.py pc/Main.xaml .tools/check/Bind.cs
echo "== C# 5 compile check (net48 reference assemblies)"
"$DOTNET" build pc/check/check.csproj -v q --artifacts-path "$PWD/.tools/check/artifacts" \
  -p:Repo="$PWD" -p:BindFile="$PWD/.tools/check/Bind.cs" 2>&1 | grep -E "error|warning CS|Build succeeded|Error\(s\)" | sort -u
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "C# compile check failed"; exit 1; }
echo "== C# 5 compile check, fixture gesture test build (ui.ps1 -GestureTest)"
"$DOTNET" build pc/check/check.csproj -v q --artifacts-path "$PWD/.tools/check/artifacts-gesture" \
  -p:Repo="$PWD" -p:BindFile="$PWD/.tools/check/Bind.cs" -p:DefineConstants=GESTURE_TEST 2>&1 | grep -E "error|warning CS|Build succeeded|Error\(s\)" | sort -u
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "C# gesture build check failed"; exit 1; }
echo "== Bridge tests"
"$PY" -B -m pytest -p no:cacheprovider -q --no-header pc/
if [ "${1:-}" = "--rust" ] || [ "${1:-}" = "--all" ]; then
  TC="${RUST_TOOLCHAIN:-1.98.1}"
  echo "== Rust client tests"
  rustup run "$TC" cargo test --locked --manifest-path clients/Cargo.toml -p freefall-windows -p freefall-client-core -p freefall-protocol 2>&1 | grep -E "^test result|FAILED|panicked|error(\[|:)" || true
  rustup run "$TC" cargo test --locked --manifest-path clients/Cargo.toml -p freefall-windows -p freefall-client-core -p freefall-protocol >/dev/null 2>&1 || { echo "Rust tests failed"; exit 1; }
  echo "== Windows-target lint"
  rustup run "$TC" cargo clippy --locked --manifest-path clients/Cargo.toml --workspace --all-targets --target x86_64-pc-windows-msvc -- -D warnings 2>&1 | tail -3
  [ "${PIPESTATUS[0]}" -eq 0 ] || { echo "Windows-target lint failed"; exit 1; }
  rustup run "$TC" cargo clippy --locked --manifest-path clients/Cargo.toml --workspace --all-targets --target x86_64-pc-windows-msvc --features freefall-windows/fixture-gestures -- -D warnings 2>&1 | tail -3
  [ "${PIPESTATUS[0]}" -eq 0 ] || { echo "Windows-target lint (fixture gestures) failed"; exit 1; }
fi
if [ "${1:-}" = "--all" ]; then
  echo "== Python suite"
  "$PY" -m pytest -p no:cacheprovider -q --no-header
fi
echo "pc/check.sh: PASS"
