"""Source colours chosen by the user, as CSS for the pills and sidebar dots."""

import re

from cobweb.core.inventory import SOURCES


def _darker(color: str, factor: float) -> str:
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * factor):02x}" for i in (1, 3, 5))


def css(colors: dict[str, str], dark: bool = True) -> str:
    """colors maps a source to "#rrggbb". Anything else is skipped: it goes into CSS."""
    rules = []
    for source in SOURCES:
        color = colors.get(source, "")
        if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            # The colours are chosen for dark: on light they need more contrast.
            dot, text = (color, color) if dark else (_darker(color, 0.75), _darker(color, 0.45))
            rules.append(f".source-dot.{source} {{ background: {dot}; }}")
            rules.append(f".source-pill.{source} {{ background: alpha({color}, 0.22); color: {text}; }}")
    return "\n".join(rules)
