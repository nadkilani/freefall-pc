import sys

# fixture_test.py and review_test.py drive a real Win32 window with the packaged runtime;
# verify.ps1 -Fixture runs them on Windows. bench_screen.py is a manual benchmark (pc/README.md).
collect_ignore = [] if sys.platform == "win32" else ["fixture_test.py", "review_test.py"]
