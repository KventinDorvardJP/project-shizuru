"""Compatibility entry point for the CS3 official English reader."""

from .engines.phyre.sen3.sen3_localization import (
    OfficialEnglishReader, OfficialPage, Unavailable, UnavailablePage, main,
)


if __name__ == "__main__":
    raise SystemExit(main())
