#!/usr/bin/env python3

import argparse
import colorsys
import re
from pathlib import Path

from gtk4 import ACCENTS, FLAVOURS, PALETTE, contrast, luminance, rgb

SOURCE = Path(__file__).with_name("KvLibadwaita") / "src"
DEFAULT_OUTPUT = Path(__file__).with_name("_build") / "kvantum"

# KvLibadwaita draws everything with literal libadwaita greys. Each anchor pins one of
# those greys to a palette role; greys between two anchors are blended by luminance, so a
# shade the upstream theme adds later still lands somewhere sensible.
DARK_ANCHORS = (
  ("#1d1d20", "crust"), ("#2c2c2c", "base"), ("#2e2e32", "base"), ("#3d3d3d", "surface0"),
  ("#444444", "surface0"), ("#4b4b4b", "surface1"), ("#5a5a5a", "surface1"),
  ("#616161", "surface2"), ("#6e6e6e", "surface2"), ("#797979", "overlay0"),
  ("#989898", "overlay1"), ("#c1c1c1", "subtext0"), ("#dfdfdf", "text"), ("#efefef", "text"),
)
LIGHT_ANCHORS = (
  ("#333333", "text"), ("#444444", "text"), ("#666666", "subtext0"), ("#989898", "overlay1"),
  ("#a6a6a6", "overlay0"), ("#bfbfbf", "surface2"), ("#c1c1c1", "surface1"),
  ("#e6e6e6", "surface0"), ("#ebebed", "mantle"), ("#fafafb", "base"), ("#ffffff", "base"),
)
# Libadwaita colours that KDE colour schemes name directly.
SEMANTIC = {
  (255, 123, 99): "red", (143, 240, 164): "green", (248, 228, 92): "yellow",
  (255, 255, 255): "text",
  # The light scheme's darker status colours, which no hue rule below would catch.
  (192, 28, 40): "red", (27, 133, 83): "green", (156, 110, 3): "yellow",
}
# The optional suffix is Kvantum's #RRGGBBAA alpha, which stays as it is.
HEX = re.compile(r"#[0-9a-fA-F]{6}(?=(?:[0-9a-fA-F]{2})?\b)")
TRIPLET = re.compile(r"^(\w+)=(\d{1,3}),(\d{1,3}),(\d{1,3})$", re.MULTILINE)
# A whole tag, a comment, or CDATA; quoted attribute values may contain ">".
SVG_TAG = re.compile(r"""<!--.*?-->|<!\[CDATA\[.*?\]\]>|<(?:"[^"]*"|'[^']*'|[^<>"'])*>""", re.DOTALL)
SVG_ID = re.compile(r"""\sid=["']([^"']+)["']""")
# Upstream's dark SVG tags some shapes for KDE recolouring, and Qt5 then ignores their own
# fill, which left the progress bar without its accent. Each of them also has a literal fill.
KDE_TINT = re.compile(r'\s(?:class="ColorScheme-\w+"|fill="currentColor")')
# Widget states in the SVG whose colour depends on the widget and not only on the upstream grey.
FIELD = re.compile(r"(lineedit|combo)-(normal|focused)")
ITEM = re.compile(r"itemview-(focused|pressed|toggled)")
RAISED = re.compile(r"(button|tbutton|menubaritem|tab)-(focused|pressed|toggled)")
CHECKED = re.compile(r"t?button-toggled")
GLYPH = re.compile(r"((flat-|c|t)?arrow|spin|tree|mdi|menuitem-right)-")
SCROLL = re.compile(r"scrollbarslider-(normal|focused)")
# Kvantum draws the box from the shadow pieces as well as the interior.
TOOLTIP = re.compile(r"tooltip-(normal|shadow)")
FAMILIES = (FIELD, ITEM, RAISED, GLYPH, SCROLL, TOOLTIP)
# Near-black is the upstream drop shadow; it must stay black on every flavour.
SHADOW_LUMINANCE = 0.002


def to_hex(channels) -> str:
  return "#" + bytes(round(value) for value in channels).hex()


def mix(first: str, second: str, weight: float) -> str:
  return to_hex(a * (1 - weight) + b * weight for a, b in zip(rgb(first), rgb(second)))


