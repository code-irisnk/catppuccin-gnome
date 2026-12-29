#!/usr/bin/env python3

import sass
import shutil, os, sys
from pathlib import Path
from diff_match_patch import diff_match_patch

FLAVOURS = ("latte", "frappe", "macchiato", "mocha")
FLAVOUR = ""
# GNOME Shell resolves -st-accent-color at runtime from the user's GNOME
# accent setting, so it never gets a Catppuccin colour. We bake one in instead.
ACCENTS = ("rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach",
           "yellow", "green", "teal", "sky", "sapphire", "blue", "lavender")
DEFAULT_ACCENT = "mauve"
ACCENT = ""
SELECTED_ACCENTS = ()

REPO = Path(__file__).parent
BUILD_PATH = str(REPO / "_build")
THEMESRC_PATH = f"{BUILD_PATH}/themesrc"

OUT_PATH = f"{Path.home()}/.themes/catppuccin-"
OUT_GNOME_PATH = f"{OUT_PATH}/gnome-shell"
CSS_PATH = f"{OUT_GNOME_PATH}/gnome-shell.css"


def check_args():
  if len(sys.argv) < 2:
    print("You have to specify your theme with -t")
    exit(0)
  if sys.argv[1] != "-t":
    print("Invalid argument")
    exit(0)
  if len(sys.argv) < 3:
    print("You need to specify a flavour")
    exit(0)
  if sys.argv[2] not in FLAVOURS:
    print("Theme must be one of: latte, frappe, macchiato, mocha.")
    exit(0)
  accent = DEFAULT_ACCENT
  if len(sys.argv) > 3:
    if sys.argv[3] != "-a":
      print("Invalid argument")
      exit(0)
    if len(sys.argv) != 5:
      print("You need to specify an accent")
      exit(0)
    accent = sys.argv[4]
    if accent != "all" and accent not in ACCENTS:
      print(f"Accent must be one of: {', '.join(ACCENTS)}, all.")
      exit(0)
  global FLAVOUR, SELECTED_ACCENTS
  FLAVOUR = sys.argv[2]
  SELECTED_ACCENTS = ACCENTS if accent == "all" else (accent,)
  print(f"Selected flavour: {FLAVOUR}")


def set_target(accent: str):
  global ACCENT, OUT_PATH, OUT_GNOME_PATH, CSS_PATH
  ACCENT = accent
  OUT_PATH = f"{Path.home()}/.themes/catppuccin-{FLAVOUR}-{ACCENT}"
  OUT_GNOME_PATH = f"{OUT_PATH}/gnome-shell"
  CSS_PATH = f"{OUT_GNOME_PATH}/gnome-shell.css"
  print(f"Selected accent: {ACCENT}")


def is_light():
  return FLAVOUR == "latte"


def mk_patch(file: str):
  dmp = diff_match_patch()
  with open(f"./gnome-shell/data/theme/gnome-shell-sass/_{file}.scss", "r") as old:
    with open(f"./{file}.scss", "r") as new:
      old = old.read()
      new = new.read()
      patches = dmp.patch_make(old, new)
      diff = dmp.patch_toText(patches)
      with open(f"{file}.scss.patch", "w") as p:
        p.write(diff)


def mk_all_patches():
  mk_patch("colors")
  mk_patch("default-colors")


def clean():
  try:
    shutil.rmtree(f"{BUILD_PATH}")
  except:
    pass


def mk_theme_dir():
  print("Creating output build directory...")
  clean()
  src_path = REPO / "gnome-shell" / "data" / "theme"
  shutil.copytree(src_path, THEMESRC_PATH)
  global OUT_PATH, OUT_GNOME_PATH
  os.makedirs(f"{OUT_PATH}", exist_ok=True)
  os.makedirs(f"{OUT_GNOME_PATH}", exist_ok=True)


