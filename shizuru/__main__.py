import argparse
import struct
import sys
from uuid import UUID

from .capture import CaptureError, run_capture


def main():
    parser = argparse.ArgumentParser(description="Capture Japanese dialogue from Cold Steel III or Rewrite+.")
    parser.add_argument("--game", choices=("sen3", "rewrite"), default="sen3",
                        help="sen3 for Cold Steel III (default), rewrite for Rewrite+")
    parser.add_argument("--indices", action="store_true",
                        help="show native character borders and indices for Rewrite+")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--native-positioning", action="store_true",
                      help="write experimental CS3 active-page geometry as JSON on stderr")
    mode.add_argument("--overlay-backend", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-log", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-lookup", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-ost-cards", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-mouse-lookup", type=UUID, help=argparse.SUPPRESS)
    parser.add_argument("--overlay-ocr", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-hybrid-ocr", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-official-index", help=argparse.SUPPRESS)
    parser.add_argument("--overlay-rewrite-english", choices=("strict", "record-candidate"), help=argparse.SUPPRESS)
    parser.add_argument("--overlay-auto-subtitles", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--shadow-native", action="store_true",
                        help="observe additional CS3 native geometry for diagnostics")
    parser.add_argument("--ost", action="store_true",
                        help="print CS3 streaming music or Rewrite+ BGM candidates in the terminal")
    parser.add_argument("--specimens", action="store_true",
                        help="collect bounded private CS3 native positioning specimens")
    args = parser.parse_args()
    if args.game == "rewrite":
        if args.indices and args.overlay_backend:
            parser.error("--indices and --overlay-backend use separate presenters.")
        supported = {"game", "indices", "overlay_backend", "overlay_log", "overlay_lookup",
                     "overlay_rewrite_english", "ost", "overlay_ost_cards"}
        for name, value in vars(args).items():
            if name not in supported and value is not None and value is not False:
                option = "--" + name.replace("_", "-")
                parser.error(f"{option} requires --game sen3.")
    elif args.indices:
        parser.error("--indices requires --game rewrite.")
    if args.overlay_rewrite_english and not (args.game == "rewrite" and args.overlay_backend):
        parser.error("--overlay-rewrite-english requires --game rewrite and --overlay-backend")
    if args.overlay_log and not args.overlay_backend:
        parser.error("--overlay-log requires --overlay-backend")
    if args.overlay_lookup and not args.overlay_backend:
        parser.error("--overlay-lookup requires --overlay-backend")
    if args.overlay_ost_cards and not (args.overlay_backend and args.ost):
        parser.error("--overlay-ost-cards requires --overlay-backend and --ost")
    if args.overlay_mouse_lookup is not None and not (args.overlay_backend and args.overlay_lookup):
        parser.error("--overlay-mouse-lookup requires the overlay with lookup")
    if args.overlay_official_index is not None and not args.overlay_backend:
        parser.error("--overlay-official-index requires --overlay-backend")
    if args.overlay_auto_subtitles and args.overlay_official_index is None:
        parser.error("--overlay-auto-subtitles requires --overlay-official-index")
    if args.overlay_ocr and not (args.overlay_backend and (args.overlay_lookup or args.specimens)):
        parser.error("--overlay-ocr requires the overlay with lookup or specimens")
    if args.overlay_hybrid_ocr and not args.overlay_ocr:
        parser.error("--overlay-hybrid-ocr requires --overlay-ocr")
    if args.shadow_native and not (args.native_positioning or args.overlay_backend):
        parser.error("--shadow-native requires --native-positioning or the overlay")
    if args.specimens and not (args.native_positioning or args.overlay_backend):
        parser.error("--specimens requires --native-positioning or the overlay")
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

    limits = None
    if args.specimens:
        from .engines.phyre.sen3.sen3_specimens import SpecimenLimits, SpecimenWriter
        try:
            limits = SpecimenLimits.from_environment(ocr=args.overlay_ocr)
        except ValueError as error:
            parser.error(str(error))

    try:
        if args.game == "rewrite":
            from .engines.siglus.rewrite import rewrite as adapter
        else:
            from .engines.phyre.sen3 import sen3 as adapter

        music_options = {"ost": True} if args.ost else {}
        if args.indices:
            from .engines.siglus.rewrite.diagnostics import overlay, positioning_source
            run_capture(frida, adapter, source=positioning_source(), overlay=overlay, **music_options)
        elif args.overlay_backend and args.game == "rewrite":
            from .overlay_backend import run_rewrite_overlay_backend
            run_rewrite_overlay_backend(frida, logging=args.overlay_log, lookup=args.overlay_lookup,
                                        english=args.overlay_rewrite_english, ost_cards=args.overlay_ost_cards,
                                        **music_options)
        elif args.overlay_backend:
            from .overlay_backend import run_overlay_backend
            run_overlay_backend(frida, logging=args.overlay_log, lookup=args.overlay_lookup, shadow=args.shadow_native,
                                mouse_lookup=args.overlay_mouse_lookup,
                                specimens=limits, ocr=args.overlay_ocr, hybrid_ocr=args.overlay_hybrid_ocr,
                                official_index=args.overlay_official_index, auto_subtitles=args.overlay_auto_subtitles,
                                ost_cards=args.overlay_ost_cards, **music_options)
        elif args.native_positioning:
            from .engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source
            run_capture(frida, adapter, source=positioning_source(shadow=args.shadow_native, specimens=args.specimens),
                        diagnostics_factory=lambda: ActivePageDiagnostics(shadow=args.shadow_native),
                        specimen_factory=(lambda *args: SpecimenWriter(limits, *args)) if limits else None,
                        **music_options)
        else:
            run_capture(frida, adapter, **music_options)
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
