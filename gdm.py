#!/usr/bin/env python3

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

import build


REPO = Path(__file__).parent
GRESOURCE_XML = REPO / "gnome-shell" / "data" / "gnome-shell-theme.gresource.xml"
GRESOURCE_NAME = "gnome-shell-theme.gresource"
# _build is gitignored; build.py wipes it, so pass -o to keep output across builds.
DEFAULT_OUTPUT = REPO / "_build" / "gdm"


def build_gresource(flavour: str, accent: str, output: Path) -> Path:
  target_dir = output / f"{flavour}-{accent}"
  target_dir.mkdir(parents=True, exist_ok=True)
  target = target_dir / GRESOURCE_NAME
  work = target_dir / "work"

  try:
    build.prepare_sources(flavour, accent, work)
    variant = "light" if flavour == "latte" else "dark"
    css = build.compile_stylesheet(work, variant)
    high_contrast = build.compile_stylesheet(work, "high-contrast")

    # GDM runs with sessionMode.colorScheme = 'prefer-dark', so it reads
    # gnome-shell-dark.css by default. Write the flavour CSS to both slots so
    # Latte stays light without touching GDM's dconf database.
    (work / "gnome-shell-dark.css").write_text(css, encoding="utf-8")
    (work / "gnome-shell-light.css").write_text(css, encoding="utf-8")
    (work / "gnome-shell-high-contrast.css").write_text(high_contrast, encoding="utf-8")

    result = subprocess.run(
      [
        "glib-compile-resources",
        f"--sourcedir={work}",
        f"--target={target}",
        str(GRESOURCE_XML),
      ],
      capture_output=True,
      text=True,
    )
    if result.returncode != 0:
      sys.exit(f"glib-compile-resources failed:\n{result.stderr.strip()}")
  finally:
    shutil.rmtree(work, ignore_errors=True)

  return target


def main() -> None:
  parser = argparse.ArgumentParser(
    description="Build a Catppuccin GNOME Shell / GDM theme gresource bundle.")
  parser.add_argument("-t", "--flavour", required=True, choices=build.FLAVOURS)
  parser.add_argument("-a", "--accent", default=build.DEFAULT_ACCENT,
                      choices=(*build.ACCENTS, "all"),
                      help=f"accent color (default: {build.DEFAULT_ACCENT})")
  parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                      help="output root; writes <flavour>-<accent>/gnome-shell-theme.gresource "
                           "inside (default: _build/gdm)")
  args = parser.parse_args()

  if not GRESOURCE_XML.exists():
    parser.error("gnome-shell submodule is empty; run: git submodule update --init")
  if shutil.which("glib-compile-resources") is None:
    sys.exit("glib-compile-resources not found; install glib2 development tools.")

  output = args.output.resolve()
  accents = build.ACCENTS if args.accent == "all" else (args.accent,)
  for accent in accents:
    print(build_gresource(args.flavour, accent, output))


if __name__ == "__main__":
  main()