def toward(color: str, target: str, good) -> str:
  # Smallest step from color to target that passes, so the hue survives where it can.
  for step in range(21):
    candidate = mix(color, target, step / 20)
    if good(candidate):
      return candidate
  return target


class Mapper:
  def __init__(self, palette: dict[str, str], accent: str, dark: bool):
    self.palette = palette
    self.accent = palette[accent]
    self.dark = dark
    anchors = DARK_ANCHORS if dark else LIGHT_ANCHORS
    self.ramp = sorted((luminance(source), palette[role]) for source, role in anchors)
    self.reference_blue = luminance("#3584e4")
    base, crust, text = palette["base"], palette["crust"], palette["text"]
    # Same order as gtk4.py: base per the style guide, then whatever reads. No palette colour
    # reads on the paler Latte accents.
    self.accent_foreground = base if contrast(base, self.accent) >= 4.5 else max(
      (crust, text), key=lambda color: contrast(color, self.accent))
    if contrast(self.accent_foreground, self.accent) < 4.5:
      self.accent_foreground = max(("#000000", "#ffffff"), key=lambda color: contrast(color, self.accent))
    # Qt's GTK platform theme forces black tooltip text whatever the theme says, so the box is
    # light on every flavour and dark flavours get inverted tooltips.
    self.tooltip_fill, self.tooltip_text = (text, crust) if dark else (crust, text)
    # Qt draws the calendar's selected day, custom delegates and selected text in HighlightedText,
    # so rows and the highlight role share one tint that the normal text colour reads on.
    self.selection = self.legible(mix(base, self.accent, 0.3))
    self.hover = mix(base, self.accent, 0.1)
    self.link = self.readable(self.accent, (base, palette["mantle"]))
    self.visited = self.readable(mix(self.accent, text, 0.5), (base, palette["mantle"]))

  def readable(self, color: str, backgrounds) -> str:
    def passes(candidate: str) -> bool:
      return all(contrast(candidate, background) >= 4.5 for background in backgrounds)
    if passes(color):
      return color
    ends = [self.palette[name] for name in ("text", "base", "crust")]
    return toward(color, max(ends, key=lambda end: min(contrast(end, bg) for bg in backgrounds)), passes)

  def legible(self, fill: str) -> str:
    # A fill that carries the normal text colour, pulled toward the page until that text reads.
    return toward(fill, self.palette["base"],
                  lambda candidate: contrast(self.palette["text"], candidate) >= 4.5)

  def element(self, color: str, family: str) -> str:
    """Colour for an SVG shape inside the widget state named family."""
    color = color.lower()
    p = self.palette
    if ITEM.match(family):
      return self.hover if "-focused" in family else self.selection
    # Only the black box; the pieces also carry a faint highlight line.
    if TOOLTIP.match(family) and color == "#000006":
      return self.tooltip_fill
    # Upstream paints dark fields the page colour; GTK entries are a raised surface.
    if FIELD.match(family) and self.dark and color == "#2e2e32":
      return p["surface0"]
    # The Latte mapping gives mantle, which disappears into the view behind the slider.
    if SCROLL.match(family):
      return p["surface1"]
    # Black arrows and window buttons are foreground, unlike the black used for shadows.
    if GLYPH.match(family) and not self.dark and color == "#000006":
      return p["text"]
    mapped = self(color)
    if RAISED.match(family) and mapped not in (color, self.accent):
      return self.selection if CHECKED.match(family) else self.legible(mapped)
    return mapped

  def grey(self, color: str) -> str:
    level = luminance(color)
    if level <= self.ramp[0][0]:
      return self.ramp[0][1]
    for (low, low_color), (high, high_color) in zip(self.ramp, self.ramp[1:]):
      if level <= high:
        return mix(low_color, high_color, (level - low) / (high - low)) if high > low else high_color
    return self.ramp[-1][1]

  def __call__(self, color: str) -> str:
    color = color.lower()
    if luminance(color) <= SHADOW_LUMINANCE:
      return color
    # Upstream's check marks and radio dots, drawn on the accent.
    if color == "#f2ffff":
      return self.accent_foreground
    hue, lightness, saturation = colorsys.rgb_to_hls(*(value / 255 for value in rgb(color)))
    if saturation < 0.15 or lightness > 0.95:
      return self.grey(color)
    degrees = hue * 360
    if 185 <= degrees <= 260:
      # Blues are the libadwaita accent; dim ones (focus rings, disabled fills) fade into base.
      if luminance(color) < self.reference_blue / 2:
        return mix(self.accent, self.palette["base"], 0.5)
      if luminance(color) > self.reference_blue * 1.5:
        return mix(self.accent, self.palette["text"], 0.25)
      return self.accent
    if 270 <= degrees <= 330:
      return self.accent
    if degrees >= 345 or degrees <= 15:
      return self.palette["red"]
    return color

  def triplet(self, key: str, channels: tuple[int, int, int]) -> str:
    named = SEMANTIC.get(channels)
    # White is text only as a foreground; as a Latte background it is a surface.
    if channels == (255, 255, 255) and "Foreground" not in key:
      named = None
    color = self.palette[named] if named else self(to_hex(channels))
    return ",".join(str(value) for value in rgb(color))


