"""Source colours chosen by the user, as CSS for the pills and sidebar dots."""

import re

from cobweb.core.inventory import SOURCES


def css(colors: dict[str, str]) -> str:
    """colors maps a source to "#rrggbb". Anything else is skipped: it goes into CSS."""
    rules = []
    for source in SOURCES:
        color = colors.get(source, "")
        if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            rules.append(f".source-dot.{source} {{ background: {color}; }}")
            rules.append(f".source-pill.{source} {{ background: alpha({color}, 0.22); color: {color}; }}")
    return "\n".join(rules)