def apply_patch(file: str):
  print(f"Patching {file}.scss...")
  dmp = diff_match_patch()
  colors_path = f"{THEMESRC_PATH}/gnome-shell-sass/_{file}.scss"
  colors_patch = REPO / f"{file}.scss.patch"
  with open(colors_patch, "r") as p:
    p = p.read()
    patches = dmp.patch_fromText(p)
    with open(colors_path, "r") as cols:
      cols_t = cols.read()
      cols_t, applied = dmp.patch_apply(patches, cols_t)
      if not all(applied):
        print(f"Failed to apply {file}.scss.patch ({applied.count(False)} of {len(applied)} hunks); the gnome-shell submodule probably changed.")
        exit(1)
    with open(colors_path, "w") as cols:
      cols.write(cols_t)


def replace(file: str, old: str, new: str, count: int = 1):
  path = Path(f"{THEMESRC_PATH}/gnome-shell-sass/{file}.scss")
  text = path.read_text()
  found = text.count(old)
  if found != count:
    print(f"Failed to replace in {file}.scss: expected {count} of {old!r}, found {found}; the gnome-shell submodule probably changed.")
    exit(1)
  path.write_text(text.replace(old, new))


def apply_replacements():
  print("Applying Catppuccin colour fixes...")
  replace_colors()
  replace_runtime_shades()
  replace_widgets()
  replace_keyboard()
  replace_lock()


def replace_colors():
  default = "_default-colors"
  replace(default, "$_base_color_dark: $flavour-base;", "$_base_color_dark: $ctp-neutral-dark;")
  replace(default, "$_base_color_light: $latte-base;", "$_base_color_light: $ctp-neutral-light;")
  # text on filled red/green/yellow follows the accent foreground rule
  for name in ("destructive", "success", "error"):
    replace(default, f"${name}_fg_color: $light_1;", f"${name}_fg_color: $ctp-accent-fg;")
  replace(default, "$warning_fg_color: transparentize($dark_5, .2);", "$warning_fg_color: $ctp-accent-fg;")
  replace(default, "$warning_bg_color: if($variant == 'light', $yellow_5, $yellow_5);", "$warning_bg_color: $ctp-warning;")

  colors = "_colors"
  replace(colors, "$osd_fg_color: $light_1;", "$osd_fg_color: $flavour-text;")
  replace(colors, "$osd_bg_color: lighten($_base_color_dark, 5%);", "$osd_bg_color: $ctp-osd-bg;")
  replace(colors, "$system_base_color: $_base_color_dark;", "$system_base_color: $flavour-base;")
  replace(colors, "$system_fg_color: $_base_color_light;", "$system_fg_color: $flavour-text;")
  replace(colors, "$system_bg_color: lighten($system_base_color, 5%);", "$system_bg_color: $ctp-system-bg;")

  # state text is already at the palette's extreme; shading it only loses contrast
  for state, expr in (
      ("checked", "darken($fg_color, 7%), lighten($fg_color, 7%)"),
      ("hover", "darken($fg_color,9%), lighten($fg_color, 10%)"),
      ("active", "darken($fg_color, 11%), lighten($fg_color, 12%)")):
    replace(colors, f"${state}_fg_color: if($variant=='light', {expr});", f"${state}_fg_color: $fg_color;")


def replace_runtime_shades():
  # St computes st-lighten/st-darken at runtime, out of reach of the Sass
  # overrides; on pastel accents and tinted text these calls end in pure white
  accent = "-st-accent-color"
  replace("_default-colors", f"st-darken({accent}, 10%), st-lighten({accent}, 20%)", f"darken({accent}, 10%), {accent}")
  replace("_colors", f"st-darken({accent}, 20%), st-lighten({accent}, 30%)", f"darken({accent}, 20%), mix($flavour-text, {accent}, 70%)")
  replace("widgets/_base", "st-lighten($link_color, 10%)", "mix($flavour-text, $link_color, 30%)")

  glass = "widgets/_looking-glass"
  replace(glass, f"$lg_link_color: st-lighten({accent}, 20%);", f"$lg_link_color: {accent};")
  replace(glass, "st-lighten($lg_link_color, 10%)", "mix($flavour-text, $lg_link_color, 30%)")
  replace(glass, "st-lighten($osd_fg_color, 20%)", "$osd_fg_color")

  a11y = "widgets/_a11y"
  for amount in ("30%", "40%"):
    replace(a11y, f"st-lighten(st-transparentize({accent}, 0.7), {amount})", f"st-transparentize({accent}, 0.7)")
  replace(a11y, f"st-lighten({accent}, 20%)", accent)

  for file in ("widgets/_check-box", "widgets/_switches", glass):
    replace(file, "st-lighten(-st-accent-fg-color, 5%)", "-st-accent-fg-color")
  replace("widgets/_check-box", "st-darken(-st-accent-fg-color, 7%)", "-st-accent-fg-color")


