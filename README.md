<h3 align="center">
 <img src="https://raw.githubusercontent.com/catppuccin/catppuccin/main/assets/logos/exports/1544x1544_circle.png" width="100" alt="Logo"/><br/>
 <img src="https://raw.githubusercontent.com/catppuccin/catppuccin/main/assets/misc/transparent.png" height="30" width="0px"/>
 Catppuccin for <a href="https://www.gnome.org">Gnome</a>
 <img src="https://raw.githubusercontent.com/catppuccin/catppuccin/main/assets/misc/transparent.png" height="30" width="0px"/>
</h3>

<p align="center">
    <a href="https://github.com/code-irisnk/catppuccin-gnome/stargazers"><img src="https://img.shields.io/github/stars/code-irisnk/catppuccin-gnome?colorA=363a4f&colorB=b7bdf8&style=for-the-badge"></a>
    <a href="https://github.com/code-irisnk/catppuccin-gnome/issues"><img src="https://img.shields.io/github/issues/code-irisnk/catppuccin-gnome?colorA=363a4f&colorB=f5a97f&style=for-the-badge"></a>
    <a href="https://github.com/code-irisnk/catppuccin-gnome/contributors"><img src="https://img.shields.io/github/contributors/code-irisnk/catppuccin-gnome?colorA=363a4f&colorB=a6da95&style=for-the-badge"></a>
</p>

<p align="center">
  <img src="assets/preview.webp"/>
</p>

## Previews

<details>
<summary>:sunflower: Latte</summary>
<img src="assets/latte.webp"/>
</details>
<details>
<summary>:potted_plant: Frappé</summary>
<img src="assets/frappe.webp"/>
</details>
<details>
<summary>:hibiscus: Macchiato</summary>
<img src="assets/macchiato.webp"/>
</details>
<details>
<summary>:herb: Mocha</summary>
<img src="assets/mocha.webp"/>
</details>

## Prerequisites

- [python](https://docs.python.org/3)>=3.13
- [pip](https://github.com/pypa/pip)*
- [pipx](https://github.com/pypa/pipx)*
- [gnome](https://www.gnome.org/)>=50
- [user-themes](https://extensions.gnome.org/extension/19/user-themes/)*

## Usage

1. Clone the repo:  

   ```shell
   git clone --recurse-submodules https://github.com/code-irisnk/gnome-catppuccin.git && cd "gnome-catppuccin"
   ```

2. Prepare your Python environment:  

   ```shell
   pipx install pipenv && pipenv lock && pipenv install --deploy && pipenv shell
   ```

3. Pick a flavour (and optionally an accent) and run the script:  

   ```shell
   ./build.py -t mocha            # mauve accent (default)
   ./build.py -t mocha -a blue
   ./build.py -t mocha -a all     # one theme per accent
   ```

   Accents: rosewater, flamingo, pink, mauve, red, maroon, peach, yellow, green, teal, sky, sapphire, blue, lavender.
   GNOME Shell takes its accent from the GNOME settings and CSS cannot override that, so each accent is its own theme.
   This will place the theme in `~/.themes/catppuccin-<flavour>-<accent>`
4. Select and apply the shell theme.
5. GDM login screen: build `gnome-shell-theme.gresource` (takes the same `-t` and `-a`, needs `glib-compile-resources` from GLib):

   ```shell
   ./gdm.py -t mocha -a mauve -o ./out
   ```

   Back up the stock bundle once and copy the built one into place:

   ```shell
   sudo cp -n /usr/share/gnome-shell/gnome-shell-theme.gresource /usr/share/gnome-shell/gnome-shell-theme.gresource.bak
   sudo cp ./out/mocha-mauve/gnome-shell-theme.gresource /usr/share/gnome-shell/gnome-shell-theme.gresource
   ```

   To restore the stock login screen:

   ```shell
   sudo cp /usr/share/gnome-shell/gnome-shell-theme.gresource.bak /usr/share/gnome-shell/gnome-shell-theme.gresource
   ```

   Upgrades to `gnome-shell` overwrite `/usr/share/gnome-shell/gnome-shell-theme.gresource`, so copy it again after an upgrade.

6. GTK4/libadwaita and GTK3 apps: generate the `gtk.css` overrides (takes the same `-t` and `-a`):

   ```shell
   ./gtk4.py -t mocha -a mauve -o ./out
   ```

   Copy `./out/mocha-mauve/gtk.css` to `~/.config/gtk-4.0/gtk.css` and `./out/mocha-mauve/gtk3.css` to `~/.config/gtk-3.0/gtk.css`; the script does not do it for you.
   GTK3 apps, and GTK4 apps that do not use libadwaita, also need [adw-gtk3](https://github.com/lassekongo83/adw-gtk3) installed and selected (`adw-gtk3` for latte):

   ```shell
   gsettings set org.gnome.desktop.interface gtk-theme adw-gtk3-dark
   ```

7. Qt apps: install [Kvantum](https://github.com/tsujan/Kvantum) (its Qt5 build too for Qt5 apps), then generate the theme:

   ```shell
   ./kvantum.py -t mocha -a mauve -o ./out
   mkdir -p ~/.config/Kvantum && cp -r ./out/KvCatppuccin-mocha-mauve ~/.config/Kvantum/
   ```

   In `~/.config/Kvantum/kvantum.kvconfig`, set:

   ```ini
   [General]
   theme=KvCatppuccin-mocha-mauve
   ```

   The output folder also has a `.colors` file for KDE apps; copy it to `~/.local/share/color-schemes/` and pick it in the app's colour scheme menu.

8. Qt titlebars on Wayland: build the decoration plugin (takes `-t` only). This needs CMake, Ninja, a C++ compiler and the Qt Base, SVG and Wayland development files. Use `--qt 6` if you have no Qt5:

   ```shell
   ./qtdecoration.py -t mocha --qt both -o ./out
   mkdir -p ~/.local/lib/qt6 ~/.local/lib/qt5
   cp -r out/mocha/qt6/plugins ~/.local/lib/qt6/
   cp -r out/mocha/qt5/plugins ~/.local/lib/qt5/
   ```

   The plugin uses private Qt APIs, so run this again after every Qt minor upgrade.

9. Turn both Qt themes on in `~/.config/environment.d/qt.conf`, then log out and back in:

   ```ini
   QT_STYLE_OVERRIDE=kvantum
   QT_WAYLAND_DECORATION=qadwaitadecorations
   QT_PLUGIN_PATH=${HOME}/.local/lib/qt6/plugins:${HOME}/.local/lib/qt5/plugins
   ```

## :gift_heart: Thanks to

- [Élise Souche](https://github.com/elisesouche)
- [Lia Nkrichronos](https://github.com/liavnk)

&nbsp;

<p align="center">
 <img src="https://raw.githubusercontent.com/catppuccin/catppuccin/main/assets/footers/gray0_ctp_on_line.svg?sanitize=true" />
</p>

<p align="center">
 Copyright &copy; 2025-present<br>Élise Souche, Iris Nkrichronos, and contributors</a>
</p>

<p align="center">
 <a href="https://github.com/catppuccin/catppuccin/blob/main/LICENSE"><img src="https://img.shields.io/static/v1.svg?style=for-the-badge&label=License&message=MIT&logoColor=1e1e2e&colorA=1e1e2e&colorB=cba6f7"/></a>
</p>
