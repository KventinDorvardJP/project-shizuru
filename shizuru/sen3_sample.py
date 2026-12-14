"""Compatibility entry point for the CS3 native positioning sampler."""

from .engines.phyre.sen3.sen3_sample import main


if __name__ == "__main__":
    raise SystemExit(main())
