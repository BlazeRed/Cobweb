"""Source colours chosen by the user, as CSS for the pills and sidebar dots."""

import re
import zlib

# Default colours for sources Cobweb does not know yet.
EXTRA_PALETTE = ("#dc8add", "#f66151", "#93ddc2", "#cdab8f", "#c0bfbc", "#62a0ea")


def default_color(source: str) -> str:
    """The same name always gets the same colour."""
    return EXTRA_PALETTE[zlib.crc32(source.encode()) % len(EXTRA_PALETTE)]


def css_class(source: str) -> str:
    """Source names come from gpk: keep them harmless in CSS, and apart from GTK's classes."""
    return "src-" + re.sub(r"[^a-z0-9]", "-", source.lower())


def _darker(color: str, factor: float) -> str:
    return "#" + "".join(f"{round(int(color[i:i + 2], 16) * factor):02x}" for i in (1, 3, 5))


def css(colors: dict[str, str], dark: bool = True) -> str:
    """colors maps a source to "#rrggbb". Anything else is skipped: it goes into CSS."""
    rules = []
    for source, color in colors.items():
        name = css_class(source)
        if re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            # The colours are chosen for dark: on light they need more contrast.
            dot, text = (color, color) if dark else (_darker(color, 0.75), _darker(color, 0.45))
            rules.append(f".source-dot.{name} {{ background: {dot}; }}")
            rules.append(f".source-pill.{name} {{ background: alpha({color}, 0.22); color: {text}; }}")
    return "\n".join(rules)