def patch_svg(text: str, mapper: Mapper) -> str:
  text = KDE_TINT.sub("", text)
  stack: list[str] = []
  pieces: list[str] = []
  position = 0

  def paint(part: str, family: str) -> str:
    return HEX.sub(lambda color: mapper.element(color.group(), family), part)

  for match in SVG_TAG.finditer(text):
    tag = match.group()
    # Text between tags matters too: the <style> block holds colours.
    pieces.append(paint(text[position:match.start()], ""))
    position = match.end()
    if tag.startswith(("<!", "<?")):
      pieces.append(tag)
      continue
    if tag.startswith("</"):
      stack.pop()
      pieces.append(tag)
      continue
    identifier = SVG_ID.search(tag)
    name = identifier[1] if identifier else ""
    # The outermost widget id wins; shapes inside have editor-generated ids.
    inherited = stack[-1] if stack else ""
    family = inherited or (name if any(pattern.match(name) for pattern in FAMILIES) else "")
    pieces.append(paint(tag, family))
    if not tag.endswith("/>"):
      stack.append(family)
  pieces.append(paint(text[position:], ""))
  return "".join(pieces)


def patch_section_text(text: str, section: str, states: str, color: str) -> str:
  def patch(match: re.Match) -> str:
    return re.sub(rf"(?m)^(text\.(?:{states})\.color)=.*$", rf"\1={color}", match[0])
  return re.sub(rf"(?ms)^\[{section}\]$.*?(?=^\[|\Z)", patch, text)


def patch_kvconfig(text: str, mapper: Mapper) -> str:
  p = mapper.palette
  # Upstream's white labels sit on surface fills, so they become the palette text colour
  # before the mapping below would read white as a surface.
  # Marked rather than replaced: the mapping would treat a bluish Latte text colour as accent.
  text = re.sub(r"^([\w.]*text[\w.]*color)=(?:white|#ffffff)$", r"\1=@text", text,
                flags=re.MULTILINE | re.IGNORECASE)
  text = HEX.sub(lambda match: mapper(match.group()), text).replace("@text", p["text"])
  # Qt orders these roles Light > Midlight > Button > Mid > Dark. Apps that paint panels from
  # the palette (KeePassXC's unlock box) read them, so they must match the buttons the
  # theme draws from its SVG (surface0 in dark, mantle in light), not a blended grey.
  if mapper.dark:
    # KeePassXC fills its unlock panel with Light, so it must stay darker than the buttons
    # (surface0) drawn on top of it; the usual "Light is lightest" ordering would wash it out.
    roles = {"light": p["mantle"],
             "mid.light": mix(p["surface0"], p["surface1"], 0.25),
             "button": p["surface0"], "mid": p["base"], "dark": p["mantle"]}
  else:
    roles = {"light": p["base"], "mid.light": mix(p["base"], p["mantle"], 0.5),
             "button": p["mantle"], "mid": p["surface0"], "dark": p["surface1"]}
  roles.update({"alt.base": p["mantle"], "link": mapper.link, "link.visited": mapper.visited,
                "tooltip.text": mapper.tooltip_text, "highlight": mapper.selection,
                "inactive.highlight": mapper.selection, "highlight.text": p["text"]})
  for role, value in roles.items():
    text = re.sub(rf"^({re.escape(role)}\.color)=.*$", rf"\1={value}", text, flags=re.MULTILINE)
  return patch_section_text(text, "ToolTip", "normal|focus", mapper.tooltip_text)


