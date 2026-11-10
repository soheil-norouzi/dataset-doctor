"""
``--exclude`` patterns: which files a user asked the scanner to leave out.

The rules are deliberately small and documented, because a pattern language that
surprises the user is worse than no pattern language at all - a silent exclusion
turns a report into a claim about less data than the reader thinks.

A pattern is matched against the path **relative to the dataset root**, using
``/`` as the separator on every platform:

* ``*`` matches any run of characters *inside one folder name*.
* ``**`` matches any run of characters *including* the separators.
* ``?`` matches exactly one character inside a folder name.
* Character classes (``[abc]``, ``[!abc]``) work as in the shell.

Two conveniences follow from how a dataset is usually organised:

* A pattern without ``/`` is tried against **every component** of the path, so
  ``__pycache__`` or ``*.tmp`` removes matching files at any depth.
* A pattern is tried against **every prefix** of the path, so excluding a
  folder (``logs`` or ``data/raw``) also excludes everything below it.

Matching is case-sensitive on every platform: ``*.CSV`` and ``*.csv`` are two
different patterns, and a report produced on Linux can be reproduced on Windows.
"""

from fnmatch import fnmatchcase
from pathlib import PurePosixPath
from typing import Iterable, Sequence


def normalize_patterns(patterns: Iterable[str]) -> tuple[str, ...]:
    """
    Clean the patterns once, so the scan and the report agree about them.

    Surrounding whitespace is dropped, backslashes become forward slashes (so a
    pattern copied from a Windows path still works), trailing slashes and a
    leading ``./`` are removed, and duplicates keep their first position. Empty
    patterns are discarded: ``--exclude ""`` is a typo, not "exclude nothing".
    """
    cleaned: list[str] = []

    for pattern in patterns:
        text = pattern.strip().replace("\\", "/")
        while "//" in text:
            text = text.replace("//", "/")
        while text.startswith("./"):
            text = text[2:]
        text = text.rstrip("/")
        if text and text not in cleaned:
            cleaned.append(text)

    return tuple(cleaned)


def match_exclude(relative: str | PurePosixPath, patterns: Sequence[str]) -> str | None:
    """
    The first pattern that excludes ``relative``, or ``None`` when it is kept.

    Returning the pattern (rather than a boolean) is what lets a report say
    *why* a file was left out instead of only *that* it was.
    """
    parts = PurePosixPath(relative).parts
    if not parts:
        return None

    for pattern in patterns:
        pieces = tuple(piece for piece in pattern.split("/") if piece not in ("", "."))
        if not pieces:
            continue

        if len(pieces) == 1:
            # No separator in the pattern: it may name a file or any folder in
            # the path, which is why "__pycache__" prunes a whole subtree.
            if any(fnmatchcase(part, pieces[0]) for part in parts):
                return pattern
        elif any(_matches(parts[:size], pieces) for size in range(1, len(parts) + 1)):
            # Path pattern: a match on a prefix excludes the folder and with it
            # every file underneath, not just files directly inside.
            return pattern

    return None


def _matches(parts: tuple[str, ...], pattern: tuple[str, ...]) -> bool:
    """Match path components against pattern components (``**`` spans folders)."""
    if not pattern:
        return not parts

    head, rest = pattern[0], pattern[1:]
    if head == "**":
        return any(_matches(parts[index:], rest) for index in range(len(parts) + 1))

    if not parts:
        return False
    if not fnmatchcase(parts[0], head):
        return False
    return _matches(parts[1:], rest)
