#!/usr/bin/env python3

import argparse
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


FLAVOURS = ("latte", "frappe", "macchiato", "mocha")
ACCENTS = (
  "rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach", "yellow",
  "green", "teal", "sky", "sapphire", "blue", "lavender",
)
PALETTE = Path(__file__).with_name("palette.scss")
# _build is gitignored; build.py wipes it, so pass -o to keep output across builds.
DEFAULT_OUTPUT = Path(__file__).with_name("_build") / "gtk4"


def rgb(color: str) -> tuple[int, ...]:
  return tuple(bytes.fromhex(color[1:]))


def luminance(color: str) -> float:
  channels = [value / 255 for value in rgb(color)]
  linear = [
    value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
    for value in channels
  ]
  return sum(weight * value for weight, value in zip((0.2126, 0.7152, 0.0722), linear))


def contrast(first: str, second: str) -> float:
  low, high = sorted((luminance(first), luminance(second)))
  return (high + 0.05) / (low + 0.05)


def standalone_color(color: str, background: str, dark: bool) -> str:
  # Keep the palette hue where it is readable as text on the themed surfaces.
  target = 255 if dark else 0
  channels = rgb(color)
  for step in range(21):
    adjusted = "#" + bytes(
      round(value + (target - value) * step / 20) for value in channels
    ).hex()
    if contrast(adjusted, background) >= 4.5:
      return adjusted
  raise ValueError(f"cannot find a readable color on {background}")


# adw-gtk3 (GTK3) only reads the @define-color names, which the override sets. These rules
# fix two spots where its defaults ignore them: destructive buttons draw the label in a
# tint of their own background, and notebook tabs are flat with dark separators.
GTK3_RULES = """\
button.destructive-action,
button.destructive-action:checked {
  background-image: none;
  background-color: @destructive_bg_color;
  color: @destructive_fg_color;
}
button.destructive-action:hover,
button.destructive-action:checked:hover {
  background-color: shade(@destructive_bg_color, 1.08);
}
button.destructive-action:active {
  background-color: shade(@destructive_bg_color, 0.92);
}
button.destructive-action > *,
button.destructive-action label,
button.destructive-action image {
  color: @destructive_fg_color;
}
button.suggested-action > *,
button.suggested-action label,
button.suggested-action image {
  color: @accent_fg_color;
}

notebook > header {
  background-color: transparent;
}
notebook > header > tabs > tab {
  margin: 4px 2px;
  border-radius: 9px;
  border-color: transparent;
  box-shadow: none;
}
notebook > header > tabs > tab:hover {
  background-color: alpha(currentColor, 0.07);
  box-shadow: none;
}
notebook > header > tabs > tab:checked {
  background-color: alpha(currentColor, 0.12);
  box-shadow: none;
}
"""


def render_css(palette: dict[str, str], accent: str, dark: bool, gtk3: bool = False) -> str:
  base, mantle, crust = (palette[name] for name in ("base", "mantle", "crust"))
  text = palette["text"]
  view = crust if dark else base
  raised = palette["surface0"] if dark else mantle
  shade = "rgba(0, 0, 0, 0.25)" if dark else "rgba(0, 0, 0, 0.07)"
  border = "rgba(0, 0, 0, 0.36)" if dark else "rgba(0, 0, 0, 0.07)"
  colors = {}
  for role, swatch in (("accent", accent), ("destructive", "red"), ("success", "green"),
                       ("warning", "yellow"), ("error", "red")):
    background = palette[swatch]
    foreground = max((base, crust, text), key=lambda color: contrast(color, background))
    if contrast(foreground, background) < 4.5:
      foreground = max(("#000000", "#ffffff"), key=lambda color: contrast(color, background))
    colors[f"{role}_bg_color"] = background
    colors[f"{role}_fg_color"] = foreground
    colors[f"{role}_color"] = standalone_color(background, raised, dark)

  for role, background in (("window", base), ("view", view), ("headerbar", mantle),
                           ("sidebar", mantle), ("secondary_sidebar", base),
                           ("card", mantle), ("dialog", raised), ("popover", raised),
                           ("thumbnail", raised), ("overview", base), ("active_toggle", raised)):
    colors[f"{role}_bg_color"] = background
    colors[f"{role}_fg_color"] = text

  colors.update({
    "headerbar_backdrop_color": mantle,
    "headerbar_border_color": text,
    "headerbar_shade_color": "rgba(0, 0, 0, 0.36)" if dark else "rgba(0, 0, 0, 0.12)",
    "headerbar_darker_shade_color": "rgba(0, 0, 0, 0.90)" if dark else "rgba(0, 0, 0, 0.12)",
    "sidebar_backdrop_color": mantle,
    "sidebar_border_color": border,
    "sidebar_shade_color": shade,
    "secondary_sidebar_backdrop_color": base,
    "secondary_sidebar_border_color": border,
    "secondary_sidebar_shade_color": shade,
    "card_shade_color": "transparent",
    "popover_shade_color": shade,
    "shade_color": shade,
    "scrollbar_outline_color": view,
  })

  # Older libadwaita styles and apps still refer to the GTK named colors.
  named = [f"@define-color {name} {value};" for name, value in colors.items()
           if not name.startswith(("overview_", "active_toggle_"))]
  variables = [f"  --{name.replace('_', '-')}: {value};" for name, value in colors.items()]
  if gtk3:
    return "\n".join([*named, "", GTK3_RULES])

  # Selected sidebar rows use the accent with inverted text, like an active quick-settings
  # toggle in the shell theme. Hover and unselected rows keep the libadwaita look.
  sidebar = """
.navigation-sidebar > row:selected,
.navigation-sidebar > row:selected:hover,
.navigation-sidebar > row:selected:focus,
.navigation-sidebar > row:selected:focus-visible {
  background-color: var(--accent-bg-color);
  color: var(--accent-fg-color);
}
"""
  return "\n".join([*named, "", ":root {", *variables, "}", sidebar])


def main() -> None:
  parser = argparse.ArgumentParser(description="Generate a GTK4/libadwaita gtk.css override.")
  parser.add_argument("-t", "--flavour", required=True, choices=FLAVOURS)
  parser.add_argument("-a", "--accent", default="mauve", help="palette accent (default: mauve)")
  parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                      help="output root; writes <flavour>-<accent>/gtk.css (GTK4) and gtk3.css (adw-gtk3) "
                           "inside (default: _build/gtk4)")
  args = parser.parse_args()

  try:
    declarations = re.findall(rf"^\${args.flavour}-([a-z0-9]+):\s*(#[0-9a-fA-F]{{6}});",
                              PALETTE.read_text(encoding="utf-8"), re.MULTILINE)
    palette = dict(declarations)
    available = [name for name in ACCENTS if name in palette]
    if args.accent not in available:
      parser.error(f"accent must be one of: {', '.join(available)}")
    directory = args.output / f"{args.flavour}-{args.accent}"
    directory.mkdir(parents=True, exist_ok=True)
    destinations = []
    for name, gtk3 in (("gtk.css", False), ("gtk3.css", True)):
      css = render_css(palette, args.accent, dark=args.flavour != "latte", gtk3=gtk3)
      destination = directory / name
      with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                              delete_on_close=False) as output:
        output.write(css)
        output.flush()
        Path(output.name).replace(destination)
      destinations.append(destination)
  except (OSError, ValueError) as error:
    parser.error(str(error))
  except KeyError as error:
    parser.error(f"missing {args.flavour} palette color: {error.args[0]}")

  print(*destinations, sep="\n")


if __name__ == "__main__":
  main()
