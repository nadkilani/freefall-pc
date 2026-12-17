"""Build checked bytecode for the packaged worker's startup imports only."""
from importlib.util import MAGIC_NUMBER, cache_from_source, source_hash
from pathlib import Path
import py_compile
import sys


def main():
    runtime = Path(sys.executable).resolve().parent
    if not sys.flags.isolated or not (runtime / "bridge.py").is_file():
        raise SystemExit("Run this with the staged runtime's python.exe -I -B")

    import bridge  # noqa: F401  Collect the startup imports without running a task.
    from freefall_pc.worker import warm_up

    # Every task imports all features first (worker.run); a Live session also
    # imports the brain's Live modules, which a warm worker loads ahead (--warm).
    warm_up()

    sources = set()
    for name, module in list(sys.modules.items()):
        filename = getattr(module, "__file__", None)
        if name in {"__main__", "bridge"} or not filename or not filename.endswith(".py"):
            continue
        source = Path(filename).resolve()
        if source.is_relative_to(runtime) and source.is_file():
            sources.add(source)

    if not sources:
        raise SystemExit("No startup sources found in the embedded runtime")
    for source in sorted(sources):
        if sys.argv[1:] == ["--check"]:
            cache = Path(cache_from_source(str(source)))
            header = MAGIC_NUMBER + (3).to_bytes(4, "little") + source_hash(source.read_bytes())
            if cache.read_bytes()[:16] != header:
                raise SystemExit(f"Missing checked hash or stale bytecode for {source}")
            continue
        py_compile.compile(
            str(source), dfile=source.relative_to(runtime).as_posix(), doraise=True,
            invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH,
        )
    action = "Verified" if sys.argv[1:] == ["--check"] else "Precompiled"
    print(f"{action} {len(sources)} worker startup modules")


if __name__ == "__main__":
    main()
