"""Japanese Rewrite+ PC, SiglusEngine 1.1.101.0 (i386)."""

from pathlib import Path

GAME_ID = "rewrite"
IMAGE_NAME = "SiglusEngine.exe"
IMAGE_SHA256 = "739153681fbb0bc1d98f8a41f4e4ee94b35b01c4f61f47b99ba9bbd97ccc5570"
SCRIPT = Path(__file__).with_name("rewrite.js")
MUSIC_SCRIPT = SCRIPT.with_name("music.js")


def observe_music(context, cancel):
    from .music import observe
    return observe(context, cancel)
