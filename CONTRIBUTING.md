# Contributing

Thanks for helping. A few rules keep this project safe to run on people's machines.

## Setup

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python -m pytest
```

### Jump Master (Windows desktop app in `pc/`)

Jump Master is the Windows 11 x64 WPF app under `pc/`, backed by the Python worker (`pc/freefall_pc/`) and the native Rust client (`clients/windows/`).

You can verify changes to `pc/` on **Linux or macOS** without a Windows machine:

```bash
pc/check.sh          # XAML parse, Bind.cs generation, C# 5 compile check, all pc/ pytest suites
pc/check.sh --rust   # also Rust client/core tests and Windows-target clippy (-D warnings)
pc/check.sh --all    # also the full Python test suite
```

On **Windows**, run the full build, packaging, and Win32 fixture verification in PowerShell 7:

```powershell
./pc/engine.ps1
./pc/ui.ps1
./pc/package.ps1
./pc/verify.ps1 -Fixture
```

Key rules for `pc/` contributions (details in [pc/ARCHITECTURE.md](pc/ARCHITECTURE.md) and [pc/DESIGN.md](pc/DESIGN.md)):

- **C# 5 only.** `pc/ui.ps1` compiles with `.NET Framework 4.8` `csc.exe`. Avoid C# 6+ syntax (`$"..."`, `?.`, `nameof`, `out var`, expression-bodied members, auto-property initializers, pattern matching). `pc/check.sh` enforces this on Linux.
- **Tokens and wording.** Never hardcode colours, fonts, sizes, spacing, or radii outside `pc/Theme.cs` and `pc/Ui.cs` (`pc/tests/test_tokens.py`). Follow sentence case and plain wording (`pc/tests/test_words.py`).
- **Keep merges clean.** Put new features in new files under `pc/features/` and `pc/freefall_pc/features/` using the existing extension points instead of editing `App.cs`, `Companion.cs`, `Main.xaml`, or `worker.py`.
- **Keep Win32 calls behind platform checks.** Test event encoding with fake dispatchers, use synthetic frames, and bind local test servers to `127.0.0.1` only. The Swift app builds on macOS only.

## The merge gate: `make ci`

Nothing merges unless `make ci` passes. CI runs the same targets, one job per
part, on every pull request (macOS and Linux; Windows runs the same pytest and
cargo commands). It stops at the first problem:

| Part | Target | What it checks |
| --- | --- | --- |
| Lint | `make ci-lint` | `ruff check`, `ruff format --check`, `cargo fmt --check`; mypy prints its error count (report only for now) |
| Schema | `make ci-schema` | the protocol schema is valid, its examples validate, the brain's frames match it |
| Python | `make ci-python` | every test, with line coverage at or above the floor in the Makefile (macOS) |
| Rust | `make ci-rust` | `cargo clippy -D warnings` (also for the Windows backends), every client test |
| Swift | `make ci-swift` | `swift build` and `swift test` (macOS only) |
| Security | `make ci-security` | gitleaks on the full history; pip-audit on every pin and lock; cargo-deny (advisories, licenses, crates.io only); actionlint, zizmor and the workflow policy; the leak scan |

`make fmt` formats Python and Rust and applies the safe lint fixes. The tools
are pinned and checksum-verified into `.tools/` by `scripts/ci/tools.sh`
(`make tools`); Rust is the pinned toolchain from rustup (`rustup toolchain
install 1.98.1 --component clippy,rustfmt` and `rustup target add
x86_64-pc-windows-msvc --toolchain 1.98.1`).

Run `make tools` to install the full set. Individual CI targets install only
their required binaries and share the same pinned Python tools environment
when needed. The standalone `make ci-leaks` and `make ci-conflicts` scans
use an existing project interpreter or Python 3.11+ on the path.
`make ci-workflows` checks the tool selection. To run just that check
offline, use `sh scripts/ci/test_tools.sh`.

Workflow policy (checked by `make ci-workflows`): no `pull_request_target`,
every action pinned by full commit SHA, a read-only token by default, a
timeout on every job, no `continue-on-error`. A test that cannot pass on
Windows yet is skipped by name in `tests/conftest.py` with its reason and
issue, never the whole job.


## Pull requests

One purpose per pull request, small enough to read in one sitting, with the evidence in the
description. The [template](.github/pull_request_template.md) asks for what a reviewer needs:
what and why, how it was checked and where, what was not checked, the risk and how to undo it.

Coding agents, and people working with one, also follow [AGENTS.md](AGENTS.md): how to size
and split a change, what counts as evidence, and what an agent may not do. `CLAUDE.md` only
points at that file.

## Rules

1. **Tests stay offline.** No network, no real screen injection. Use `providers/fake.py`, `decide/fake.py`, `httpx.MockTransport` and synthetic frames.
2. **Dry-run stays the default.** Anything that injects input must go through `act/executor.py`, the safety gate and the kill switch.
3. **No vendor SDKs.** Provider adapters use httpx directly and follow `providers/base.py` (`create(model, config)`, set `self.timing`, never put keys in errors).
4. **No remote telemetry or analytics,** ever. Local JSONL only.
5. **Pin exact versions** for any new dependency and explain why it is needed.
6. **No secrets in code, tests, fixtures or git history.**

## Adding a provider

1. Add `src/freefall/providers/<vendor>.py` with `create(model, config) -> Provider`.
2. Register the vendor alias in `providers/__init__.py` (`VENDORS`).
3. Add a key env var default in `config.py` (`DEFAULT_KEY_ENVS`) and a base URL if needed.
4. Add a mocked streaming test in `tests/test_providers.py`.

## Adding a decider

Implement `decide/base.py`'s `Decider` protocol in `decide/<name>.py` with `create(spec_rest, config)`, register it in `decide/__init__.py`, and test it with a mocked transport.

## Windows and Linux clients

The Windows and Linux clients are Rust, in `clients/` (shared core plus one
crate per OS); every test runs on any OS with fake backends:
`make test-clients`. The wire protocol is `protocol/freefall-protocol.v1.json`;
change it first, then the brain and the clients (`make test-protocol`). Layout,
technology choice and the first tasks per OS: `clients/MONOREPO.md`.

## Style

Python 3.11+, type hints, small modules, plain docstrings that say why. Run `make ci` before sending a change.
