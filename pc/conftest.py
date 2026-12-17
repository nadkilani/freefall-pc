import sys

# fixture_test.py drives a real Win32 window with the packaged runtime; verify.ps1 runs it on Windows.
collect_ignore = [] if sys.platform == "win32" else ["fixture_test.py"]
