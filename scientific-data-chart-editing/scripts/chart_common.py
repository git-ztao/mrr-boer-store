"""Deterministic estimated SVG text measurement and wrapping (stdlib only)."""
import re
import unicodedata


class LayoutError(ValueError):
    pass


def character_em(char):
    if char == "\t":
        return 1.2
    if unicodedata.east_asian_width(char) in {"W", "F"}:
        return 1.0
    if char == " ":
        return 0.30
    if char in "iljItf.,:;'|!":
        return 0.30
    if char in "MW@#%":
        return 0.88
    if char.isupper():
        return 0.65
    if char.islower() or char.isdigit():
        return 0.56
    return 0.55


def text_width(value, font_size):
    return sum(character_em(char) for char in value) * font_size


def _split_oversize(token, max_width, font_size):
    pieces, current = [], ""
    for char in token:
        candidate = current + char
        if current and text_width(candidate, font_size) > max_width:
            pieces.append(current)
            current = char
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def wrap_text(label, max_width, font_size):
    """Wrap at word/CJK boundaries; split only tokens wider than the box."""
    if max_width <= 0 or font_size <= 0:
        raise LayoutError("text box width and font size must be positive")
    lines = []
    for paragraph in label.split("\n"):
        if paragraph == "":
            lines.append("")
            continue
        tokens = re.findall(r"[A-Za-z0-9_]+(?:[-./+][A-Za-z0-9_]+)*\s*|[^\S\r\n]+|.", paragraph)
        line = ""
        for token in tokens:
            if not line and token.isspace():
                continue
            if text_width(line + token, font_size) <= max_width:
                line += token
                continue
            if line:
                lines.append(line.rstrip())
                line = ""
            token = token.lstrip()
            if not token:
                continue
            if text_width(token, font_size) <= max_width:
                line = token
                continue
            core = token.rstrip()
            trailing = token[len(core):]
            pieces = _split_oversize(core, max_width, font_size)
            lines.extend(pieces[:-1])
            line = pieces[-1] if pieces else ""
            if trailing and text_width(line + trailing, font_size) <= max_width:
                line += trailing
        if line:
            lines.append(line.rstrip())
    return lines or [""]


def fit_text(label, width, height, font_size, min_font_size, padding=0,
             line_height=1.2, allow_shrink=True):
    """Return estimated-fit lines/size, or fail instead of clipping text."""
    usable_width = width - 2 * padding
    usable_height = height - 2 * padding
    if usable_width <= 0 or usable_height <= 0:
        raise LayoutError("text box is too small for its padding")
    if min_font_size <= 0 or min_font_size > font_size:
        raise LayoutError("min_font_size must be positive and no larger than font_size")
    sizes = []
    size = float(font_size)
    while size + 1e-9 >= min_font_size:
        sizes.append(round(size, 4))
        if not allow_shrink:
            break
        size -= 0.5
    if allow_shrink and (not sizes or abs(sizes[-1] - min_font_size) > 1e-6):
        sizes.append(float(min_font_size))
    for size in sizes:
        lines = wrap_text(label, usable_width, size)
        widest = max(text_width(line, size) for line in lines)
        required_height = len(lines) * size * line_height
        if widest <= usable_width + 1e-6 and required_height <= usable_height + 1e-6:
            return {"lines": lines, "font_size": size, "width": widest,
                    "height": required_height, "shrunk": size < font_size}
    raise LayoutError("label cannot fit at minimum font size %.2f in %.2f x %.2f box" %
                      (min_font_size, usable_width, usable_height))