def replace_widgets():
  # latte's "always dark" elements are light, so they must darken like the rest
  replace("_drawing", "@if $always_dark {", "@if $always_dark and $variant != 'light' {", count=2)

  replace("_common", "background-color: transparentize(black, 0.1);", "background-color: transparentize($ctp-tooltip-bg, 0.1);")

  switches = "widgets/_switches"
  for alpha in (".7", ".6", ".85", ".8"):
    replace(switches, f"transparentize(if($variant == 'light', black, white), {alpha})", f"transparentize($flavour-text, {alpha})")
  replace(switches, "background: if($variant == 'light', white, mix(white, $bg_color, 80%));",
          "background: if($variant == 'light', $flavour-base, $flavour-text);")
  replace(switches, "background: white;", "background: $ctp-accent-fg;")

  for alpha in (".85", ".8", ".7"):
    replace("widgets/_check-box", f"transparentize(if($variant == 'light', black, white), {alpha})", f"transparentize($flavour-text, {alpha})")

  glass = "widgets/_looking-glass"
  for alpha in (".7", ".6", ".85", ".8"):
    replace(glass, f"transparentize(white, {alpha})", f"transparentize($flavour-text, {alpha})")

  replace("widgets/_corner-ripple", "rgba(255,255,255,0.2)", "rgba($flavour-text, 0.2)", count=2)
  grid = "widgets/_app-grid"
  replace(grid, "rgba(255, 255, 255, 0.1)", "rgba($flavour-text, 0.1)")
  replace(grid, "rgba(255, 255, 255, 0.05)", "rgba($flavour-text, 0.05)", count=2)

  replace("widgets/_osd", "background-color: transparentize(#000, 0.2);", "background-color: transparentize($system_base_color, 0.2);")

  panel = "widgets/_panel"
  replace(panel, "if($variant == 'light', $orange_4, $orange_3)", "$ctp-privacy")
  replace(panel, "$fg:$_base_color_light, $style: filled", "$fg:$ctp-accent-fg, $style: filled", count=4)
  # login screen sits on #lockDialogGroup (light on latte); lock screen sits on a dimmed wallpaper
  replace(panel, """  // use transparent text styles for lock & login screen panels
  &.unlock-screen,
  &.login-screen {
    .panel-button {
      @include panel_button($fg:$transparent_panel_fg_color);

      // clock
      &.clock-display {
        @include panel_button($fg:$transparent_panel_fg_color, $highlighted_child: true, $child_class: '.clock');
      }
    }
  }""", """  // use transparent text styles for lock screen panel
  &.unlock-screen {
    .panel-button {
      @include panel_button($fg:$transparent_panel_fg_color);

      // clock
      &.clock-display {
        @include panel_button($fg:$transparent_panel_fg_color, $highlighted_child: true, $child_class: '.clock');
      }
    }
  }

  // login screen panel follows the GDM surface colour
  &.login-screen {
    .panel-button {
      @include panel_button($fg:$system_panel_fg_color);

      // clock
      &.clock-display {
        @include panel_button($fg:$system_panel_fg_color, $highlighted_child: true, $child_class: '.clock');
      }
    }
  }""")


