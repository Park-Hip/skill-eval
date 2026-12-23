"""Write publishable artifacts. Nothing with an email or a home path gets through.

Text that a model wrote is cleaned with `remove_private_data` before it goes into an artifact.
The scan in `write_artifact` is the last guard, for whatever was not cleaned.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

DOMAIN = r"@(?:[\w-]+\.)+[A-Za-z]{2,}"
EMAIL = re.compile(r"[\w.+-]+" + DOMAIN)
# Also a domain right after a line break or tab, which the scan of the written JSON reads as an
# address, because the letter of the escape sequence stands before the @.
EMAIL_IN_TEXT = re.compile(r"(?:[\w.+-]+|(?<=[\x00-\x1f]))" + DOMAIN)
REMOVED, REMOVED_BY_READER = "[removed]", "[removed by reader]"
"""What private text becomes. The two differ so that private text in a quote given by the
extractor or the judge can never pass for a quote of an answer that had something removed from it."""


class PrivateDataError(ValueError):
    pass


def find_private_data(text: str, home: Path | None = None) -> list[str]:
    """Names of the kinds of private data found, never the data itself."""
    found = ["email"] if EMAIL.search(text) else []
    return found + (["home path"] if _home_pattern(home).search(text) else [])


def remove_private_data(value: Any, placeholder: str, home: Path | None = None) -> tuple[Any, list[str]]:
    """Return a copy of JSON data with each private passage replaced, and where that was done.

    Keys are cleaned as well as strings. The paths are safe to publish: they use the cleaned keys.
    """
    home_pattern = _home_pattern(home)
    removed: list[str] = []

    def clean(text: str) -> str:
        return home_pattern.sub(placeholder, EMAIL_IN_TEXT.sub(placeholder, text))

    def walk(item: Any, path: str) -> Any:
        if isinstance(item, str):
            if (cleaned := clean(item)) != item:
                removed.append(path)
            return cleaned
        if isinstance(item, dict):
            kept = {}
            for name, part in item.items():
                cleaned = clean(name)
                inner = f"{path}.{cleaned}" if path else cleaned
                if cleaned != name:
                    removed.append(inner)
                kept[cleaned] = walk(part, inner)
            return kept
        if isinstance(item, list):
            return [walk(part, f"{path}[{i}]") for i, part in enumerate(item)]
        return item

    return walk(value, ""), removed


def _home_pattern(home: Path | None) -> re.Pattern[str]:
    """Someone's home folder with any separator: C:\\Users\\x in JSON, /c/Users/x, /home/x, C--Users-x.

    This machine's home is matched wherever it lies. Another machine's is known by where homes
    usually are, so that the scan in CI catches the path of the operator too.
    """
    parts = (home or Path.home()).parts[-2:]
    this_one = r"[\\/:-]+".join(map(re.escape, parts))
    # Only after a separator, so that the words alone are ordinary text.
    any_other = r"(?<=[\\/])(?:Users|home)[\\/]+[\w.-]+|(?<=--)Users-[\w.]+"
    return re.compile(f"{this_one}|{any_other}", re.IGNORECASE)


def write_artifact(path: Path, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    found = find_private_data(text)
    if found:
        raise PrivateDataError(f"{path.name} contains private data: {', '.join(found)}")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Replace in one step, so a killed process never leaves half a file where results were.
    draft = path.with_name(path.name + ".tmp")
    with draft.open("w", encoding="utf-8", newline="\n") as file:
        file.write(text)
        # On the disk before it takes the old file's place, so a power cut cannot leave it empty.
        file.flush()
        os.fsync(file.fileno())
    os.replace(draft, path)
