"""Deterministic, dependency-free text measurement shared by builder and audit.

The estimate is deliberately conservative. It prevents silent autofit/overflow but does
not replace inspection with the actual presentation renderer and installed fonts.
"""
from __future__ import annotations

import re
import unicodedata


def char_weight(char):
    if char.isspace():
        return 0.32
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 1.0
    if char.isupper():
        return 0.68
    if char.isdigit():
        return 0.59
    if char in "iljIt.,:;'|!":
        return 0.30
    return 0.55


def text_width(text, size_pt, bold=False):
    factor = 1.10 if bold else 1.06
    return sum(char_weight(char) for char in str(text)) * float(size_pt) * factor


def _split_token(token, width_pt, size_pt, bold):
    lines, current = [], ""
    for char in token:
        candidate = current + char
        if current and text_width(candidate, size_pt, bold) > width_pt:
            lines.append(current)
            current = char
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


def wrap_text(text, width_pt, size_pt, bold=False):
    """Wrap at spaces where possible and split CJK/long tokens without data loss."""
    if width_pt <= 0:
        return list(str(text).splitlines() or [""])
    output = []
    for source in str(text).splitlines() or [""]:
        lines, current = [], ""
        for token in re.findall(r"\s+|[^\s]+", source):
            if token.isspace():
                candidate = current + " " if current else ""
            elif text_width(token, size_pt, bold) > width_pt:
                if current:
                    lines.append(current.rstrip())
                    current = ""
                pieces = _split_token(token, width_pt, size_pt, bold)
                lines.extend(pieces[:-1])
                current = pieces[-1] if pieces else ""
                continue
            else:
                candidate = current + token
            if current and text_width(candidate, size_pt, bold) > width_pt:
                lines.append(current.rstrip())
                current = "" if token.isspace() else token
            else:
                current = candidate
        if current or not lines:
            lines.append(current.rstrip())
        output.extend(lines)
    return output or [""]


def paragraph_height(text, width_pt, size_pt, bold=False, space_after=4.0, line_height=1.18):
    lines = wrap_text(text, width_pt, size_pt, bold)
    return len(lines) * size_pt * line_height + space_after


def fit_paragraphs(items, width_pt, height_pt):
    """Fit a whole text block by uniform half-point reductions.

    Each item has text/base/min and optional bold/space_after/line_height. The returned
    sizes are explicit and deterministic. ValueError is raised rather than shrinking
    below a readable minimum or pretending that PowerPoint autofit solved the problem.
    """
    if width_pt <= 0 or height_pt <= 0:
        raise ValueError("text frame has no usable area")
    bases = [float(item["base"]) for item in items]
    mins = [float(item["min"]) for item in items]
    max_delta = int(max(base - minimum for base, minimum in zip(bases, mins)) * 2)
    for step in range(max_delta + 1):
        delta = step / 2.0
        sizes = [max(minimum, base - delta) for base, minimum in zip(bases, mins)]
        used = 0.0
        for item, size in zip(items, sizes):
            used += paragraph_height(
                item["text"], width_pt, size, bool(item.get("bold")),
                float(item.get("space_after", 4.0)), float(item.get("line_height", 1.18)),
            )
        if used <= height_pt + 0.01:
            return sizes
    longest = max(items, key=lambda item: len(str(item["text"])))
    raise ValueError(
        "text block cannot fit at readable minimum sizes; shorten/split content or enlarge the box: "
        + repr(str(longest["text"])[:100])
    )


def fits_paragraph(text, width_pt, height_pt, size_pt, bold=False, space_after=4.0):
    return paragraph_height(text, width_pt, size_pt, bold, space_after) <= height_pt + 0.01