def replace_keyboard():
  keyboard = "widgets/_keyboard"
  # upstream darkens the OSD text colour, which turns tinted text into navy keys
  replace(keyboard, "$key_bg_color:  darken($osd_fg_color, 70%);", "$key_bg_color: $ctp-key-bg;")
  replace(keyboard, "$default_key_bg_color: if($variant=='light', darken($key_bg_color, 11%), darken($key_bg_color, 10%));",
          "$default_key_bg_color: $ctp-default-key-bg;")
  replace(keyboard, """    &:latched {
      background-color: -st-accent-color;""", """    &:latched {
      color: -st-accent-fg-color;
      background-color: -st-accent-color;""")
  replace(keyboard, """    border-color: st-lighten(-st-accent-color, 5%);
    background-color: -st-accent-color;""", """    border-color: st-lighten(-st-accent-color, 5%);
    color: -st-accent-fg-color;
    background-color: -st-accent-color;""")


def replace_lock():
  common = "_common"
  # lockscreen controls sit on a dimmed wallpaper, so they stay light-on-dark even on latte;
  # login_dialog_item_button sits on #lockDialogGroup and follows the flavour surface
  text = Path(f"{THEMESRC_PATH}/gnome-shell-sass/{common}.scss").read_text()
  start, end = "%lockscreen_button {", "@mixin login_dialog_item_button"
  if text.count(start) != 1 or text.count(end) != 1:
    print(f"Failed to find lockscreen block in {common}.scss; the gnome-shell submodule probably changed.")
    exit(1)
  old = text[text.index(start):text.index(end)]
  new = old.replace("$system_fg_color", "$ctp-lock-fg").replace("$system_base_color", "$ctp-lock-bg")
  replace(common, old, new)

  if is_light():
    # keep the lock screen readable over a dimmed wallpaper while GDM login stays light
    lock_path = Path(f"{THEMESRC_PATH}/gnome-shell-sass/widgets/_login-lock.scss")
    lock_path.write_text(lock_path.read_text() + """
.unlock-dialog {
  color: $ctp-lock-fg;

  .caps-lock-warning-label,
  .login-dialog-message-warning,
  .login-dialog-auth-list-item-title,
  .login-dialog-item-icon,
  .login-button,
  .web-login-prompt-button,
  .user-widget .user-widget-label {
    color: $ctp-lock-fg;
  }

  .login-dialog-message,
  .login-dialog-message-hint {
    color: transparentize($ctp-lock-fg, 0.15);
  }

  .login-dialog-auth-list-title {
    background-color: transparentize($ctp-lock-fg, .85) !important;
    color: $ctp-lock-fg !important;
  }

  .login-dialog-auth-list-item-subtitle {
    color: transparentize($ctp-lock-fg, 0.2);
  }

  .login-dialog-item-icon:hover {
    background-color: transparentize($ctp-lock-fg, .9);
  }

  .web-login-title-label,
  .web-login-url-label,
  .web-login-url-label-long,
  .web-login-code-title-label,
  .web-login-code-label,
  .web-login-prompt {
    color: $ctp-lock-fg !important;
  }

  .user-widget .user-icon {
    background-color: transparentize($ctp-lock-fg, .87);
    color: $ctp-lock-fg;
  }
}

.unlock-dialog-clock {
  color: $ctp-lock-fg;
}

.parental-controls-shield .parental-controls-shield-button {
  color: $ctp-lock-fg;
  background-color: transparentize($ctp-lock-fg, .9);
}

.unlock-dialog-notifications-container {
  .message,
  .unlock-dialog-notification-source {
    background-color: transparentize($ctp-lock-fg, 0.9);
    color: $ctp-lock-fg;

    &.critical { background-color: transparentize($ctp-lock-fg, 0.8); }
    &:active { background-color: transparentize($ctp-lock-fg, 0.9); }

    .message-header {
      color: $ctp-lock-fg;
    }
  }
}

.unlock-dialog-notification-count-text {
  color: $ctp-lock-fg;
  background-color: transparentize($ctp-lock-fg, .9);
}
""")


