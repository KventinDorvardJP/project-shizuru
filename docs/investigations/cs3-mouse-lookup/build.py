"""Build a private presenter using the checked-in tracker and four diagnostic insertions."""

from pathlib import Path
import shutil
import subprocess

here = Path(__file__).resolve().parent
root = here.parents[2]
native = root / "overlay/native"
output = root / ".local/i25-presenter"
output.mkdir(parents=True, exist_ok=True)
for name in ("Presenter.csproj", "Win32.cs", "LayeredOverlay.cs"):
    shutil.copyfile(native / name, output / name)
shutil.copyfile(here / "PointerProbe.cs", output / "PointerProbe.cs")
source = (native / "Program.cs").read_text(encoding="utf-8")
for old, new in (
    ("sealed class Tracker", "sealed partial class Tracker"),
    ("lookupGate = nextGate;", "StopPointer();\n        lookupGate = nextGate;"),
    ("shift = held;", "PollPointer(held);\n        shift = held;"),
    ("timer.Dispose();", "StopPointer();\n        marker.Dispose();\n        timer.Dispose();"),
):
    if source.count(old) != 1:
        raise ValueError(f"Review the tracker insertion at {old}")
    source = source.replace(old, new)
(output / "Program.cs").write_text(source, encoding="utf-8")
subprocess.run(["dotnet", "build", "Presenter.csproj", "-c", "Release"], cwd=output, check=True)
