#!/usr/bin/env python3

import argparse
import math
import re
from pathlib import Path
from tempfile import NamedTemporaryFile


FLAVOURS = ("latte", "frappe", "macchiato", "mocha")
ACCENTS = (
  "rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach", "yellow",
  "green", "teal", "sky", "sapphire", "blue", "lavender",
)
# libadwaita's named colours, with the same hue mapping as edit_palette() in build.py.
HUES = {
  "blue": ("sky", "sapphire", "sapphire", "blue", "blue"),
  "green": ("teal", "green", "green", "green", "green"),
  "yellow": ("yellow", "yellow", "yellow", "yellow", "peach"),
  "orange": ("peach",) * 5,
  "red": ("red",) * 5,
  "purple": ("mauve",) * 5,
  "brown": ("maroon",) * 5,
}
# Apps read light_N and dark_N as absolute light and dark, so they differ per flavour type.
NEUTRALS = {
  True: {"light": ("text", "subtext1", "subtext0", "overlay2", "overlay1"),
         "dark": ("surface2", "surface1", "surface0", "base", "crust")},
  False: {"light": ("base", "mantle", "crust", "surface0", "surface1"),
          "dark": ("overlay2", "subtext0", "subtext1", "text", "text")},
}
ACCENT_HUES = {
  "blue": "blue", "teal": "teal", "green": "green", "yellow": "yellow", "orange": "peach",
  "red": "red", "pink": "pink", "purple": "mauve", "slate": "overlay1",
}
# avatar.color1..14, ordered to follow the hues of the stock gradients.
AVATARS = (
  "blue", "sapphire", "teal", "green", "yellow", "rosewater", "peach",
  "red", "pink", "mauve", "lavender", "flamingo", "maroon", "sky",
)
# adw-gtk3 storage-bar segments (GNOME Disks, Settings), which hardcode GNOME hues.
STORAGE = {
  "app": "mauve", "audio": "peach", "files": "sky", "photo": "green", "video": "red",
  "swap": "maroon", "ext2": "teal", "ext3": "sapphire", "ext4": "green", "fat16": "yellow",
  "fat32": "yellow", "btrfs": "blue", "xfs": "sky", "ntfs": "peach", "luks": "mauve",
  "lvm": "pink", "none": "lavender", "unused": "flamingo",
}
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


def mix(first: str, second: str, amount: float) -> str:
  return "#" + bytes(
    round(a * amount + b * (1 - amount)) for a, b in zip(rgb(first), rgb(second))
  ).hex()


def foreground(palette: dict[str, str], background: str) -> str:
  # The Catppuccin style guide puts base on accents.
  if contrast(palette["base"], background) >= 4.5:
    return palette["base"]
  best = max((palette[name] for name in ("crust", "text")),
             key=lambda color: contrast(color, background))
  if contrast(best, background) >= 4.5:
    return best
  return max(("#000000", "#ffffff"), key=lambda color: contrast(color, background))


def qt_selection_rules(palette: dict[str, str], accent: str) -> str:
  # On GNOME, Qt takes the highlight colours of lists, calendars and entries from these GTK3
  # names, while Kvantum draws the rows. The tint must match kvantum.py's or the text is unreadable.
  tint = mix(accent, palette["base"], 0.3)
  fill = next((candidate for candidate in (mix(palette["base"], tint, step / 20) for step in range(21))
               if contrast(palette["text"], candidate) >= 4.5), palette["base"])
  return (f"@define-color theme_selected_bg_color {fill};\n"
          f"@define-color theme_selected_fg_color {palette['text']};\n")


def paint_filter(color: str) -> str:
  """CSS filter that repaints a single-colour image in color, whatever it was before."""
  target = [value / 255 for value in rgb(color)]
  weights = (0.213, 0.715, 0.072)  # the luma that hue-rotate() and saturate() preserve
  sepia = (1.1755, 1.1015, 0.9685)  # sepia(0.5) of white; more would clip pale accents
  luma, sepia_luma = (sum(w * v for w, v in zip(weights, c)) for c in (target, sepia))
  grey = luma / sepia_luma
  tint = [grey * value - luma for value in sepia]
  wanted = [value - luma for value in target]
  best = None
  for degree in range(360):
    cos, sin = math.cos(math.radians(degree)), math.sin(math.radians(degree))
    # hue-rotate() on a colour without luma, from the matrix in the Filter Effects spec.
    r, g, b = tint
    turned = (cos * r + sin * (-0.213 * r - 0.715 * g + 0.928 * b),
              cos * g + sin * (0.143 * r + 0.140 * g - 0.283 * b),
              cos * b + sin * (-0.787 * r + 0.715 * g + 0.072 * b))
    scale = max(0, sum(a * b for a, b in zip(turned, wanted)) / sum(a * a for a in turned))
    error = sum((scale * a - b) ** 2 for a, b in zip(turned, wanted))
    if best is None or error < best[0]:
      best = (error, degree, scale)
  _, degree, scale = best
  return (f"brightness(0) invert({grey:.4f}) sepia(0.5) hue-rotate({degree}deg) "
          f"saturate({scale:.4f})")