def replace_accent():
  print(f"Replacing GNOME accent color with {ACCENT}...")
  for scss in Path(THEMESRC_PATH).rglob("*.scss"):
    text = scss.read_text()
    new = text.replace("-st-accent-fg-color", "$ctp-accent-fg").replace("-st-accent-color", "$ctp-accent")
    if new != text:
      scss.write_text(new)


def scale_vars():
  if is_light():
    light = ("base", "mantle", "crust", "surface0", "surface1")
    dark = ("overlay1", "overlay2", "subtext0", "subtext1", "text")
  else:
    light = ("text", "subtext1", "subtext0", "overlay2", "overlay1")
    dark = ("surface2", "surface1", "surface0", "base", "crust")
  return "\n".join(f"      ${scale}_{i}: ${FLAVOUR}-{name};"
                   for scale, names in (("light", light), ("dark", dark))
                   for i, name in enumerate(names, 1))


def role_vars():
  f = f"${FLAVOUR}"
  if is_light():
    roles = {
      # upstream "dark"/"light" neutrals: in the light variant these are fg and bg
      "neutral-dark": f"{f}-text",
      "neutral-light": f"{f}-mantle",
      "osd-bg": f"{f}-mantle",
      "system-bg": f"{f}-mantle",
      # the lock screen sits on a dimmed wallpaper, so it stays light-on-dark
      "lock-fg": f"{f}-base",
      "lock-bg": f"{f}-text",
      "tooltip-bg": f"{f}-text",
      "key-bg": f"{f}-base",
      "default-key-bg": f"{f}-surface0",
      # yellow and peach are unreadable on latte surfaces without darkening
      "warning": f"mix({f}-yellow, {f}-text, 40%)",
      "privacy": f"mix({f}-peach, {f}-text, 50%)",
    }
  else:
    roles = {
      "neutral-dark": f"{f}-base",
      "neutral-light": f"{f}-text",
      "osd-bg": f"mix({f}-text, {f}-base, 6%)",
      "system-bg": f"mix({f}-text, {f}-base, 6%)",
      "lock-fg": f"{f}-text",
      "lock-bg": f"{f}-base",
      "tooltip-bg": f"{f}-crust",
      "key-bg": f"{f}-surface1",
      "default-key-bg": f"{f}-surface0",
      "warning": f"{f}-peach",
      "privacy": f"{f}-peach",
    }
  return "\n".join(f"      $ctp-{name}: {value};" for name, value in roles.items())


def shade_functions():
  # HSL lighten/darken run into pure white or black, which are not Catppuccin
  # colours. Reach the same lightness by mixing with the flavour's extremes.
  lightest = f"${FLAVOUR}-{'base' if is_light() else 'text'}"
  darkest = f"${FLAVOUR}-{'text' if is_light() else 'crust'}"
  return f"""
      @function ctp-shade($color, $amount, $towards, $otherwise) {{
        $gap: abs(lightness($towards) - lightness($color));
        // already at that end: go the other way so the state stays visible
        @if $gap < $amount {{
          $towards: $otherwise;
          $gap: abs(lightness($towards) - lightness($color));
        }}
        $weight: min(100%, percentage($amount / $gap));
        @return rgba(mix($towards, rgba($color, 1), $weight), alpha($color));
      }}
      @function lighten($color, $amount) {{
        @return ctp-shade($color, $amount, {lightest}, {darkest});
      }}
      @function darken($color, $amount) {{
        @return ctp-shade($color, $amount, {darkest}, {lightest});
      }}
  """


