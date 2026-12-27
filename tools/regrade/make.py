import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VIEWER = ROOT / "viewer"
OWN = ("index.html", "harness.js", "compare.js", "draft-key.json")
SHARED = ("parts.js", "claude.js")


def make(folder: Path) -> None:
    folder = folder.resolve()
    if any(folder.is_relative_to(ROOT / name) for name in ("viewer", "site")):
        raise SystemExit("the harness is never part of the published site")
    folder.mkdir(parents=True, exist_ok=True)
    for name in OWN:
        shutil.copy2(HERE / name, folder / name)
    for name in SHARED:
        shutil.copy2(VIEWER / name, folder / name)
    shutil.copytree(VIEWER / "tu-cham", folder / "tu-cham", dirs_exist_ok=True)
    shutil.copytree(VIEWER / "data" / "vi-du", folder / "data" / "vi-du", dirs_exist_ok=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python tools/regrade/make.py <output folder>")
    make(Path(sys.argv[1]))
