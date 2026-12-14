"""Compatibility entry point for CS3 specimen replay."""

from .engines.phyre.sen3.sen3_specimen_replay import inspect, main, read_specimen, renderer_cells, verify_image


if __name__ == "__main__":
    raise SystemExit(main())
