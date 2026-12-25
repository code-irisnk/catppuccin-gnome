#!/usr/bin/env python3

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from gtk4 import FLAVOURS, PALETTE

SOURCE = Path(__file__).with_name("QAdwaitaDecorations")
DEFAULT_OUTPUT = Path(__file__).with_name("_build") / "qtdecoration"
PLUGIN = "libqadwaitadecorations.so"

# Qt's Wayland titlebar is drawn by this plugin with a hardcoded dark/light table, and nothing
# outside it can recolour it. Roles follow the GTK headerbars from gtk4.py.
ROLES = {
  "Background": "mantle",
  "BackgroundInactive": "base",
  "Foreground": "text",
  "ForegroundInactive": "overlay1",
  "Border": "surface0",
  "BorderInactive": "mantle",
  "Shadow": "crust",
  "ButtonBackground": "surface0",
  "ButtonBackgroundInactive": "base",
  "HoveredButtonBackground": "surface1",
  "PressedButtonBackground": "surface2",
}
COLOR_TABLE = re.compile(r"(void QAdwaitaDecorations::updateColors\(bool useDarkColors\)\s*\{)"
                         r".*?(\n\s*forceRepaint\(\);)", re.DOTALL)


def render_table(palette: dict[str, str]) -> str:
  entries = [f"{{ {role}, QColor(0x{palette[name][1:]}) }}" for role, name in ROLES.items()]
  # One palette for both branches: the flavour, not the desktop's dark preference, decides.
  return ("\n    Q_UNUSED(useDarkColors);\n    m_colors = { " + ",\n                 ".join(entries) + " };")


def patch_source(text: str, palette: dict[str, str]) -> str:
  patched, count = COLOR_TABLE.subn(lambda match: match[1] + render_table(palette) + match[2], text)
  if count != 1:
    raise ValueError("updateColors() not found exactly once; upstream changed, update ROLES")
  return patched


def run(command: list[str], cwd: Path) -> None:
  result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=900)
  if result.returncode != 0:
    sys.exit(f"{' '.join(command[:2])} failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}")


def build_variant(work: Path, plugins: Path, qt_version: int, jobs: int) -> Path:
  build_dir = work / f"build-qt{qt_version}"
  destination = plugins / "wayland-decoration-client"
  destination.mkdir(parents=True, exist_ok=True)
  use_qt6 = "true" if qt_version == 6 else "false"
  run(["cmake", "-S", ".", "-B", str(build_dir), "-G", "Ninja", f"-DUSE_QT6={use_qt6}",
       "-DCMAKE_BUILD_TYPE=Release", f"-DQT_PLUGINS_DIR={plugins}"], work)
  run(["ninja", "-C", str(build_dir), f"-j{jobs}"], work)
  built = next(build_dir.rglob(PLUGIN), None)
  if built is None:
    sys.exit(f"Qt{qt_version} build finished but {PLUGIN} was not produced")
  target = destination / PLUGIN
  shutil.copy2(built, target)
  return target


def main() -> None:
  parser = argparse.ArgumentParser(
    description="Build the QAdwaitaDecorations Qt Wayland titlebar plugin in Catppuccin colours.")
  parser.add_argument("-t", "--flavour", required=True, choices=FLAVOURS)
  parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                      help="output root; writes <flavour>/qt<ver>/plugins/wayland-decoration-client/ "
                           "inside (default: _build/qtdecoration)")
  parser.add_argument("--qt", choices=("5", "6", "both"), default="6",
                      help="Qt major version to build against (default: 6)")
  parser.add_argument("--jobs", type=int, default=4, help="parallel build jobs (default: 4)")
  args = parser.parse_args()

  declarations = re.findall(rf"^\${args.flavour}-([a-z0-9]+):\s*(#[0-9a-fA-F]{{6}});",
                            PALETTE.read_text(encoding="utf-8"), re.MULTILINE)
  palette = dict(declarations)
  missing = sorted({name for name in ROLES.values() if name not in palette})
  if missing:
    parser.error(f"missing {args.flavour} palette colors: {', '.join(missing)}")
  if not (SOURCE / "CMakeLists.txt").exists():
    parser.error("QAdwaitaDecorations submodule is empty; run: git submodule update --init")

  # CMake runs inside the work directory, so a relative path would resolve against that.
  output = args.output.resolve()
  work = output / args.flavour / "work"
  # The submodule stays untouched; the patched copy is rebuilt from scratch every run.
  if work.exists():
    shutil.rmtree(work)
  shutil.copytree(SOURCE, work, ignore=shutil.ignore_patterns(".git"))
  source_file = work / "src" / "qadwaitadecorations.cpp"
  try:
    source_file.write_text(patch_source(source_file.read_text(encoding="utf-8"), palette),
                           encoding="utf-8")
  except ValueError as error:
    parser.error(str(error))

  versions = (5, 6) if args.qt == "both" else (int(args.qt),)
  try:
    for version in versions:
      plugins = output / args.flavour / f"qt{version}" / "plugins"
      print(build_variant(work, plugins, version, args.jobs))
  finally:
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
  main()