def named_colors(palette: dict[str, str], dark: bool) -> dict[str, str]:
  return {f"{family}_{index}": palette[swatch]
          for family, swatches in {**HUES, **NEUTRALS[dark]}.items()
          for index, swatch in enumerate(swatches, 1)}


def avatar_rules(palette: dict[str, str]) -> str:
  rules = []
  for index, swatch in enumerate(AVATARS, 1):
    color = palette[swatch]
    text = foreground(palette, color)
    # Shade only away from the initials, so both ends of the gradient stay readable.
    away = "#ffffff" if luminance(text) < luminance(color) else "#000000"
    rules.append(f"avatar.color{index}:not(.image) {{\n"
                 f"  background-image: linear-gradient({mix(away, color, 0.2)}, {color});\n"
                 f"  color: {text};\n}}\n")
  return "".join(rules)


def tooltip_rules(palette: dict[str, str], selector: str) -> str:
  return (f"{selector} {{\n  color: {palette['text']};\n  text-shadow: none;\n}}\n"
          f"tooltip.background {{\n  background-color: {palette['crust']};\n"
          f"  border: 1px solid {palette['surface1']};\n}}\n")


def action_rules(role: str, palette: dict[str, str], colors: dict[str, str]) -> str:
  # Hover and press shade away from the label, so light and dark labels both stay readable.
  darker_label = (luminance(colors[f"{role}_fg_color"]) < luminance(colors[f"{role}_bg_color"]))
  hover, active = ("1.08", "0.92") if darker_label else ("0.92", "0.88")
  # The accent button keeps the theme's flat and disabled looks.
  button = "button.destructive-action" if role == "destructive" else (
    "button.suggested-action:not(.flat):not(:disabled)")
  return f"""\
{button},
{button}:checked {{
  background-image: none;
  background-color: @{role}_bg_color;
  color: @{role}_fg_color;
}}
{button}:hover,
{button}:checked:hover {{
  background-color: shade(@{role}_bg_color, {hover});
}}
{button}:active {{
  background-color: shade(@{role}_bg_color, {active});
}}
{button} > *,
{button} label,
{button} image {{
  color: @{role}_fg_color;
}}
"""


def gtk3_switch_rules(knob: str) -> str:
  # adw-gtk3 paints hovered knobs, and knobs in unfocused headerbars, white at higher specificity.
  states = (("", knob), (":checked", "@accent_fg_color"),
            (":disabled", f"mix({knob}, @window_bg_color, 0.5)"),
            (":checked:disabled", "mix(@accent_fg_color, @accent_bg_color, 0.8)"))
  rules = []
  for state, color in states:
    selectors = [f"switch{state} slider", f"headerbar switch:backdrop{state} slider",
                 f".titlebar switch:backdrop{state} slider"]
    if not state:
      selectors.append("switch:hover slider")
    rules.append(",\n".join(selectors) + f" {{\n  background-color: {color};\n}}\n")
  return "".join(rules)


def card_hover_rules(palette: dict[str, str]) -> str:
  # Dark cards are mantle on a base page, so libadwaita's lighter hover lands on the page colour
  # and the card seems to vanish. Go darker instead, as Latte already does.
  rows = ("list.boxed-list > row", "list.content > row", "list.boxed-list-separate > row",
          "row.expander row.header", "row.expander list.nested > row")
  # Expanders highlight their header, focused entries stay plain, and action rows keep their fill.
  skip = (":not(.expander):not(:selected):not(.focused)"
          ":not(.suggested-action):not(.destructive-action)")
  crust = palette["crust"]
  rules = []
  for states, color in (((":hover", ".has-open-popup"), mix(crust, palette["mantle"], 0.5)),
                        ((":active",), crust)):
    selectors = [f"{row}{skip}.activatable{state}" for state in states for row in rows]
    selectors += [f"{card}{state}" for state in states if state.startswith(":")
                  for card in (".card.activatable", "button.card:not(:checked)")]
    rules.append(",\n".join(selectors)
                 + f" {{\n  background-color: {color};\n  background-image: none;\n}}\n")
  return "".join(rules)


