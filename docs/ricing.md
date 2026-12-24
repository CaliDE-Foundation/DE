# Customizing Cali

Cali's default layout remains familiar, but every control below applies live.
Open **Cali Settings** for the graphical controls. Turn on **Advanced** for
theme names, fonts, detailed dock spacing, and custom colors.

## Start from a style

```sh
calictl style list
calictl style rice
```

The `rice` style uses a purple translucent left dock, custom indicator color,
right clock, wider tiling gaps, and different window animations. The `gnome`,
`kde`, `xfce`, and `minimal` styles are other starting points. A style only
changes its listed settings, so your wallpaper, shortcuts, and favorite apps
stay as you set them. Fine-tune the result in Cali Settings or with
`calictl set KEY VALUE`.

## Animated wallpaper

Choose a GIF in **Cali Settings → Appearance → Wallpaper**, or run:

```sh
calictl set wallpaper /absolute/path/to/wallpaper.gif
```

PNG and JPEG remain available. GIFs animate on the desktop and in the overview.
Frames use the file's timing, capped at 20 frames per second. Images larger
than 4096 pixels on either side and GIF files larger than 32 MiB are rejected.
Use a smaller file for smooth playback on low-power hardware.

## Shape the dock

Settings include position (bottom, left, right), visibility (overview,
always, autohide), icon size, background color and opacity, roundness,
padding, icon spacing, desktop edge gap, overview bottom margin, running
indicator color, and the Show Apps button. For example:

```sh
calictl set dock-mode always
calictl set dock-position left
calictl set dock-radius 28
calictl set dock-color custom
calictl set dock-custom '#1b2038'
calictl set dock-opacity 0.8
calictl set dock-show-apps false
```

To save your combination, use `calictl export my-setup.toml`. Import it later
with `calictl import my-setup.toml`. After editing `cali.toml` directly, use
`calictl reload`.

## Boot a test session

On a Wayland host with native build dependencies, run:

```sh
CALI_STYLE=rice make devkit-native
```

This builds Sookie with Devkit support, then opens a nested Cali window with
its own runtime and config directory. If the Sookie submodule is not checked
out, pass its source path, for example `SOOKIE_SRC=../Sookie`. The test
session closes when the Devkit window closes or you press Ctrl+C.