def patch_palette():
  print("Setting custom palette...")
  palette_path = f"{THEMESRC_PATH}/gnome-shell-sass/_palette.scss"
  palette_src = REPO / "palette.scss"
  shutil.copy(palette_src, palette_path)
  global FLAVOUR
  with open(palette_path, "a") as file:
    file.write(f"""
      {scale_vars()}
      {role_vars()}
      {shade_functions()}
      $flavour-base: ${FLAVOUR}-base;
      $flavour-text: ${FLAVOUR}-text;
      $ctp-accent: ${FLAVOUR}-{ACCENT};
      $ctp-accent-fg: ${FLAVOUR}-base;
      $blue_1: ${FLAVOUR}-sky;
      $blue_2: ${FLAVOUR}-sapphire;
      $blue_3: ${FLAVOUR}-sapphire;
      $blue_4: ${FLAVOUR}-blue;
      $blue_5: ${FLAVOUR}-blue;
      $green_1: ${FLAVOUR}-teal;
      $green_2: ${FLAVOUR}-green;
      $green_3: ${FLAVOUR}-green;
      $green_4: ${FLAVOUR}-green;
      $green_5: ${FLAVOUR}-green;
      $yellow_1: ${FLAVOUR}-yellow;
      $yellow_2: ${FLAVOUR}-yellow;
      $yellow_3: ${FLAVOUR}-yellow;
      $yellow_4: ${FLAVOUR}-yellow;
      $yellow_5: ${FLAVOUR}-peach;
      $orange_1: ${FLAVOUR}-peach;
      $orange_2: ${FLAVOUR}-peach;
      $orange_3: ${FLAVOUR}-peach;
      $orange_4: ${FLAVOUR}-peach;
      $orange_5: ${FLAVOUR}-peach;
      $red_1: ${FLAVOUR}-red;
      $red_2: ${FLAVOUR}-red;
      $red_3: ${FLAVOUR}-red;
      $red_4: ${FLAVOUR}-red;
      $red_5: ${FLAVOUR}-red;
      $purple_1: ${FLAVOUR}-mauve;
      $purple_2: ${FLAVOUR}-mauve;
      $purple_3: ${FLAVOUR}-mauve;
      $purple_4: ${FLAVOUR}-mauve;
      $purple_5: ${FLAVOUR}-mauve;
      $brown_1: ${FLAVOUR}-maroon;
      $brown_2: ${FLAVOUR}-maroon;
      $brown_3: ${FLAVOUR}-maroon;
      $brown_4: ${FLAVOUR}-maroon;
      $brown_5: ${FLAVOUR}-maroon;
    """)
  apply_patch("default-colors")
  apply_patch("colors")
  apply_replacements()
  replace_accent()


def edit_palette():
  patch_palette()
  with open(f"{OUT_PATH}/index.theme", "w") as f:
    f.write(
      f"""
      [Desktop Entry]
      Type=X-GNOME-Metatheme
      Name=Catppuccin GNOME - {FLAVOUR.capitalize()} {ACCENT.capitalize()}
      Comment=GNOME Catppuccin {FLAVOUR.capitalize()} {ACCENT.capitalize()} Theme
      Encoding=UTF-8
      """)


def prepare_sources(flavour: str, accent: str, themesrc: Path) -> None:
  global FLAVOUR, ACCENT, THEMESRC_PATH
  FLAVOUR = flavour
  ACCENT = accent
  THEMESRC_PATH = str(themesrc)
  if themesrc.exists():
    shutil.rmtree(themesrc)
  shutil.copytree(REPO / "gnome-shell" / "data" / "theme", themesrc)
  patch_palette()


def compile_stylesheet(themesrc: Path, variant: str) -> str:
  return sass.compile(filename=str(themesrc / f"gnome-shell-{variant}.scss"))


def compile():
  variant = "light" if is_light() else "dark"
  css = compile_stylesheet(Path(THEMESRC_PATH), variant)
  with open(CSS_PATH, "w") as output_css:
    output_css.write(css)


def build():
  print("Building CSS and finalizing theme build...")
  compile()

def main():
  check_args()
  for accent in SELECTED_ACCENTS:
    set_target(accent)
    mk_theme_dir()
    edit_palette()
    build()
  print("All done!")


if __name__ == "__main__":
  main()