def readable_section(section: str, mapper: Mapper) -> str:
  values = {key: to_hex((int(r), int(g), int(b))) for key, r, g, b in TRIPLET.findall(section)}
  fixed = {}
  for key, color in values.items():
    if section.startswith("[Colors:Selection]") and key.startswith(("Background", "Foreground")):
      fixed[key] = mapper.selection if key.startswith("Background") else mapper.palette["text"]
      continue
    if "Foreground" not in key:
      continue
    if key.endswith("Foreground"):
      backgrounds = [values[key.replace("Foreground", "Background")]]
    else:
      backgrounds = [values[name] for name in ("BackgroundNormal", "BackgroundAlternate")]
      color = {"ForegroundLink": mapper.link, "ForegroundVisited": mapper.visited}.get(key, color)
    fixed[key] = mapper.readable(color, backgrounds)
  return TRIPLET.sub(
    lambda match: (f"{match[1]}={','.join(map(str, rgb(fixed[match[1]])))}"
                   if match[1] in fixed else match[0]), section)


def patch_colors(text: str, mapper: Mapper, name: str) -> str:
  text = TRIPLET.sub(
    lambda match: f"{match[1]}={mapper.triplet(match[1], (int(match[2]), int(match[3]), int(match[4])))}",
    text)
  text = "".join(readable_section(section, mapper) for section in re.split(r"(?m)^(?=\[)", text))
  return re.sub(r"^(ColorScheme|Name)=.*$", rf"\1={name}", text, flags=re.MULTILINE)


def main() -> None:
  parser = argparse.ArgumentParser(
    description="Patch the KvLibadwaita Kvantum theme and KDE colour scheme with Catppuccin colours.")
  parser.add_argument("-t", "--flavour", required=True, choices=FLAVOURS)
  parser.add_argument("-a", "--accent", default="mauve", help="palette accent (default: mauve)")
  parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                      help="output root; writes <name>/ inside (default: _build/kvantum)")
  args = parser.parse_args()

  try:
    declarations = re.findall(rf"^\${args.flavour}-([a-z0-9]+):\s*(#[0-9a-fA-F]{{6}});",
                              PALETTE.read_text(encoding="utf-8"), re.MULTILINE)
    palette = dict(declarations)
    available = [name for name in ACCENTS if name in palette]
    if args.accent not in available:
      parser.error(f"accent must be one of: {', '.join(available)}")
    dark = args.flavour != "latte"
    mapper = Mapper(palette, args.accent, dark)

    variant = "KvLibadwaitaDark" if dark else "KvLibadwaita"
    scheme = "Libadwaita Dark.colors" if dark else "Libadwaita Light.colors"
    name = f"KvCatppuccin-{args.flavour}-{args.accent}"
    directory = args.output / name
    directory.mkdir(parents=True, exist_ok=True)

    patched = {
      f"{name}.kvconfig": patch_kvconfig(
        (SOURCE / "KvLibadwaita" / f"{variant}.kvconfig").read_text(encoding="utf-8"), mapper),
      f"{name}.svg": patch_svg(
        (SOURCE / "KvLibadwaita" / f"{variant}.svg").read_text(encoding="utf-8"), mapper),
      f"{name}.colors": patch_colors(
        (SOURCE / "Colors" / scheme).read_text(encoding="utf-8"), mapper, name),
    }
    for filename, content in patched.items():
      (directory / filename).write_text(content, encoding="utf-8")
  except (OSError, ValueError) as error:
    parser.error(str(error))
  except KeyError as error:
    parser.error(f"missing {args.flavour} palette color: {error.args[0]}")

  print(directory)


if __name__ == "__main__":
  main()
