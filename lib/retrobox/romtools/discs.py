"""Which other files a disc image or a playlist needs."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from pathlib import Path

# The line of a text image that names a file, as "name" or as name
_REFERENCES: Final = {
    ".cue": re.compile(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))', re.IGNORECASE),
    ".gdi": re.compile(r'^\s*\d+\s+\d+\s+\d+\s+\d+\s+(?:"([^"]+)"|(\S+))'),
    ".m3u": re.compile(r"^\s*(?!#)(\S.*?)\s*$"),
}
# Images whose data is in files with the same name
_SIBLINGS: Final = {".ccd": (".img", ".sub"), ".mds": (".mdf",)}


def referenced_files(image: Path) -> list[Path]:
    """The files ``image`` needs, following playlists. Some of them may not exist."""
    suffix = image.suffix.lower()
    if suffix in _SIBLINGS:
        siblings = (image.with_suffix(ending) for ending in _SIBLINGS[suffix])
        return [sibling for sibling in siblings if sibling.is_file()]
    pattern = _REFERENCES.get(suffix)
    if pattern is None or not image.is_file():
        return []
    found: list[Path] = []
    for line in image.read_text(encoding="utf-8-sig", errors="surrogateescape").splitlines():
        match = pattern.match(line)
        if match is None:
            continue
        name = next(group for group in match.groups() if group is not None)
        entry = image.parent / name.replace("\\", "/")
        found.append(entry)
        # a playlist lists images with files of their own (never other playlists)
        if suffix == ".m3u" and entry.suffix.lower() != ".m3u":
            found.extend(referenced_files(entry))
    return found