def gtk4_rules(palette: dict[str, str], colors: dict[str, str], dark: bool) -> str:
  text = palette["text"]
  knob = text if dark else palette["base"]
  chip = palette["surface1"] if dark else palette["crust"]
  toast = palette["surface0"] if dark else palette["crust"]
  toast_colors = "".join(
    f"  --{role}-color: {standalone_color(colors[f'{role}_bg_color'], toast, dark)};\n"
    for role in ("accent", "destructive", "success", "warning", "error"))
  # Sidebar rows and file views keep normal text like libadwaita's, but their states carry a light accent tint:
  # its neutral overlays read as plain grey next to the palette's blue-ish surfaces.
  item = ":not(:selected).activatable"
  tint = "".join(f"{selector} {{\n"
                 f"  background-color: alpha({colors['accent_bg_color']}, {alpha});\n}}\n"
                 for selector, alpha in (
                   (f".navigation-sidebar > row{item}:hover", 0.08),
                   (f".navigation-sidebar > row{item}.has-open-popup", 0.08),
                   (f".navigation-sidebar > row{item}:active", 0.2),
                   (".navigation-sidebar > row:selected", 0.15),
                   (".navigation-sidebar > row:selected:hover", 0.2),
                   (".navigation-sidebar > row:selected:active", 0.25),
                   (f"gridview > child{item}:hover,\ncolumnview > listview > row{item}:hover", 0.08),
                   (f"gridview > child{item}:active,\ncolumnview > listview > row{item}:active", 0.2)))
  # Files and the file chooser force a grey accent on their file views, so hand the real one back.
  # The banner paints 30% of --banner-color, so this is a 10% accent tint.
  # GNOME Settings paints its Multitasking and Mouse drawings in the stock GNOME accent from
  # code, out of reach of the colour variables.
  # Scales with marks on one side are left alone: plain GTK4 and GTK3 draw those knobs as images.
  return f"""
{tint}
row.illustrated picture,
row.split-row picture {{
  filter: {paint_filter(colors["accent_bg_color"])};
}}

filechooser columnview > listview,
filechooser treeview.view > listview,
filechooser gridview,
filechooser placesview > stack > scrolledwindow list,
.nautilus-grid-view gridview,
.nautilus-network-view listview {{
  --accent-bg-color: {colors["accent_bg_color"]};
  --accent-color: {colors["accent_color"]};
}}

toast {{
  background-color: {toast};
  color: {text};
{toast_colors}}}
toast button {{
  background-color: color-mix(in srgb, currentColor 8%, transparent);
}}
toast button:hover {{
  background-color: color-mix(in srgb, currentColor 12%, transparent);
}}

banner {{
  --banner-color: {mix(colors["accent_bg_color"], palette["base"], 1 / 3)};
}}

view-switcher-sidebar .indicator:not(.needs-attention),
indicatorbin.badge:not(.needs-attention) > indicator {{
  background-color: {chip};
}}
view-switcher-sidebar .indicator:not(.needs-attention) > label,
indicatorbin.badge:not(.needs-attention) > indicator > label {{
  color: {text};
}}

switch > slider,
switch:hover > slider,
switch:active > slider {{
  background-color: {knob};
}}
switch:checked > slider {{
  background-color: var(--accent-fg-color);
}}
scale:not(.color):not(.marks-before):not(.marks-after) > trough > slider,
scale.marks-before.marks-after > trough > slider {{
  background-color: {knob};
}}

""" + (card_hover_rules(palette) if dark else "") + tooltip_rules(
    palette, "tooltip.background") + avatar_rules(palette)


