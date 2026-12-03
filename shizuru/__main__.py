import argparse
import struct
import sys

from . import sen3
from .capture import CaptureError, run_capture


def main():
    parser = argparse.ArgumentParser(description="Capture Japanese Cold Steel III dialogue.")
    parser.parse_args()
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        parser.exit(1, "Shizuru requires Windows and x64 CPython 3.12.\n")

    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", newline="\n")

    try:
        import frida
    except ImportError as error:
        parser.exit(1, f"Cannot import Frida. Install requirements.txt in the project venv: {error}\n")

    if frida.__version__ != "17.30.1":
        parser.exit(1, "Shizuru requires frida==17.30.1. Install requirements.txt.\n")

    try:
        run_capture(frida, sen3)
    except KeyboardInterrupt:
        print("Capture stopped.", file=sys.stderr)
    except (
        CaptureError, OSError, frida.InvalidOperationError, frida.InvalidArgumentError,
        frida.PermissionDeniedError, frida.ProcessNotRespondingError,
        frida.NotSupportedError, frida.TimedOutError, frida.TransportError,
    ) as error:
        parser.exit(1, f"Capture stopped: {error}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
