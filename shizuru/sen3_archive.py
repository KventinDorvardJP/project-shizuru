"""Command-line entry point for private CS3 archive maintenance."""

from .engines.phyre.sen3.sen3_archive import main


if __name__ == "__main__":
    raise SystemExit(main())