# adw-gtk3 (GTK3) follows the @define-color names, which the override sets. These rules
# cover the spots where it ignores them: destructive buttons draw the label in a tint of
# their own background, notebook tabs are flat with dark separators, and knobs, avatars,
# notifications, tooltips and the storage bar use literal colours.
def gtk3_rules(palette: dict[str, str], colors: dict[str, str], dark: bool) -> str:
  text = palette["text"]
  knob = text if dark else palette["base"]
  surface = palette["surface0"] if dark else palette["crust"]
  storage = "".join(
    f".storage-bar .{name} {{\n  background-color: {palette[swatch]};\n"
    f"  border-bottom-color: shade({palette[swatch]}, 0.8);\n}}\n"
    f".storage-bar .{name} image {{\n  color: {foreground(palette, palette[swatch])};\n}}\n"
    for name, swatch in STORAGE.items())
  temperature = ", ".join(palette[name] for name in ("sapphire", "surface1", "yellow"))
  warmth = ", ".join(palette[name] for name in ("yellow", "peach"))
  return (action_rules("destructive", palette, colors)
          + action_rules("accent", palette, colors)
          + gtk3_switch_rules(knob)
          + f"""
notebook > header {{
  background-color: transparent;
}}
notebook > header > tabs > tab {{
  margin: 4px 2px;
  border-radius: 9px;
  border-color: transparent;
  box-shadow: none;
}}
notebook > header > tabs > tab:hover {{
  background-color: alpha(currentColor, 0.07);
  box-shadow: none;
}}
notebook > header > tabs > tab:checked {{
  background-color: alpha(currentColor, 0.12);
  box-shadow: none;
}}

scale:not(.color):not(.marks-before):not(.marks-after) slider,
scale.marks-before.marks-after slider {{
  background-color: {knob};
}}
scale:not(.color):not(.marks-before):not(.marks-after) slider:disabled,
scale.marks-before.marks-after slider:disabled {{
  background-color: mix({knob}, @window_bg_color, 0.5);
}}

.app-notification,
.app-notification.frame {{
  background-color: {surface};
  background-image: none;
  color: {text};
}}
.app-notification button,
.app-notification button:backdrop,
.app-notification.frame button {{
  background-color: alpha({text}, 0.08);
  background-image: none;
  color: {text};
  text-shadow: none;
  -gtk-icon-shadow: none;
}}
.app-notification button:hover,
.app-notification button:active,
.app-notification button:checked,
.app-notification.frame button:hover,
.app-notification.frame button:active,
.app-notification.frame button:checked {{
  background-color: alpha({text}, 0.12);
  color: {text};
}}
.app-notification button.flat,
.app-notification button.flat:backdrop,
.app-notification.frame button.flat {{
  background-color: transparent;
}}
.app-notification button.flat:hover,
.app-notification button.flat:active,
.app-notification.frame button.flat:hover,
.app-notification.frame button.flat:active {{
  background-color: alpha({text}, 0.12);
}}
.app-notification button:disabled,
.app-notification.frame button:disabled {{
  background-color: transparent;
  background-image: none;
  color: alpha({text}, 0.5);
}}

messagedialog.csd.background button,
messagedialog.csd.background button:hover,
messagedialog.csd.background button:active,
messagedialog.csd.background button:checked {{
  color: @dialog_fg_color;
}}
messagedialog.csd.background button:backdrop,
messagedialog.csd.background button:disabled {{
  color: alpha(@dialog_fg_color, 0.5);
}}

.view.content-view.check:checked:not(list),
.view.content-view.check:checked:hover:not(list),
.view.content-view.check:checked:active:not(list),
.view.content-view.check:backdrop:checked:not(list),
.content-view:not(list) check:checked,
.content-view:not(list) check:checked:hover,
.content-view:not(list) check:checked:active,
.content-view:not(list) check:backdrop:checked {{
  color: @accent_fg_color;
}}

.terminal,
.terminal text,
.terminal:backdrop,
.terminal text:backdrop {{
  background-color: @view_bg_color;
  color: @view_fg_color;
}}
.terminal selection,
.terminal text selection {{
  color: @accent_fg_color;
}}

scale.temperature trough {{
  background-image: linear-gradient(to right, {temperature});
}}
scale.temperature:dir(rtl) trough {{
  background-image: linear-gradient(to left, {temperature});
}}
scale.warmth trough {{
  background-image: linear-gradient(to right, {warmth});
}}
scale.warmth:dir(rtl) trough {{
  background-image: linear-gradient(to left, {warmth});
}}

.storage-bar .disk-bar {{
  background-color: {palette["surface1"]};
}}
.storage-bar .empty-block image {{
  color: {text};
}}
""" + storage + tooltip_rules(palette, "tooltip.background,\ntooltip *") + avatar_rules(palette))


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
    colors[f"{role}_bg_color"] = background
    colors[f"{role}_fg_color"] = foreground(palette, background)
    colors[f"{role}_color"] = standalone_color(background, raised, dark)

  for role, background in (("window", base), ("view", view), ("headerbar", mantle),
                           ("sidebar", mantle), ("secondary_sidebar", base),
                           ("card", mantle), ("dialog", raised), ("popover", raised),
                           ("thumbnail", raised), ("overview", base),
                           # surface0 vanishes into the toggle group's own tint
                           ("active_toggle", palette["surface1"] if dark else base)):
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
  hues = named_colors(palette, dark)
  named = [f"@define-color {name} {value};" for name, value in (hues | colors).items()
           if not name.startswith(("overview_", "active_toggle_"))]
  if gtk3:
    return "\n".join([*named, qt_selection_rules(palette, palette[accent]),
                      gtk3_rules(palette, colors, dark)])

  accents = {f"accent_{name}": palette[swatch] for name, swatch in ACCENT_HUES.items()}
  variables = [f"  --{name.replace('_', '-')}: {value};"
               for name, value in (hues | accents | colors).items()]
  return "\n".join([*named, "", ":root {", *variables, "}", gtk4_rules(palette, colors, dark)])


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
