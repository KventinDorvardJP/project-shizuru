import json
from pathlib import Path

from .sen3_identity import ScriptResources

GAME_ID = "sen3"
IMAGE_NAME = "ed8_3_PC_JP.exe"
IMAGE_SHA256 = "d9016f20dc5b7edee40c1e8128d8badc0103491296b343984d687e2317411f53"
SCRIPT = Path(__file__).with_name("sen3.js")
PREFIX_COMPOSITIONS = json.loads(SCRIPT.with_name("sen3_prefix_compositions.json").read_text(encoding="utf-8"))


def prefix_composition_source():
    return "const SHIZURU_PREFIX_COMPOSITIONS = " + json.dumps(PREFIX_COMPOSITIONS) + ";\n"


def capture_source(*before):
    scripts = [SCRIPT.with_name(name) for name in (*before, "sen3_identity.js")] + [SCRIPT]
    return prefix_composition_source() + "\n".join(script.read_text(encoding="utf-8") for script in scripts)


def script_resources(image):
    return ScriptResources(image.parent.parent.parent / "data" / "scripts", IMAGE_SHA256)


def observe_music(context, cancel):
    from .sen3_music import observe
    return observe(context, cancel)


def is_music_menu_heading(text, event):
    # #76 Backstory heading can persist after returning to the title screen.
    # Ordinary story text can have the same unsupported-controls result.
    return (text == "【プレストーリー】" and event.get("type") == "active-page"
            and event.get("state") == "unavailable" and event.get("position_source") == "native-qualified"
            and event.get("position_revision") == 1 and event.get("dismissal_bound") is False
            and event.get("visits") == 0 and event.get("cells") == []
            and event.get("detail") == "page uses controls outside the ordinary geometry path")
