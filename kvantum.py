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
}
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
TRIPLET = re.compile(r"^(\w+)=(\d{1,3}),(\d{1,3}),(\d{1,3})$", re.MULTILINE)
# Near-black is the upstream drop shadow; it must stay black on every flavour.
SHADOW_LUMINANCE = 0.002


def to_hex(channels) -> str:
  return "#" + bytes(round(value) for value in channels).hex()


def mix(first: str, second: str, weight: float) -> str:
  return to_hex(a * (1 - weight) + b * weight for a, b in zip(rgb(first), rgb(second)))


class Mapper:
  def __init__(self, palette: dict[str, str], accent: str, dark: bool):
    self.palette = palette
    self.accent = palette[accent]
    self.dark = dark
    anchors = DARK_ANCHORS if dark else LIGHT_ANCHORS
    self.ramp = sorted((luminance(source), palette[role]) for source, role in anchors)
    self.reference_blue = luminance("#3584e4")
    base, crust, text = palette["base"], palette["crust"], palette["text"]
    self.accent_foreground = max((base, crust, text), key=lambda color: contrast(color, self.accent))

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
    if luminance(color) <= SHADOW_LUMINANCE or color in ("#ffffff", "#f2ffff"):
      return color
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

  def triplet(self, channels: tuple[int, int, int]) -> str:
    named = SEMANTIC.get(channels)
    color = self.palette[named] if named else self(to_hex(channels))
    return ",".join(str(value) for value in rgb(color))


def patch_kvconfig(text: str, mapper: Mapper) -> str:
  # Selected text sits on the accent, where the upstream white is unreadable on pastels.
  text = HEX.sub(lambda match: mapper(match.group()), text)
  # Focused, pressed and toggled items sit on surface fills, never on the accent, so the
  # upstream white becomes the palette text colour (white would vanish on Latte).
  text = re.sub(r"^(text\.(?:focus|press|toggle)\.color)=(?:white|#ffffff)$",
                rf"\1={mapper.palette['text']}", text, flags=re.MULTILINE | re.IGNORECASE)
  # Qt orders these roles Light > Midlight > Button > Mid > Dark. Apps that paint panels from
  # the palette (KeePassXC's unlock box) read them, so they must match the buttons the
  # theme draws from its SVG (surface0 in dark, mantle in light), not a blended grey.
  p = mapper.palette
  if mapper.dark:
    # KeePassXC fills its unlock panel with Light, so it must stay darker than the buttons
    # (surface0) drawn on top of it; the usual "Light is lightest" ordering would wash it out.
    roles = {"light": p["mantle"],
             "mid.light": mix(p["surface0"], p["surface1"], 0.25),
             "button": p["surface0"], "mid": p["base"], "dark": p["mantle"]}
  else:
    roles = {"light": p["base"], "mid.light": mix(p["base"], p["mantle"], 0.5),
             "button": p["mantle"], "mid": p["surface0"], "dark": p["surface1"]}
  for role, value in roles.items():
    text = re.sub(rf"^({re.escape(role)}\.color)=.*$", rf"\1={value}", text, flags=re.MULTILINE)
  # Set after mapping so the readable foreground is not remapped as an ordinary colour.
  return re.sub(r"^(highlight\.text\.color)=.*$", rf"\1={mapper.accent_foreground}", text,
                flags=re.MULTILINE)


def patch_colors(text: str, mapper: Mapper, name: str) -> str:
  text = TRIPLET.sub(
    lambda match: f"{match[1]}={mapper.triplet((int(match[2]), int(match[3]), int(match[4])))}", text)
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
      f"{name}.svg": HEX.sub(
        lambda match: mapper(match.group()),
        (SOURCE / "KvLibadwaita" / f"{variant}.svg").read_text(encoding="utf-8")),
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
