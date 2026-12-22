"""Write publishable artifacts. Nothing with an email or a home path gets through."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

EMAIL = re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}")


class PrivateDataError(ValueError):
    pass


def find_private_data(text: str, home: Path | None = None) -> list[str]:
    """Names of the kinds of private data found, never the data itself."""
    home = home or Path.home()
    # Any separator counts: C:\\Users\\x in JSON, /c/Users/x in Git Bash, C--Users-x in session folders.
    home_pattern = r"[\\/:-]+".join(map(re.escape, home.parts[-2:]))
    found = ["email"] if EMAIL.search(text) else []
    return found + (["home path"] if re.search(home_pattern, text, re.IGNORECASE) else [])


def write_artifact(path: Path, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    found = find_private_data(text)
    if found:
        raise PrivateDataError(f"{path.name} contains private data: {', '.join(found)}")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace in one step, so a killed process never leaves half a file where results were.
    draft = path.with_name(path.name + ".tmp")
    draft.write_text(text, encoding="utf-8", newline="\n")
    os.replace(draft, path)
